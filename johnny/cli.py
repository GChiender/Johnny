"""Johnny 的标准库命令行，默认只在本机处理。"""
import argparse
import json
import sqlite3
import sys
from pathlib import Path

from . import bridge, lab
from .catalog import Catalog
from .workspace import TRANSITIONS, Workspace


def arguments():
    p = argparse.ArgumentParser(prog="python -m johnny", description=__doc__)
    p.add_argument("--project", type=Path, default=Path.cwd(), help="当前项目的根目录")
    p.add_argument("--state", type=Path, help="自定本地数据目录，请放在项目外")
    sub = p.add_subparsers(dest="op", required=True)
    sub.add_parser("check", help="校验并列出技能")
    research = sub.add_parser("lab", help="运行离线科研工具")
    research.add_argument("tool", choices=lab.TOOLS)
    research.add_argument("source", nargs="?", type=Path, help="按该技能样例准备的 JSON")
    research.add_argument("--demo", action="store_true", help="分析随附的内置样例")
    install = sub.add_parser("install", help="安装技能，不覆盖已有改动")
    install.add_argument("--dest", type=Path, help="默认用户级 .agents/skills")
    for name, help_text in [("plan", "离线预览，不写任务"), ("add", "创建本地任务"),
                            ("ask", "创建并只读执行，使用 Codex 订阅额度")]:
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("goal")
        cmd.add_argument("--skill", action="append", default=[], help="显式指定专项技能，可重复")
        if name in ("add","ask"):
            cmd.add_argument("--due", help="ISO 8601 日期时间，需含时区")
            cmd.add_argument("--key", help="重复提交保护标识")
    for name, help_text in [
        ("show", "查看时间线"), ("export", "生成只读 Cockpit Markdown 到标准输出"),
        ("run", "调用本机 Codex 只读分析，将使用订阅额度"), ("reply", "补充要求，不自动执行"),
        ("forget", "撤销单条项目偏好或检查项"), ("complete", "手动完成"),
        ("pause", "暂停"), ("resume", "手动恢复"), ("cancel", "取消未在运行的任务")
    ]:
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("id")
        if name == "reply":
            cmd.add_argument("text")
    sub.add_parser("list", help="列出项目任务")
    sub.add_parser("brief", help="到期、待决、异常与接下来要做的事")
    sub.add_parser("recover", help="标记超期未回执的任务，不重试")
    sub.add_parser("lessons", help="查看当前项目的改进记录")
    remember = sub.add_parser("remember", help="保存或纠正一条表达习惯")
    remember.add_argument("topic")
    remember.add_argument("text")
    desk = sub.add_parser("serve", help="启动回环网页")
    desk.add_argument("--port", type=int, default=7731)
    desk.add_argument("--codex", action="store_true", help="允许页面显式发起只读 Codex 请求")
    return p


def dispatch(a):
    op = a.op
    if op == "lab":
        if a.demo == (a.source is not None):
            raise ValueError("请选择 --demo 或一个 JSON 输入文件")
        return lab.demo(a.tool) if a.demo else lab.run(a.tool, a.source)
    if op == "check":
        return Catalog().validate()
    if op == "install":
        return {"installed": Catalog().install(a.dest)}
    if op == "plan":
        return Catalog().plan(a.project, a.goal, extra=a.skill)
    w = Workspace(a.project, a.state)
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
        return w.brief()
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
    if op == "remember":
        return w.remember(a.topic, a.text)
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
