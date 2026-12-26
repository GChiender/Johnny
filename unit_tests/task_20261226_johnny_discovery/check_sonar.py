"""UCI 194 的可复现离线实验。不执行下载，不读取类别字段，不输出原始数据。"""

import argparse
import csv
import hashlib
import io
import json
import math
import statistics
import zipfile
from collections import defaultdict
from pathlib import Path

from johnny.discovery import probe

EXPECTED = "6e9728dedef8b35e31ba0be11aea85aa53bd248ab33652777df81b95a4cc8c00"


def load(source):
    with zipfile.ZipFile(source) as z:
        entry = z.getinfo("sensor_readings_24.data")
        if entry.file_size != 875878:
            raise ValueError("数据文件与记录的 UCI 194 版本不同")
        raw = z.read(entry)
    if hashlib.sha256(raw).hexdigest() != EXPECTED:
        raise ValueError("请核对原始文件摘要")
    rows = [[float(x) for x in r[:24]] for r in csv.reader(io.StringIO(raw.decode("ascii")))]
    assert len(rows) == 5456 and all(len(r) == 24 for r in rows)
    return rows


def measure(rows, start, stage):
    parts = defaultdict(list)
    for i, row in enumerate(rows, start):
        target, a, b = row[0], row[1], row[23]
        features = {
            "两侧差值": "大" if abs(a - b) > 0.5 else "小",
            "较小读数": "低" if min(a, b) < 1 else "高",
            "外侧关系": "US3 较大" if row[2] > row[22] else "US3 不大于 US23",
        }
        scores = {
            k: abs(target - value)
            for k, value in [
                ("US2", a),
                ("US24", b),
                ("均值", (a + b) / 2),
                ("较小值", min(a, b)),
            ]
        }
        parts[str(i // 64), tuple(features.items())].append(scores)
    return [
        dict(
            block=key,
            stage=stage,
            factors=dict(factors),
            count=len(scores),
            scores={k: statistics.fmean(r[k] for r in scores) for k in scores[0]},
        )
        for (key, factors), scores in parts.items()
    ]


def check(source):
    rows = load(source)
    data = dict(
        title="超声波读数离线填补",
        metric="US1 平均绝对误差",
        baseline="US2",
        direction="min",
        min_gain=0.005,
        max_loss=0.25,
        rows=measure(rows[:3328], 0, "train"),
    )
    explore = probe(data)
    verification = measure(rows[3456:], 3456, "test")
    full = probe({**data, "rows": data["rows"] + verification})
    assert all(full[k] == explore[k] for k in ("training_id", "candidate", "search", "question"))
    if full["candidate"]:
        # 直接按原始行复算组均改善，不调用待测程序的匹配或打分函数。
        rule = full["candidate"]
        differences = defaultdict(list)
        for i, v in enumerate(rows[3456:], 3456):
            a, b = v[1], v[23]
            values = [
                ("两侧差值", ("小", "大")[abs(a - b) > 0.5]),
                ("较小读数", ("低", "高")[min(a, b) >= 1]),
                ("外侧关系", ("US3 较大", "US3 不大于 US23")[v[2] <= v[22]]),
            ]
            eligible = set(rule["when"].items()).issubset(values)
            choice = rule["choose"] if eligible else rule["otherwise"]
            estimate = {"US2": a, "US24": b, "均值": 0.5 * (a + b), "较小值": min(a, b)}[choice]
            differences[i // 64].append(abs(a - v[0]) - abs(estimate - v[0]))
        gain = statistics.mean(statistics.mean(v) for v in differences.values())
        assert math.isclose(gain, full["validation"]["gain"], abs_tol=1e-10)
    return dict(train=3328, gap=128, test=2000, raw_sha256=EXPECTED, initial=explore["status"], final=full)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("zip", type=Path, help="UCI 194 原始 ZIP")
    print(json.dumps(check(parser.parse_args().zip), ensure_ascii=False, indent=2))
