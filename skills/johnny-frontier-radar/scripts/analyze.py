"""Johnny frontier-radar · 只分析本地结构化数据。"""
import json
import sys
from pathlib import Path
import re
from datetime import date


def require(ok, message="请对照样例检查输入"):
    if not ok:
        raise ValueError(message)


def word(x):
    require(isinstance(x, str) and x.strip(), "需要非空字符串")
    return x.strip()


def sequence(x, empty=False):
    require(isinstance(x, list) and (empty or x), "需要列表，请检查是否缺少记录")
    return x


def identity(raw):
    key = word(raw).casefold()
    m = re.fullmatch(r"(?:arxiv:\s*|https://arxiv\.org/abs/)?(\d{2}(?:0[1-9]|1[0-2])\.\d{4,5})(?:v([1-9]\d{0,4}))?", key)
    if m:
        return "arxiv:" + m[1], int(m[2]) if m[2] else None
    d = re.fullmatch(r"(?:doi:\s*|https://doi\.org/)?(10\.\d{4,9}/[-._;()/:a-z0-9]+)", key)
    if d:
        return "doi:" + d[1], None
    raise ValueError("需要现代 arXiv 编号或受支持的 DOI")


def evaluate(data):
    start, end = (date.fromisoformat(word(data[k])) for k in ("start", "end"))
    require(start <= end, "日期窗口颠倒")
    topics = {word(t).casefold() for t in sequence(data["topics"])}
    seen = {}
    for key in sequence(data["seen"], empty=True):
        name, v = identity(key)
        seen[name] = max(v or 0, seen.get(name, 0))
    results = {}
    records = sequence(data["items"], empty=True)
    for item in records:
        name, v = identity(item["id"])
        when = date.fromisoformat(word(item["date"]))
        word(item["title"])
        require(type(item["code"]) is bool)
        matches = sorted({word(t).casefold() for t in sequence(item["tags"], empty=True)} & topics)
        if not matches or not start <= when <= end or (v or 0) <= seen.get(name, -1):
            continue
        if name in results and (v or 0) <= results[name][0]:
            continue
        priority = (len(matches), item["code"], when, name)
        results[name] = (v or 0, priority, "updates" if name in seen else "new",
                         {"id":item["id"], "title":item["title"], "matched":matches,
                          "code_reported":item["code"], "date":when.isoformat()})
    report = {"screened":len(records), "new":[], "updates":[]}
    for _, _, group, item in sorted(results.values(), key=lambda r:r[1], reverse=True):
        report[group].append(item)
    return report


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
