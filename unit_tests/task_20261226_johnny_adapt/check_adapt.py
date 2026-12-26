"""本地合成对照。没有训练大模型，也不以单元通过率替代实际检索观察。"""

import json
import tempfile
from collections import Counter
from pathlib import Path

from johnny.workspace import Workspace

TASKS = [
    ("双臂试验平台", "小鲸", "夹爪压力", "小鲸的标定文件", "小鲸 近期有哪些变化", "小鲸鱼"),
    ("离线评测数据", "K7V", "盲测清单", "k7v 复现细节", "K7V 的上限", "K7V3"),
    ("前向深度模组", "石榴", "安装定位", "石榴的图像", "看看石榴在哪", "石榴树"),
    ("桌面移动装置", "MANTA", "标准姿态", "Manta 接入实验", "MANTA 对比", "MANTAS"),
    ("研讨会选题", "茶歇", "活动提纲", "茶歇的顺序", "查询茶歇", "下午茶歇息"),
    ("导航验收流程", "P-503", "仿真路线", "p-503 迁移", "P-503 图表", "P-503x"),
]


def evaluate(w, cases):
    results = Counter()
    for phrase, truth in cases:
        hits = w.memory.search(phrase)["facts"]
        winner = hits[0]["title"] if hits else None
        if truth is None:
            results["false_match" if winner else "abstained"] += 1
        else:
            results["correct" if winner == truth else "wrong" if winner else "missed"] += 1
    return dict(results)


def main():
    with tempfile.TemporaryDirectory() as d:
        w = Workspace(d, Path(d) / "test")
        ids = {title: w.memory.put(title, text, "合成设备台账")["version"] for title, _, text, *_ in TASKS}
        independent = []
        for title, _, _, one, two, distractor in TASKS:
            independent.extend([(one, title), (two, title), (distractor, None), (title, title)])
        base = evaluate(w, independent)
        for title, cue, *_ in TASKS:
            for intent in ["负责人", "文献", "硬件"]:
                w.adapt.teach(f"{cue} {intent}", ids[title])
        reopened = Workspace(d, Path(d) / "test")
        after = evaluate(reopened, independent)
        assert len(reopened.adapt.report()["samples"]) == 3 * len(TASKS)
        assert after.get("correct", 0) > base.get("correct", 0) and not after.get("false_match")
        conflict = reopened.adapt.teach("小鲸 摄像头", ids[TASKS[2][0]])
        assert not reopened.memory.search("小鲸的标定文件")["facts"]
        reopened.adapt.undo(conflict["id"])
        assert evaluate(reopened, independent) == after
        print(
            json.dumps(
                dict(
                    before=base,
                    after=after,
                    cases=len(independent),
                    conflict_suspended=True,
                    rollback_verified=True,
                ),
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
