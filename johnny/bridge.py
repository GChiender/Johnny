"""只在显式请求时使用订阅登录的官方 CLI。没有模型 API 或隐式重试。"""
import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from .protocol import SCHEMA, validate


def executable():
    path = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if path:
        return path
    if os.name == "nt":
        # npm 在 Windows 提供 .cmd。直接找包内的原生程序，避免经 shell 执行。
        wrapper = shutil.which("codex.cmd")
        if wrapper:
            pkg = Path(wrapper).parent / "node_modules" / "@openai" / "codex"
            for pattern in ("node_modules/@openai/codex-win32-*/vendor/*/bin/codex.exe",
                            "node_modules/@openai/codex-win32-*/vendor/*/codex/codex.exe",
                            "vendor/*/bin/codex.exe"):
                for binary in pkg.glob(pattern):
                    if binary.is_file():
                        return str(binary)
    raise FileNotFoundError("未找到 Codex 原生程序")


def child_env(env):
    allow = {"PATH", "PATHEXT", "APPDATA", "LOCALAPPDATA", "SYSTEMROOT", "WINDIR", "COMSPEC", "TEMP", "TMP",
             "TMPDIR", "HOME", "USERPROFILE", "USERNAME", "USER", "LANG", "LC_ALL", "CODEX_HOME",
             "HOMEDRIVE", "HOMEPATH", "PROGRAMFILES", "PROGRAMDATA", "SYSTEMDRIVE"}
    return {k: env[k] for k in allow if k in env}


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("回执字段重复")
    return result


def parse(log, code):
    if code != 0:
        raise ValueError("执行进程未正常退出")
    done = False
    last = None
    for raw in log.split("\n"):
        if not raw.strip():
            continue
        ev = json.loads(raw, object_pairs_hook=_unique)
        if not isinstance(ev, dict) or not isinstance(ev.get("type"), str):
            raise ValueError("事件不是对象")
        kind = ev["type"]
        if kind in ("turn.failed", "error") or done:
            raise ValueError("执行失败或结束事件顺序异常")
        if kind == "item.completed":
            item = ev.get("item")
            if not isinstance(item, dict):
                raise ValueError("无效输出")
            if item.get("type") == "agent_message":
                last = item.get("text")
        if kind == "turn.completed":
            done = True
    if not done or not isinstance(last, str):
        raise ValueError("缺少完整回执")
    return validate(json.loads(last, object_pairs_hook=_unique))


def subscription(binary, env):
    status = subprocess.run([binary, "login", "status"], env=env, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, stdin=subprocess.DEVNULL, encoding="utf-8",
                            errors="replace", timeout=15, creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    # 只看 CLI 提供的登录方式，不访问凭证文件，也不保留命令输出。
    return status.returncode == 0 and any(
        re.fullmatch(r"Logged in using ChatGPT(?:\s+\(.*\))?", line.strip(), re.I)
        for line in (status.stdout + "\n" + status.stderr).splitlines())


def invoke(project, prompt):
    binary = executable()
    env = child_env(os.environ)
    if not subscription(binary, env):
        raise PermissionError("当前无法确认 ChatGPT 订阅登录")
    with tempfile.TemporaryDirectory(prefix="johnny-schema-") as tmp:
        schema = Path(tmp) / "reply.json"
        schema.write_text(json.dumps(SCHEMA), encoding="utf-8")
        argv = [binary, "exec", "--ignore-user-config", "--ephemeral", "--json", "--sandbox", "read-only",
                "--skip-git-repo-check", "--output-schema", str(schema), "-"]
        run = subprocess.run(argv, input=prompt, cwd=project, env=env, timeout=600,
                             encoding="utf-8", stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return parse(run.stdout, run.returncode)


def context(w, task, *, local):
    job = w.get(task)
    plan = w.catalog.plan(w.project, job["goal"])
    plan["skills"] = job["skills"]
    history = []
    for event in job["events"]:
        if event["kind"] in {"reply", "waiting", "done"}:
            msg = event["text"]
            if len(msg) > 4000:
                msg = msg[:2200] + "\n…历史节选…\n" + msg[-1500:]
            entry = {"kind": event["kind"], "text": msg}
            if local and event.get("evidence"):
                entry["evidence"] = [v[:500] + ("…" if len(v) > 500 else "") for v in event["evidence"][:3]]
            history.append(entry)
    if local:
        query = next((item["text"] for item in reversed(history) if item["kind"] == "reply"), job["goal"])
        plan["facts"] = w.memory.projection(query)
    return w.catalog.compose(
        plan, notes=w.notes(job["skills"]) if local else [], history=history[-8:], local=local
    )


def cockpit(w, task):
    """导出单个只读 Markdown，绝不自动投递到会消费任务的目录。"""
    prompt = context(w, task, local=False)
    return f"---\ntitle: Johnny {task}\nrunner: codex\npermission: readonly\n---\n\n{prompt}\n"


def execute(w, task, call=invoke, *, lease=None):
    lease = lease or w.start(task)
    try:
        prompt = context(w, task, local=True)
        report = call(w.project, prompt)
        return w.finish(task, lease, report)
    except FileNotFoundError:
        reason = "缺少 Codex 或技能文件，请在本机检查安装。"
    except PermissionError:
        reason = "请检查本机权限并确认 Codex 已使用 ChatGPT 订阅登录。"
    except subprocess.TimeoutExpired:
        reason = "等待 Codex 超时，未收到可信回执。请核实后手动恢复。"
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        reason = "Codex 启动或回执校验失败，请检查版本、订阅登录与可用额度。"
    return w.fail(task, lease, reason)
