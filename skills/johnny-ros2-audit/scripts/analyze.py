"""Johnny ros2-audit · 只分析本地结构化数据。"""
import json
import sys
from pathlib import Path
from collections import defaultdict


def require(ok, message="请对照样例检查输入"):
    if not ok:
        raise ValueError(message)


def word(x):
    require(isinstance(x, str) and x.strip(), "需要非空字符串")
    return x.strip()


def sequence(x, empty=False):
    require(isinstance(x, list) and (empty or x), "需要列表，请检查是否缺少记录")
    return x


QOS = {"reliability":("best_effort","reliable"), "durability":("volatile","transient_local")}


def endpoint(item):
    for key in ("type","topic"):
        require(word(item[key]) == item[key])
    require(item["topic"].startswith("/"),"请填写完整话题名")
    for key, choices in QOS.items():
        require(item[key] in choices, "需要显式给出可靠性和持久性")
    return item


def evaluate(data):
    root = word(data["root"])
    required = {word(f) for f in sequence(data["required"])}
    parents, issues = {}, set()
    for edge in sequence(data["transforms"],empty=True):
        require(isinstance(edge,list) and len(edge)==2)
        parent, child = map(word,edge)
        if child in parents:
            issues.add(("duplicate:" if parents[child] == parent else "parents:")+child)
        parents[child] = parent
    if root in parents:
        issues.add("root-has-parent:"+root)
    # 缓存根的可达性，对孤立子树与不在 required 中的环也作检查。
    resolved = {root:True} if root not in parents else {}
    for node in set(parents) | required:
        cursor, visited = node, set()
        while cursor in parents and cursor not in resolved:
            if cursor in visited:
                issues.add("cycle")
                break
            visited.add(cursor)
            cursor = parents[cursor]
        connected = resolved.get(cursor,False)
        for frame in visited:
            resolved[frame] = connected
        if not connected:
            issues.add("disconnected:"+node)
    offers = defaultdict(list)
    for p in sequence(data["publishers"],empty=True):
        pub = endpoint(p)
        offers[pub["topic"]].append(pub)
    for item in sequence(data["subscribers"]):
        sub = endpoint(item)
        topic = sub["topic"]
        if not offers[topic]:
            issues.add("missing:"+topic)
            continue
        compatible = 0
        failures = set()
        for pub in offers[topic]:
            trouble = [k for k,values in QOS.items() if values.index(pub[k]) < values.index(sub[k])]
            if pub["type"] != sub["type"]:
                trouble.append("type")
            failures.update(trouble)
            compatible += int(not trouble)
        if compatible and failures:
            issues.add("partial:"+topic)
        issues.update(key+":"+topic for key in failures)
    return {"issues":sorted(issues),"consistent":not issues,"runtime_verified":False}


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
