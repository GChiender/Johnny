"""Johnny sim2real · 只分析本地结构化数据。"""
import json
import sys
from pathlib import Path
import math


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


def number(x):
    require(type(x) in (int, float) and math.isfinite(x), "需要有限实数")
    return x


def distinct(items):
    require(len(set(items)) == len(items), "列表存在重复项")
    return items


def evaluate(data):
    conditions = distinct([word(v) for v in sequence(data["conditions"])])
    seeds = set(distinct([integer(s) for s in sequence(data["seeds"])]))
    limit = number(data["max_latency_ms"])
    total = len(conditions) * len(seeds)
    require(limit > 0 and total <= 100000)
    seen, issues = set(), set()
    groups = {condition:{"paired":0,"wins":0,"losses":0,"successes":0} for condition in conditions}
    for row in sequence(data["pairs"], empty=True):
        condition, seed = word(row["condition"]), integer(row["seed"])
        require(condition in groups and seed in seeds and (condition,seed) not in seen,"重复或未登记的配对")
        seen.add((condition,seed))
        a,b = row["baseline"], row["candidate"]
        require(all(type(x) is bool or x is None for x in (a,b)) and type(row["incident"]) is bool)
        if row["incident"]:
            issues.add("incident")
        elapsed = number(row["latency_ms"])
        require(elapsed >= 0)
        if elapsed > limit:
            issues.add("latency")
        if a is None or b is None:
            issues.add("unknown")
            continue
        group = groups[condition]
        group["paired"] += 1
        group["wins"] += int(b and not a)
        group["losses"] += int(a and not b)
        group["successes"] += int(b)
    for name,group in groups.items():
        n = group["paired"]
        group["gain"] = (group["wins"]-group["losses"])/n if n else None
        if group["losses"] > group["wins"]:
            issues.add("regression:"+name)
        if not group["successes"]:
            issues.add("no-success:"+name)
    if len(seen)<total:
        issues.add("missing")
    return {"decision":"hold" if issues else "review","hardware_authorized":False,
            "issues":sorted(issues),"conditions":groups,"coverage":sum(g["paired"] for g in groups.values())/total}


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
