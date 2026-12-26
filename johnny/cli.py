"""Johnny 的标准库命令行，默认只在本机处理。"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

from . import bridge, discovery, lab, learning, local_cli, reading, reader_io, tour
from .catalog import Catalog
from .workspace import TRANSITIONS, Workspace


def arguments():
    p = argparse.ArgumentParser(prog="python -m johnny", description=__doc__)
    p.add_argument("--project", type=Path, default=Path.cwd(), help="当前项目的根目录")
    p.add_argument("--state", type=Path, help="自定本地数据目录，请放在项目外")
    sub = p.add_subparsers(dest="op", required=True)
    local_cli.configure(sub)
    sub.add_parser("check", help="校验并列出技能")
    teach = sub.add_parser("teach", help="标注一次本机检索应选的事实，例如“小鲸 轮速”")
    teach.add_argument("query")
    teach.add_argument("version")
    sub.add_parser("unlearn", help="撤回单条检索标注").add_argument("id")
    sub.add_parser("evolution", help="查看本项目的简称、试验、反例和撤销编号")
    fact = sub.add_parser("fact", help="登记一条可按时间回看的项目事实")
    fact.add_argument("title")
    fact.add_argument("text")
    fact.add_argument("--source", required=True)
    fact.add_argument("--alias", dest="aliases", action="append", help="同一对象的别名，可重复")
    fact.add_argument("--expires", help="带时区的到期时刻")
    fact.add_argument("--previous", help="修正已有事实时注明上一个版本")
    fact.add_argument("--share", action="store_true", help="允许显式调用模型时带入当前版本")
    recall = sub.add_parser("recall", help="在本机检索当前事实和有出处的历史答复")
    recall.add_argument("query")
    recall.add_argument("--at", help="回顾指定时刻当时已知的记录，需包含时区")
    recall.add_argument("--limit", type=int, default=6)
    shelf = sub.add_parser("shelf", help="列出项目事实和到期状态")
    shelf.add_argument("--offset", type=int, default=0)
    for op, help_text in (("versions", "查看事实修订记录"), ("erase-fact", "按当前版本移除该事实的所有版本")):
        sub.add_parser(op, help=help_text).add_argument("version")
    search = sub.add_parser("find", help="只在本项目的任务、历史和依据中检索")
    search.add_argument("query")
    search.add_argument("--scope", choices=("all", "open", "attention", "closed"), default="all")
    search.add_argument("--offset", type=int, default=0)
    schedule = sub.add_parser("deadline", help="调整或清除任务的截止时间")
    schedule.add_argument("id")
    schedule.add_argument("due", nargs="?", help="含时区的 ISO 8601 时间")
    schedule.add_argument("--clear", action="store_true")
    schedule.add_argument("--version", type=int, help="要求与 show 返回的版本一致")
    study = sub.add_parser("read", help="从本机文本或 PDF 中定位原文，不调用模型")
    study.add_argument("files", nargs="+", type=Path, help="最多三份 .txt、.md 或 .pdf 文稿")
    study.add_argument("--question", default="", help="中文或英文关键词和问题")
    study.add_argument("--mode", choices=reading.MODES, default="read")
    study.add_argument("--format", choices=("json", "md"), default="json")
    research = sub.add_parser("lab", help="运行离线科研工具")
    research.add_argument("tool", choices=lab.TOOLS)
    research.add_argument("source", nargs="?", type=Path, help="按该技能样例准备的 JSON")
    research.add_argument("--demo", action="store_true", help="分析随附的内置样例")
    install = sub.add_parser("install", help="安装技能，不覆盖已有改动")
    install.add_argument("--dest", type=Path, help="默认用户级 .agents/skills")
    install.add_argument(
        "--preview", action="store_true", help="只列出拟安装、拟升级、一致和冲突项，不写入"
    )
    install.add_argument("--upgrade", action="store_true", help="备份并升级与已知原版完全一致的旧技能")
    for name, help_text in [("plan", "离线预览，不写任务"), ("add", "创建本地任务"),
                            ("ask", "创建并只读执行，使用 Codex 订阅额度")]:
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("goal")
        cmd.add_argument("--skill", action="append", default=[], help="显式指定专项技能，可重复")
        if name in ("add","ask"):
            cmd.add_argument("--due", help="ISO 8601 日期时间，需含时区")
            cmd.add_argument("--key", help="重复提交保护标识")
    for name, help_text in [
        ("show", "查看时间线"),
        ("export", "生成只读 Cockpit Markdown 到标准输出"),
        ("journal", "导出当前任务的 Markdown 记录及依据"),
        ("run", "调用本机 Codex 只读分析，将使用订阅额度"),
        ("reply", "补充要求，不自动执行"),
        ("forget", "撤销单条项目偏好或检查项"),
        ("complete", "手动完成"),
        ("pause", "暂停"),
        ("resume", "手动恢复"),
        ("cancel", "取消未在运行的任务"),
    ]:
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("id")
        if name == "reply":
            cmd.add_argument("text")
    sub.add_parser("list", help="列出项目任务")
    brief = sub.add_parser("brief", help="到期、待决、异常与接下来要做的事")
    brief.add_argument("--research", action="store_true", help="附上至多三项最新未读发现")
    sub.add_parser("recover", help="标记超期未回执的任务，不重试")
    sub.add_parser("lessons", help="查看当前项目的改进记录")
    feedback = sub.add_parser("feedback", help="评价最新答复或撤回反馈，人工评价优先于自评")
    feedback.add_argument("id")
    feedback.add_argument("value", choices=learning.VALUES)
    feedback.add_argument("--receipt", type=int, help="校验答复版本，默认读取当前版本")
    signals = sub.add_parser("signals", help="查看一条检查项的来源任务")
    signals.add_argument("id")
    signals.add_argument("--offset", type=int, default=0)
    remember = sub.add_parser("remember", help="保存或纠正一条表达习惯")
    remember.add_argument("topic")
    remember.add_argument("text")
    remember.add_argument("--skill", help="只在指定专项技能生效，默认整个项目")
    desk = sub.add_parser("serve", help="启动回环网页")
    desk.add_argument("--port", type=int, default=7731)
    mode = desk.add_mutually_exclusive_group()
    mode.add_argument("--codex", action="store_true", help="允许页面显式发起只读 Codex 请求")
    mode.add_argument("--demo", action="store_true", help="用临时合成项目体验研究和撤回，忽略项目与状态路径")
    return p


def dispatch(a):
    op = a.op
    if op == "tour":
        return tour.run()
    if op == "serve" and a.demo:
        from .desk import serve
        with tour.session() as demo:
            print("正在体验合成项目。退出服务后清除临时记录，请勿放入真实敏感资料。", flush=True)
            return serve(demo, a.port)
    if op == "observation-sample":
        return tour.example()
    if op == "probe":
        return discovery.probe(local_cli.load(a.file))
    if op == "read":
        if len(a.files) > 3:
            raise ValueError("一次最多读取三份文稿")
        report = reading.study([reader_io.load_source(f) for f in a.files], a.question, a.mode)
        return reading.render(report) if a.format == "md" else report
    if op == "lab":
        if a.demo == (a.source is not None):
            raise ValueError("请选择 --demo 或一个 JSON 输入文件")
        return lab.demo(a.tool) if a.demo else lab.run(a.tool, a.source)
    if op == "check":
        return Catalog().validate()
    if op == "install":
        if a.preview or a.upgrade:
            return Catalog().manage(a.dest, upgrade=a.upgrade, preview=a.preview)
        return {"installed": Catalog().install(a.dest)}
    if op == "plan":
        return Catalog().plan(a.project, a.goal, extra=a.skill)
    w = Workspace(a.project, a.state)
    if hasattr(a, "handler"):
        return a.handler(w, a)
    if op == "teach":
        return w.adapt.teach(a.query, a.version)
    if op == "unlearn":
        return w.adapt.undo(a.id)
    if op == "evolution":
        return w.adapt.report()
    if op == "fact":
        return w.memory.put(a.title, a.text, a.source, aliases=a.aliases, expires=a.expires,
                            previous=a.previous, share=a.share)
    if op == "recall":
        return w.memory.search(a.query, at=a.at, limit=a.limit)
    if op == "shelf":
        return w.memory.registry(a.offset)
    if op == "versions":
        return w.memory.history(a.version)
    if op == "erase-fact":
        return w.memory.erase(a.version)
    if op == "find":
        return w.find(a.query, a.scope, a.offset)
    if op == "journal":
        return w.journal(a.id)
    if op == "deadline":
        if a.clear == (a.due is not None):
            raise ValueError("请指定含时区的新时间或单独使用 --clear")
        version = w.get(a.id)["version"] if a.version is None else a.version
        return w.schedule(a.id, a.due, version)
    if op == "serve":
        from .desk import serve
        return serve(w, a.port, a.codex)
    if op == "add":
        return w.add(a.goal, due=a.due, key=a.key, extra=a.skill)
    if op == "ask":
        w.recover()
        job, lease = w.submit_once(a.goal, due=a.due, key=a.key, extra=a.skill)
        return bridge.execute(w, job["id"], lease=lease) if lease else w.get(job["id"])
    if op == "show":
        return w.get(a.id)
    if op == "list":
        return w.list()
    if op == "brief":
        daily = w.brief()
        if a.research:
            daily["research"] = w.pulse.digest()
        return daily
    if op == "recover":
        return {"recovered": w.recover()}
    if op == "reply":
        return w.reply(a.id, a.text)
    if op in TRANSITIONS:
        return w.change(a.id, op)
    if op == "export":
        return bridge.cockpit(w, a.id)
    if op == "run":
        return bridge.execute(w, a.id)
    if op == "lessons":
        return w.lessons()
    if op == "feedback":
        job = w.get(a.id)
        previous = job["feedback"] or {}
        receipt = a.receipt
        if receipt is None:
            receipt = previous.get("receipt", job["version"]) if a.value == "clear" else job["version"]
        return {"feedback": w.feedback(a.id, a.value, receipt, previous.get("revision"))}
    if op == "signals":
        return w.signals(a.id, a.offset)
    if op == "remember":
        return w.remember(a.topic, a.text, skill=a.skill)
    if op == "forget":
        w.forget(a.id)
        return {"removed": True}
    raise ValueError("不支持的操作")


def main(argv=None):
    if argv is None and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    a = arguments().parse_args(argv)
    try:
        result = dispatch(a)
    except (ValueError, KeyError, OSError, sqlite3.Error) as exc:
        print(f"Johnny 无法完成请求。{exc}", file=sys.stderr)
        return 2
    if isinstance(result, str):
        print(result, end="")
    elif result is not None:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    if a.op in ("run","ask") and result["status"] in ("failed","unknown"):
        return 1
    return 0
