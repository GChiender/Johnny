"""Johnny literature-map · 只分析本地结构化数据。"""
import json
import sys
from pathlib import Path
import math
import re


def require(ok, message="请对照样例检查输入"):
    if not ok:
        raise ValueError(message)


def word(x):
    require(isinstance(x, str) and x.strip(), "需要非空字符串")
    return x.strip()


def sequence(x, empty=False):
    require(isinstance(x, list) and (empty or x), "需要列表，请检查是否缺少记录")
    return x


def number(x):
    require(type(x) in (int, float) and math.isfinite(x), "需要有限实数")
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


FIELDS = ("task", "dataset", "split", "metric", "unit", "protocol")


def evaluate(data):
    records = sequence(data["records"], empty=True)
    missing, selected, excluded = [], {}, 0
    identities = [identity(row["id"]) for row in records]
    revoked = {work for (work, _), row in zip(identities, records) if row["status"] == "retracted"}
    duplicates, revisions = 0, {}
    for i, ((work, version), rec) in enumerate(zip(identities, records), 1):
        require(rec["status"] in ("included", "excluded", "retracted"))
        if work in revoked or rec["status"] != "included":
            excluded += 1
            continue
        if any(not isinstance(rec.get(k), str) or not rec[k].strip() for k in FIELDS) or rec.get("value") is None:
            missing.append(i)
            continue
        value = number(rec["value"])
        if rec["unit"].strip() in ("%", "ratio"):
            require(0 <= value <= (100 if rec["unit"].strip() == "%" else 1), "百分数或比例越界")
        dims = tuple(rec[k].strip() for k in FIELDS)
        key = work, dims
        revision = key, version
        if revision in revisions and value != revisions[revision]:
            raise ValueError("同版本相同条件出现冲突值，请先核实")
        revisions[revision] = value
        if key in selected:
            old_version, _ = selected[key]
            duplicates += 1
            if (old_version or 0) >= (version or 0):
                continue
        selected[key] = (version, value)
    groups = {}
    for (work, dims), (version, value) in selected.items():
        cluster = groups.setdefault(dims, {"conditions":dict(zip(FIELDS,dims)), "works":[], "values":[]})
        cluster["works"].append(work + (f"v{version}" if version else ""))
        cluster["values"].append(value)
    return {"screened_rows": len(records), "unique_works": len({k for k, _ in identities}),
            "duplicates":duplicates, "excluded":excluded, "incomplete":missing,
            "comparable_groups":sum(len(g["works"]) > 1 for g in groups.values()),
            "groups":list(groups.values())}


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
