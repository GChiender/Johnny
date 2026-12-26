"""项目内时间线、只读检索和用户可下载的记录。"""

import json
import re
import unicodedata
from datetime import datetime, timezone

from .catalog import SOURCE_DELIMITER, clean, split_evidence
from .reading import _safe

TITLES = {
    "created": "已创建",
    "started": "开始执行",
    "done": "收到答复",
    "waiting": "等待补充",
    "reply": "用户补充",
    "failed": "执行失败",
    "unknown": "待核实",
    "manual": "手动标记完成",
    "pause": "暂停",
    "resume": "恢复",
    "cancel": "取消",
    "schedule": "调整截止时间",
}
CLOSED = {"cancelled", "done"}
SCOPES = ("all", "open", "attention", "closed")


def events(db, row):
    records = db.execute(
        "SELECT e.seq,e.at,e.kind,e.text,s.evidence FROM events e "
        "LEFT JOIN event_sources s ON s.seq=e.seq WHERE e.job=? ORDER BY e.seq",
        (row["id"],),
    )
    trail = [dict(event, evidence=json.loads(event["evidence"] or "[]")) for event in records]
    # 旧版本只保留一份当前回执。它最多能归属最近的一次答复。
    if row["evidence"] and row["evidence"] != "[]":
        last = next((e for e in reversed(trail) if e["kind"] in ("done", "waiting")), None)
        if last and not last["evidence"]:
            last["evidence"] = json.loads(row["evidence"])
    return trail


def preserve_latest(db, row):
    """在重开旧任务前补存最后一份仍然存在的回执依据。"""
    if row["evidence"] and row["evidence"] != "[]":
        db.execute(
            "INSERT OR IGNORE INTO event_sources(seq,evidence) "
            "SELECT seq, ? FROM events WHERE job=? AND kind IN ('done','waiting') "
            "ORDER BY seq DESC LIMIT 1",
            (row["evidence"], row["id"]),
        )


def card(row):
    request, marker, material = split_evidence(row["goal"])
    headline = request.split("\n", 1)[0]
    source = re.match(r"^[ABC] · ([^\n]{1,120})\n{1,2}第 \d+ 页，第 \d+ 行", material)
    if marker == SOURCE_DELIMITER and source:
        subject = source[1]
        section = (
            "文献对比"
            if "$johnny-literature-map" in request
            else "实验复现"
            if "$johnny-reproduce" in request
            else "机器人研读"
            if "$johnny-robot-agent" in request
            else "论文研读"
        )
        headline = section + " · " + subject
    result = {k: row[k] for k in ("id", "status", "due", "updated", "question")}
    if row["status"] in CLOSED:
        result["question"] = ""
    result.update(goal=request, headline=headline[:180], skills=json.loads(row["skills"]))
    return result


def included(row, scope, now):
    status = row["status"]
    if scope == "all":
        return True
    if scope == "closed":
        return status in CLOSED
    if scope == "open":
        return status not in CLOSED
    return status in ("failed", "unknown", "waiting") or (
        status == "ready" and row["due"] is not None and row["due"] <= now
    )


def fields(db, row, routes):
    yield "目标", row["goal"]
    for event in reversed(events(db, row)):
        if event["text"]:
            yield TITLES.get(event["kind"], "记录"), event["text"]
        for source in event["evidence"]:
            yield "依据", source
    for name in json.loads(row["skills"]):
        yield "技能", name + " " + routes.get(name, {}).get("title", "")


def snippet(value, hit):
    # 只回传命中附近的文字。保留原始大小写用于复核技术标识。
    flat = " ".join(value.split())
    pos = unicodedata.normalize("NFKC", flat).casefold().find(hit)
    start = max(0, pos - 40)
    end = start + 178
    return ("…" if start else "") + flat[start:end] + ("…" if end < len(flat) else "")


def match(db, row, keywords, routes):
    missing = set(keywords)
    reasons = []
    excerpt = ""
    for label, value in fields(db, row, routes):
        normalized = unicodedata.normalize("NFKC", value).casefold()
        hits = [k for k in keywords if k in missing and k in normalized]
        if hits:
            missing.difference_update(hits)
            if label not in reasons:
                reasons.append(label)
            excerpt = snippet(value, hits[0])
        if not missing:
            return {"reason": "、".join(reasons), "snippet": excerpt}
    return None


def search(w, query, scope="all", offset=0):
    if scope not in SCOPES or type(offset) is not int or offset < 0:
        raise ValueError("筛选范围或位置无效")
    raw = clean(query, 180, line=True)
    words = list(dict.fromkeys(unicodedata.normalize("NFKC", raw).casefold().split()))
    if not 1 <= len(words) <= 12:
        raise ValueError("请输入 1 至 12 个检索词")
    total, items, now = 0, [], w.clock()
    with w.conn() as db:
        rows = db.execute(
            "SELECT id,status,due,updated,question,goal,skills,evidence "
            "FROM jobs ORDER BY updated DESC,rowid DESC"
        )
        for row in rows:
            if not included(row, scope, now):
                continue
            result = match(db, row, words, w.catalog.routes)
            if result is not None:
                if offset <= total < offset + 20:
                    items.append({**card(row), **result})
                total += 1
    return {"total": total, "offset": offset, "items": items}


def utc(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def quote(text):
    return "> " + _safe(text).replace("\n", "\n> ")


def journal(job):
    lines = ["# Johnny 任务记录", "", "## 目标", "", quote(job["goal"]), ""]
    if job["due"] is not None:
        lines.extend(["当前截止时间为 " + utc(job["due"]) + "。", ""])
    lines.extend(["## 时间线", ""])
    for e in job["events"]:
        lines.extend(["### " + utc(e["at"]) + " · " + TITLES.get(e["kind"], "记录"), ""])
        if e["text"]:
            lines.extend([quote(e["text"]), ""])
        if e.get("evidence"):
            lines.extend(["本轮依据", ""])
            for item in e["evidence"]:
                lines.extend([quote(item), ""])
    return "\n".join(lines)
