"""Johnny agent-architect · 只分析本地结构化数据。"""
import json
import sys
from pathlib import Path


def require(ok, message="请对照样例检查输入"):
    if not ok:
        raise ValueError(message)


def word(x):
    require(isinstance(x, str) and x.strip(), "需要非空字符串")
    return x.strip()


def sequence(x, empty=False):
    require(isinstance(x, list) and (empty or x), "需要列表，请检查是否缺少记录")
    return x


def integer(x, minimum=0):
    require(type(x) is int and x >= minimum, "整数类型或取值范围无效")
    return x


def distinct(items):
    require(len(set(items)) == len(items), "列表存在重复项")
    return items


def evaluate(data):
    goal = word(data["goal"])
    steps, budget = integer(data["max_steps"],1), integer(data["budget_s"],1)
    states = set(distinct([word(s) for s in sequence(data["states"])]))
    required = {"ready","done","failed"}
    issues, review, names = [], [], set()
    max_time = 0
    for tool in sequence(data["tools"]):
        name = word(tool["name"])
        require(name not in names,"工具名称重复")
        names.add(name)
        word(tool["input"])
        word(tool["output"])
        effect, approval = tool["effect"], tool["approval"]
        require(effect in ("read","local","external"))
        require(approval in ("none","project","per-action"))
        count = integer(tool["retries"])
        timeout = integer(tool["timeout_s"],1)
        max_time = max(max_time, timeout*(1+count))
        if approval == "per-action":
            review.append(name)
            required.add("waiting")
        if effect == "read":
            if tool["unknown"] != "stop":
                issues.append(name+":unknown")
            continue
        required.add("unknown")
        if effect == "external":
            required.add("waiting")
        if approval == "none" or (effect == "external" and approval != "per-action"):
            issues.append(name+":approval")
        # 有副作用的请求遇到未知结果，必须先核对原请求，不在同一步自动重试。
        if count:
            issues.append(name+":retries")
        if tool["unknown"] != "reconcile":
            issues.append(name+":unknown")
        for field in ("idempotency","receipt"):
            if not isinstance(tool.get(field),str) or not tool[field].strip():
                issues.append(name+":"+field)
    issues.extend("state:"+s for s in sorted(required-states))
    if steps * max_time > budget:
        issues.append("budget")
    return {"goal":goal, "consistent":not issues, "issues":issues, "requires_review":review,
            "worst_case_s":steps*max_time, "runtime_verified":False}


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("JSON 字段重复")
    return result


def load(source):
    if source == "--demo":
        source = Path(__file__).resolve().parents[1] / "assets" / "example.json"
    path = Path(source).resolve()
    if (path.name.casefold() in {"auth.json","credentials.json","oauth_creds.json","secrets.json"}
            or any(x.casefold() in {"id",".ssh",".gemini",".aws",".gnupg"} for x in path.parts)):
        raise ValueError("不接收凭证文件或受保护目录")
    if path.suffix.lower() != ".json" or not path.is_file():
        raise ValueError("需要本地 JSON 文件或 --demo")
    with path.open("rb") as stream:
        data = stream.read(4_194_305)
    if len(data) > 4_194_304:
        raise ValueError("输入超过 4 MiB")
    return decode(data.decode("utf-8-sig"))


def decode(text):
    return json.loads(text, object_pairs_hook=_unique, parse_constant=lambda _: require(False))


def analyze(data):
    require(isinstance(data, dict))
    try:
        return evaluate(data)
    except (KeyError, TypeError, AttributeError, ArithmeticError, IndexError, RecursionError) as exc:
        raise ValueError("输入不符合此工具的数据约定，请对照随附样例") from exc


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2, "用法：python analyze.py 文件.json 或 --demo")
        result = analyze(load(sys.argv[1]))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, OSError, RecursionError) as exc:
        print(f"输入无效。{exc}", file=sys.stderr)
        sys.exit(2)
