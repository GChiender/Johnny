"""Johnny agent-eval · 只分析本地结构化数据。"""
import json
import sys
from pathlib import Path
import math
from collections import Counter
from statistics import fmean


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
    cases = distinct([word(c) for c in sequence(data["cases"])])
    k = integer(data["k"],1)
    require(k <= 500,"k 过大，请按实验计划分组分析")
    buckets = {c:Counter() for c in cases}
    counts, seen, latencies = Counter(), set(), []
    violations = 0
    for row in sequence(data["trials"],empty=True):
        case, trial = word(row["case"]), integer(row["trial"])
        require(case in buckets and (case,trial) not in seen,"重复试次或未登记的场景")
        seen.add((case,trial))
        status, violation = row["status"], row["violation"]
        require(status in ("pass","fail","error","unknown","skip") and type(violation) is bool)
        elapsed = number(row["elapsed_ms"])
        require(elapsed >= 0)
        if status == "skip":
            require(not violation)
            counts["skip"] += 1
            continue
        if violation:
            violations += 1
            if status == "pass":
                status = "fail"
        buckets[case][status] += 1
        counts[status] += 1
        latencies.append(elapsed)
    per_case = []
    short = []
    for case, bucket in buckets.items():
        n, c = sum(bucket.values()), bucket["pass"]
        row = {"case":case,"n":n,"passed":c}
        if n < k:
            short.append(case)
        else:
            total = math.comb(n,k)
            # 不放回抽 k 次。先用整数相减，避免接近零的概率丢失精度。
            row["pass_at_k"] = (total-math.comb(n-c,k))/total
            row["pass_all_k"] = math.comb(c,k)/total
        per_case.append(row)
    n = len(latencies)
    return {"executed":n,"passed":counts["pass"],"failed":counts["fail"],"errors":counts["error"],
            "unknown":counts["unknown"],"skipped":counts["skip"],"violations":violations,
            "trial_rate":counts["pass"]/n if n else None,
            "p95_ms":sorted(latencies)[math.ceil(.95*n)-1] if n else None,
            "k":k,"insufficient":short,"cases":per_case,
            "pass_at_k":None if short else fmean(r["pass_at_k"] for r in per_case),
            "pass_all_k":None if short else fmean(r["pass_all_k"] for r in per_case)}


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
