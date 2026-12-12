"""Johnny experiment · 只分析本地结构化数据。"""
import json
import sys
from pathlib import Path
import math
from collections import Counter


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


def integer(x, minimum=0):
    require(type(x) is int and x >= minimum, "整数类型或取值范围无效")
    return x


def distinct(items):
    require(len(set(items)) == len(items), "列表存在重复项")
    return items


def evaluate(data):
    hypothesis, metric = word(data["hypothesis"]), word(data["metric"])
    require(data["direction"] in ("min","max"))
    variants = distinct([word(data["baseline"])] + [word(v) for v in sequence(data["ablations"])])
    seeds = distinct([integer(s) for s in sequence(data["seeds"])])
    require(len(variants) * len(seeds) <= 10000, "单次设计上限 10000 组")
    split = data["splits"]
    require(set(split) == {"train","validation","test"})
    counts = Counter()
    for ids in split.values():
        counts.update(distinct([word(i) for i in sequence(ids)]))
    leaks = sorted(k for k, n in counts.items() if n > 1)
    # 同一随机种子下保留完整的基线与单因素比较。预算不足时不裁掉失败风险较大的配置。
    runs = [{"seed":s,"variant":v} for s in seeds for v in variants]
    budget = number(data["budget_minutes"])
    per = number(data["minutes_per_run"])
    require(budget >= 0 and per > 0, "预算不能为负，单次耗时必须为正")
    total = number(len(runs) * per)
    return {"hypothesis": hypothesis, "metric": metric, "direction":data["direction"], "runs":runs,
            "total_minutes":total, "shortfall":max(0,total-budget), "within_budget":total <= budget,
            "leaks":leaks, "ready":not leaks and total <= budget}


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
