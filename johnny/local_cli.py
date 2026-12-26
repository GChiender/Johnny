"""本地研究和持续关注的命令行。文件只接受显式路径，网页没有路径参数。"""

import json
from pathlib import Path

from . import discovery, reader_io


def configure(sub):
    sub.add_parser("tour", help="在临时项目体验自主发现、复核与撤回")
    sub.add_parser("observation-sample", help="输出一份可编辑的合成配对观测")
    probe = sub.add_parser("probe", help="离线比较 JSON 观测，不存储")
    probe.add_argument("file", type=Path)
    keep = sub.add_parser("keep", help="将本机文稿显式加入项目资料库")
    keep.add_argument("file", type=Path)
    keep.add_argument("--title", help="材料名，默认使用文件名")
    keep.add_argument("--previous", help="替换材料时须给出原版本")
    keep.set_defaults(handler=store_source)
    for name, help_text, fn in [
        ("library", "资料清单", lambda w, a: w.library.list()),
        ("discover", "从现有资料中发掘问题，不写入结果", lambda w, a: w.library.scan()),
        ("think", "检查新增材料、复核一份观测并更新发现；尊重暂停状态", lambda w, a: w.pulse.tick()),
    ]:
        sub.add_parser(name, help=help_text).set_defaults(handler=fn)
    for cmd, key, help_text, fn in [
        ("remove-source", "version", "移除项目内的材料副本", lambda w, a: w.library.remove(a.version)),
        ("investigate", "query", "跨资料、事实和有出处的旧答复调查", lambda w, a: w.library.ask(a.query)),
        ("follow", "query", "在本项目持续关注一个本地问题", lambda w, a: w.pulse.follow(a.query)),
        ("unfollow", "id", "停止关注一个问题", lambda w, a: w.pulse.unfollow(a.id)),
        ("finding-draft", "version", "从一条发现生成本机草稿", lambda w, a: w.pulse.draft(a.version)),
        (
            "finding-task",
            "version",
            "按共享范围生成待审阅的后续任务草稿，不保存或提交",
            lambda w, a: w.pulse.task(a.version),
        ),
        ("study", "id", "查看一个实验和历次复核", lambda w, a: w.trials.get(a.id)),
    ]:
        entry = sub.add_parser(cmd, help=help_text)
        entry.add_argument(key)
        entry.set_defaults(handler=fn)
    pulse = sub.add_parser("pulse", help="查看、暂停或恢复本项目主动检查")
    pulse.add_argument("action", choices=["list", "pause", "resume"], nargs="?", default="list")
    pulse.add_argument("--hidden", action="store_true", help="同时显示隐藏的发现")
    pulse.set_defaults(handler=control)
    rate = sub.add_parser("react", help="对发现做标记，reset 可撤回")
    rate.add_argument("version")
    rate.add_argument("action", choices=["useful", "read", "mute", "reset"])
    rate.set_defaults(handler=lambda w, a: w.pulse.react(a.version, a.action))
    studies = sub.add_parser("studies", help="已保存的配对观测")
    studies.add_argument("--offset", type=int, default=0)
    studies.set_defaults(handler=lambda w, a: w.trials.studies(a.offset))
    submit = sub.add_parser("observe", help="加入一份本机观测，等待主动复核")
    submit.add_argument("file", type=Path)
    submit.set_defaults(handler=lambda w, a: w.trials.observe(load(a.file)))
    for cmd, help_text, fn in [
        ("extend", "追加留出观测 JSON 数组", lambda w, a: w.trials.extend(a.id, a.version, load(a.file))),
        ("replay", "用给定条件 JSON 离线复演", lambda w, a: w.trials.replay(a.id, a.version, load(a.file))),
        ("remove-study", "移除这项研究和本机数据副本", lambda w, a: w.trials.remove(a.id, a.version)),
    ]:
        entry = sub.add_parser(cmd, help=help_text)
        entry.add_argument("id")
        entry.add_argument("version")
        if cmd != "remove-study":
            entry.add_argument("file", type=Path)
        entry.set_defaults(handler=fn)


def store_source(w, a):
    doc = reader_io.load_source(a.file)
    return w.library.add(doc["title"] if a.title is None else a.title, doc["text"], previous=a.previous)


def control(w, a):
    if a.action == "list":
        return w.pulse.feed(hidden=a.hidden)
    return w.pulse.control(a.action == "pause", w.pulse.summary()["epoch"])


def load(file):
    raw = file.expanduser()
    resolved = raw.resolve()
    try:
        for item in (raw, resolved):
            reader_io._allowed(item, extensions={".json"})
    except ValueError as exc:
        raise ValueError("观测只接受显式提供的非凭证 JSON 文件") from exc
    if not resolved.is_file():
        raise ValueError("请提供可读的本地 JSON 文件")
    with resolved.open("rb") as stream:
        body = stream.read(3_145_729)
    if len(body) > 3_145_728:
        raise ValueError("观测文件大小不得超过 3 MiB")
    try:
        return discovery.decode(body.decode("utf-8-sig"))
    except (ValueError, RecursionError, json.JSONDecodeError) as exc:
        raise ValueError("请核对 JSON 的编码、嵌套、重复字段和数值") from exc
