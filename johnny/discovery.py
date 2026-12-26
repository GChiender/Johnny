"""从配对测量中找问题。候选只用探索组生成，留出组仅能否决或支持冻结的候选。"""

import hashlib
import itertools
import json
import math
from collections import defaultdict
from dataclasses import dataclass

from .lexicon import field, normalize

MAX_ROWS = 1500
MIN_BLOCKS = 3
_ATTRIBUTES = {"title", "metric", "direction", "baseline", "min_gain", "max_loss", "rows"}
_REQUIRED = {"block", "stage", "factors", "scores"}


def canonical(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"), sort_keys=True)


def decode(text):
    def unique(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("JSON 含重复字段")
        return result

    def finite(value):
        parsed = float(value)
        if not math.isfinite(parsed):
            raise ValueError("JSON 数字超出范围")
        return parsed

    return json.loads(text, object_pairs_hook=unique, parse_constant=finite, parse_float=finite)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def require(condition, message="请核对配对数据的字段、类型或范围"):
    if not condition:
        raise ValueError(message)


def number(value):
    require(type(value) in (int, float) and -1e12 <= value <= 1e12)
    return value


def label(value, size=48):
    text = field(value, size)
    require(text == value, "条件和组名不应含首尾空格")
    return text


def columns(data, low, high, convert):
    require(isinstance(data, dict) and low <= len(data) <= high)
    out = {label(k): convert(v) for k, v in data.items()}
    require(len(set(map(normalize, out))) == len(out), "列名重复")
    return out


def normalize_data(dataset):
    require(isinstance(dataset, dict) and dataset.keys() == _ATTRIBUTES)
    data = {k: label(dataset[k], 100 if k == "title" else 48) for k in ("title", "metric", "baseline")}
    require(dataset["direction"] in ("min", "max"))
    data["direction"] = dataset["direction"]
    for key in ("min_gain", "max_loss"):
        data[key] = number(dataset[key])
        require(data[key] >= 0)
    rows = dataset["rows"]
    require(isinstance(rows, list) and 1 <= len(rows) <= MAX_ROWS, "请提供 1 至 1500 条配对观测")
    seen, blocks, levels, parsed = set(), {}, defaultdict(dict), []
    for row in rows:
        require(isinstance(row, dict) and _REQUIRED <= row.keys() <= _REQUIRED | {"count", "blocked"})
        block = label(row["block"])
        stage = row["stage"]
        require(stage in ("train", "test"))
        current = blocks.setdefault(normalize(block), (block, stage))
        require(current == (block, stage), "同一组不能跨分区或使用两种拼写")
        count = row.get("count", 1)
        require(type(count) is int and 1 <= count <= 1_000_000)
        factors = columns(row["factors"], 1, 5, label)
        scores = columns(row["scores"], 2, 6, number)
        require(data["baseline"] in scores)
        if parsed:
            require(
                factors.keys() == parsed[0]["factors"].keys() and scores.keys() == parsed[0]["scores"].keys(),
                "每条观测须有相同的因素和配对方案",
            )
        blocked = row.get("blocked", [])
        require(
            isinstance(blocked, list)
            and len(blocked) <= len(scores)
            and all(isinstance(x, str) and x in scores for x in blocked)
            and len(blocked) == len(set(blocked))
        )
        for key, value in factors.items():
            values = levels[key]
            require(
                values.setdefault(normalize(value), value) == value and len(values) <= 16,
                "每个因素最多 16 种取值，同一取值用统一拼写",
            )
        ident = block, tuple(sorted(factors.items()))
        require(ident not in seen, "同组同条件只保留一条配对汇总，用 count 指明样本量")
        seen.add(ident)
        parsed.append(
            dict(
                block=block, stage=stage, factors=factors, scores=scores, blocked=sorted(blocked), count=count
            )
        )
    require(any(r["stage"] == "train" for r in parsed), "没有可选题的探索组")
    data["rows"] = sorted(parsed, key=lambda r: (r["block"], sorted(r["factors"].items())))
    return data


@dataclass
class Partition:
    rows: list
    baseline: str
    direction: int
    totals: dict
    base_mean: float

    @classmethod
    def build(cls, data, rows):
        base = data["baseline"]
        counts = defaultdict(int)
        for r in rows:
            counts[r["block"]] += r["count"]
        mean = math.fsum(r["scores"][base] * r["count"] / counts[r["block"]] for r in rows) / max(
            1, len(counts)
        )
        return cls(rows, base, 1 if data["direction"] == "max" else -1, dict(counts), mean)

    def assess(self, subset, option, max_loss):
        # 组内按样本数加权，组间等权。未切换的条件对改善贡献为零。
        affected, unsafe, failures, deltas = set(), set(), set(), []
        worst = None
        for row in subset:
            group = row["block"]
            affected.add(group)
            if option in row["blocked"]:
                unsafe.add(group)
            gain = self.direction * (row["scores"][option] - row["scores"][self.baseline])
            if gain < -max_loss:
                failures.add(group)
            worst = gain if worst is None else min(worst, gain)
            deltas.append(gain * row["count"] / self.totals[group])
        improvement = math.fsum(deltas) / len(self.totals) if self.totals else None
        return dict(
            gain=improvement,
            baseline=self.base_mean if self.totals else None,
            value=self.base_mean + improvement * self.direction if self.totals else None,
            blocks=len(self.totals),
            affected=len(affected),
            need=max(0, MIN_BLOCKS - len(affected)),
            worst=worst,
            blocked=sorted(unsafe),
            loss_blocks=sorted(failures),
        )


def _slices(rows):
    buckets = defaultdict(list)
    for row in rows:
        factors = sorted(row["factors"].items())
        for size in range(3):
            for keys in itertools.combinations(factors, size):
                buckets[keys].append(row)
    return buckets


def passes(stats, minimum):
    return (
        not stats["blocked"]
        and not stats["loss_blocks"]
        and not stats["need"]
        and stats["gain"] > 0
        and stats["gain"] >= minimum
    )


def discover(data, train):
    """枚举全局、单因素和两因素的替换方案。只在训练分区内决定是否研究。"""
    part = Partition.build(data, train)
    options = sorted(set(train[0]["scores"]) - {part.baseline})
    ranked = []
    global_best = None
    tested = rejected = 0
    promising_blocked = sparse = False
    for condition, rows in sorted(_slices(train).items()):
        for option in options:
            tested += 1
            stats = part.assess(rows, option, data["max_loss"])
            if not condition and (global_best is None or stats["gain"] > global_best["gain"]):
                global_best = dict(stats, choose=option)
            if stats["blocked"]:
                rejected += 1
                promising_blocked |= stats["gain"] > 0
            if stats["need"] and stats["gain"] > 0:
                sparse = True
            if passes(stats, data["min_gain"]):
                ranked.append((stats["gain"], -len(condition), stats["affected"], condition, option, stats))
    diagnostic = {
        "tested": tested,
        "eligible": len(ranked),
        "excluded": rejected,
        "global": global_best,
        "best": None,
    }
    if any(part.baseline in r["blocked"] for r in train):
        return None, diagnostic, "blocked"
    if not ranked:
        if promising_blocked:
            status = "blocked"
        elif sparse or len(part.totals) < MIN_BLOCKS:
            status = "inadequate"
        else:
            status = "stable"
        return None, diagnostic, status
    _, _, _, condition, option, best = max(ranked, key=lambda row: row[:3])
    diagnostic["best"] = best
    return dict(when=dict(condition), choose=option, otherwise=part.baseline), diagnostic, None


def matches(rule, factors):
    return all(factors.get(k) == v for k, v in rule["when"].items())


def evaluate(data, rows, rule):
    part = Partition.build(data, rows)
    # 分列见过的取值不能为新组合背书。未覆盖的观测保持对照，仍计入分母。
    observed = {tuple(sorted(r["factors"].items())) for r in data["rows"] if r["stage"] == "train"}
    covered = [r for r in rows if tuple(sorted(r["factors"].items())) in observed]
    subset = [r for r in covered if matches(rule, r["factors"])]
    result = part.assess(subset, rule["choose"], data["max_loss"])
    result["unseen"] = len(rows) - len(covered)
    blocked = {r["block"] for r in rows if part.baseline in r["blocked"]}
    result["blocked"] = sorted(blocked.union(result["blocked"]))
    if result["blocked"]:
        state = "blocked"
    elif result["loss_blocks"]:
        state = "refuted"
    elif result["need"]:
        state = "unconfirmed"
    elif passes(result, data["min_gain"]):
        state = "supported"
    else:
        state = "refuted"
    return state, result


def advice(status, check):
    if status == "unconfirmed":
        return f"按冻结的条件补采至少 {check['need']} 个新组，保留原版和候选的配对结果。"
    return {
        "supported": "仅用于这批数据的离线比较。继续用后续观测复核，若遇反例则撤回。",
        "stable": "探索范围内没有符合门槛的替换，保留原始对照，优先检查未覆盖条件。",
        "blocked": "出现禁止项。停止推荐，复查对应分组及原始记录。",
        "refuted": "保留反例并停止推荐。若修改假设，请用全新留出组另行研究。",
        "inadequate": "至少需要三个不同的探索组覆盖候选条件。单组重复不能代替新组。",
        "revoked": "后续批次未通过原定标准，已撤回先前的离线方案。请检查首次退化的组。",
    }[status]


def analyze(data):
    train = [r for r in data["rows"] if r["stage"] == "train"]
    frozen = digest({**data, "rows": train})
    candidate, search, state = discover(data, train)
    check = None
    title, base, metric = data["title"], data["baseline"], data["metric"]
    question = f"在{title}中，有没有方案比{base}更适合改善{metric}？"
    if candidate:
        condition = "、".join(f"{k}为{v}" for k, v in candidate["when"].items()) or "全部条件"
        question = f"当{condition}时，将{base}换成{candidate['choose']}，能否改善{metric}并满足退化限制？"
        state, check = evaluate(data, [r for r in data["rows"] if r["stage"] == "test"], candidate)
    return dict(
        **{k: v for k, v in data.items() if k != "rows"},
        training_id=frozen,
        question=question,
        status=state,
        search=search,
        candidate=candidate,
        validation=check,
        solution=candidate if state == "supported" else None,
        next=advice(state, check),
        offline=True,
    )


def probe(dataset):
    return analyze(normalize_data(dataset))
