"""示例只在临时项目运行，用真实接口演练证据变化、学习和撤回。"""

import tempfile
from contextlib import contextmanager
from pathlib import Path

from .workspace import Workspace


def example():
    return dict(
        title="合成示例 · 标注流程的复核分",
        baseline="原流程",
        direction="max",
        metric="复核分",
        min_gain=1,
        max_loss=0,
        rows=[
            dict(
                stage=phase,
                block=f"{phase}-{index}",
                factors={"环境": condition},
                scores={"原流程": 72, "双次核对": new},
            )
            for phase in ("train", "test")
            for index in range(1, 5)
            for condition, new in (("低照度", 86 + index), ("常规", 62 + index))
        ],
    )


def counterexample():
    return dict(
        stage="test", block="test-5", factors={"环境": "低照度"}, scores={"原流程": 72, "双次核对": 54}
    )


def _synthetic_history(w):
    # 复用真实状态转换，内容只来自下列合成样本。
    for i, goal in enumerate(("整理相机时延曲线的统计量", "补充相机时延曲线的图注"), 1):
        job = w.add(goal)["id"]
        w.finish(
            job,
            w.start(job),
            dict(
                status="waiting",
                answer="需要确认采集条件。",
                question="采集时钟？",
                evidence=[],
                reflection="none",
            ),
        )
        w.reply(job, "本轮按主机单调时钟核对。")
        w.finish(
            job,
            w.start(job),
            dict(
                status="done",
                answer="合成样本已按同一时钟核对。",
                question="",
                evidence=[f"演示校准单第 {i} 行"],
                reflection="none",
            ),
        )
    w.add("给相机时延曲线标上单位")


@contextmanager
def session():
    """与默认项目路径、真实状态目录和订阅入口彻底分开的临时体验。"""
    with tempfile.TemporaryDirectory(prefix="Johnny-Demo-") as tmp:
        root = Path(tmp)
        project = root / "机器人研究组"
        project.mkdir()
        w = Workspace(project, root / "state")
        w.library.add(
            "组会纪要 · 视觉延迟预算", "相机延迟 ≤ 80 ms\n待核实：主试验台？\n对照实验编号 ARM-207。"
        )
        w.library.add("ARM-207 · 第一轮采样", "相机延迟 = 0.103 s\n重做同步后再采一组，保持光照条件一致。")
        w.pulse.tick()
        old = w.memory.put("主试验台", "B-2 双臂标定台", "演示清单第 2 行")
        current = w.memory.put(
            "主试验台", "E-7 双臂台", "演示变更单第 5 项", previous=old["version"], aliases=["标定工位"]
        )
        w.memory.put("备用平台", "C-2 单臂台", "演示设备清单第 8 行")
        for phrase in ("小鲸 样本", "小鲸 标定", "小鲸 时钟"):
            w.adapt.teach(phrase, current["version"])
        _synthetic_history(w)
        submitted = w.trials.observe(example())
        w.pulse.tick()
        study = w.trials.get(submitted["id"])
        w.demo = dict(
            synthetic=True, study=study["id"], version=study["version"], counterexample=[counterexample()]
        )
        yield w


def run():
    with tempfile.TemporaryDirectory(prefix="Johnny-Tour-") as temp:
        root = Path(temp)
        w = Workspace(root, root / "state")
        w.library.add("组会纪要", "待核实：主试验台？")
        w.pulse.tick()
        revisit = [w.pulse.feed()["items"][0]["status"]]
        first = w.memory.put("主试验台", "E-7 双臂台", "合成设备记录")
        w.pulse.tick()
        revisit.append(w.pulse.feed()["items"][0]["status"])
        other = w.memory.put("备用平台", "C-2", "合成备用记录")

        def state():
            rules = w.adapt.report()["rules"]
            return next(r["state"] for r in rules if r["cue"] == "小鲸")

        for word in ["样本", "标定"]:
            w.adapt.teach(f"小鲸 {word}", first["version"])
        learning = [state()]
        w.adapt.teach("小鲸 时钟", first["version"])
        learning.append(state())
        w.adapt.teach("小鲸 日程", other["version"])
        learning.append(state())

        dataset = example()
        rows = dataset.pop("rows")
        entry = w.trials.observe(dict(dataset, rows=[r for r in rows if r["stage"] == "train"]))
        w.pulse.tick()
        study = w.trials.get(entry["id"])
        research = [study["status"]]
        w.trials.extend(entry["id"], study["version"], [r for r in rows if r["stage"] == "test"])
        w.pulse.tick()
        tested = w.trials.get(entry["id"])
        research.append(tested["status"])
        w.trials.extend(entry["id"], tested["version"], [counterexample()])
        w.pulse.tick()
        final = w.trials.get(entry["id"])
        research.append(final["status"])
        return dict(
            synthetic=True,
            revisit=revisit,
            learning=learning,
            research=research,
            question=tested["report"]["question"],
            verified=tested["report"]["validation"],
            latest=final["report"]["next"],
            summary="合成演示。设备记录补齐旧问题。相反标注暂停了简称联想。新观测使原方案被撤回。",
        )
