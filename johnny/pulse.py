"""本地服务中的主动检查。变化触发、单轮有界、版本化提交，暂停跨重启有效。"""

import json
import sqlite3
import threading
import uuid
from collections import Counter
from contextlib import contextmanager

from . import signals
from .catalog import PROJECT_DELIMITER, clean
from .discovery import canonical
from .lexicon import field, normalize
from .recall import token

SCHEMA = """
CREATE TABLE IF NOT EXISTS pulse_control(
    singleton INTEGER PRIMARY KEY CHECK(singleton=1), paused INTEGER NOT NULL, epoch TEXT NOT NULL,
    revision INTEGER NOT NULL, checked INTEGER NOT NULL, cycle INTEGER NOT NULL, scanned REAL, wake REAL,
    remaining INTEGER NOT NULL, truncated INTEGER NOT NULL, serial INTEGER NOT NULL);
INSERT OR IGNORE INTO pulse_control VALUES (1,0,lower(hex(randomblob(16))),0,-1,0,NULL,NULL,0,0,0);
CREATE TABLE IF NOT EXISTS interests(
    id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, query TEXT NOT NULL, at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS findings(
    id TEXT PRIMARY KEY, version TEXT UNIQUE NOT NULL, payload TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS milestones(
    id TEXT PRIMARY KEY, version TEXT NOT NULL, status TEXT NOT NULL, prior TEXT, changed REAL NOT NULL);
CREATE TABLE IF NOT EXISTS reactions(
    version TEXT PRIMARY KEY, action TEXT NOT NULL, category TEXT NOT NULL, at REAL NOT NULL);
"""
# 与源写入共用同一事务。内容缓存立即移除，去重记录只保留摘要标识和状态。
for _table in ("facts", "sources", "events", "reviews", "choices", "interests", "studies"):
    for _event in ("INSERT", "UPDATE", "DELETE"):
        SCHEMA += f"""
CREATE TRIGGER IF NOT EXISTS pulse_{_event}_{_table} AFTER {_event} ON {_table} BEGIN
    DELETE FROM findings;
    UPDATE pulse_control SET revision=revision+1,serial=serial+1;
END;
"""


def _state(db):
    return db.execute("SELECT * FROM pulse_control WHERE singleton=1").fetchone()


def _stale(meta, now):
    return (
        meta["revision"] != meta["checked"]
        or meta["scanned"] is None
        or now < meta["scanned"]
        or (meta["wake"] is not None and now >= meta["wake"])
    )


def _require(db, version, now):
    token(version)
    if _stale(_state(db), now):
        raise ValueError("资料或时间已变化，请重新核对")
    row = db.execute("SELECT payload FROM findings WHERE version=?", (version,)).fetchone()
    if not row:
        raise ValueError("这项发现已更新或撤回")
    return json.loads(row["payload"])


def _meta(db, now):
    state = _state(db)
    dirty = _stale(state, now)
    unread = (
        0
        if dirty
        else db.execute(
            "SELECT count(*) FROM findings f LEFT JOIN reactions r ON r.version=f.version WHERE r.version IS NULL"
        ).fetchone()[0]
    )
    return dict(
        paused=bool(state["paused"]),
        epoch=state["epoch"],
        cycle=state["cycle"],
        scanned=state["scanned"],
        revision=state["serial"],
        inputs=state["revision"],
        wake=state["wake"],
        dirty=dirty,
        unread=unread,
        remaining=state["remaining"],
        truncated=bool(state["truncated"]),
        pending=db.execute("SELECT count(*) FROM studies WHERE status='pending'").fetchone()[0],
    )


def _record(db, item, now):
    previous = db.execute("SELECT * FROM milestones WHERE id=?", (item["id"],)).fetchone()
    prior = None
    if previous:
        prior = previous["prior"] if previous["version"] == item["version"] else previous["status"]
    if not previous or previous["version"] != item["version"]:
        db.execute(
            "INSERT INTO milestones VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET "
            "version=excluded.version,status=excluded.status,prior=excluded.prior,changed=excluded.changed",
            (item["id"], item["version"], item["status"], prior, now),
        )
    db.execute("INSERT INTO findings VALUES(?,?,?)", (item["id"], item["version"], canonical(item)))


_OUTLINES = {
    "metric": "$johnny-experiment $johnny-research 核对量纲、门槛和工况，再判断是否真的超限。",
    "study": "$johnny-experiment 核对探索方案与留出组，检查分母、最差分组和停止条件。",
    "caveat": "$johnny-paper-reader $johnny-research 核对结果与局限能否对应到同一实验。",
    "follow": "$johnny-research 核对问题的新线索，说明哪些发现会改变原有判断。",
    "question": "$johnny-research 检查问题的已知条件与相反解释，用原始材料定位答案。",
}


def _transferable(data):
    if data["category"] not in _OUTLINES or data.get("omitted"):
        return False
    return all(
        e["kind"] in ("document", "study") or (e["kind"] == "fact" and e.get("share") is True)
        for e in data["evidence"]
    )


def _compose(data, *, transfer=False):
    title = data["question"]
    request = "请核对下面的本地发现。请区分已知条件、反例和仍需补充的最小验证。仅起草，不执行操作。"
    if transfer:
        if not _transferable(data):
            raise ValueError("此发现含本机专用或未完整展示的材料，仅可在本机查阅。")
        request = (
            _OUTLINES[data["category"]] + " 请列出反例、可以推翻判断的证据与最小复验。仅起草，不执行操作。"
        )
    parts = [title, data["summary"], data["next"]]
    for ev in ([data["origin"]] if data.get("origin") else []) + data["evidence"]:
        location = ev.get("source", "")
        if ev.get("page"):
            location = f"第 {ev['page']} 页，第 {ev['line']} 行"
        elif ev.get("job"):
            location = f"任务 {ev['job']}"
        parts.append(f"「{ev['title']}」 {location}\n{ev.get('quote', '')[:340]}")
    material = "\n\n".join(parts)
    if len(material) > 3700:
        material = material[:3660] + "\n（仅为节选，请回原始资料复核）"
    return {"goal": clean(request + PROJECT_DELIMITER + material)}


class Pulse:
    def __init__(self, workspace):
        self.w = workspace
        self.error = False

    def summary(self):
        with self.w.conn() as db:
            return dict(_meta(db, self.w.clock()), error=self.error)

    def feed(self, hidden=False):
        if type(hidden) is not bool:
            raise ValueError("显示选项须为布尔值")
        with self.w.conn() as db:
            meta = _meta(db, self.w.clock())
            interests = [dict(row) for row in db.execute("SELECT id,query,at FROM interests ORDER BY rowid")]
            scores = Counter()
            for r in db.execute("SELECT category,action FROM reactions ORDER BY rowid DESC LIMIT 100"):
                scores[r["category"]] += {"useful": 2, "mute": -1}.get(r["action"], 0)
            items = []
            if not meta["dirty"]:
                rows = db.execute(
                    "SELECT f.payload,r.action,m.prior,m.changed FROM findings f JOIN milestones m ON m.id=f.id "
                    "LEFT JOIN reactions r ON r.version=f.version ORDER BY f.rowid"
                )
                for row in rows:
                    if not hidden and row["action"] == "mute":
                        continue
                    card = json.loads(row["payload"])
                    offset = max(-8, min(8, scores[card["category"]]))
                    items.append(
                        dict(
                            card,
                            can_draft=_transferable(card),
                            priority=signals.PRIORITY[card["status"]] + offset,
                            adjustment=offset,
                            reaction=row["action"],
                            prior=row["prior"],
                            changed=row["changed"],
                        )
                    )
        items.sort(key=lambda item: (item["reaction"] is not None, -item["priority"], -item["changed"]))
        return dict(**meta, error=self.error, interests=interests, items=items)

    def digest(self):
        data = self.feed()
        brief = {
            k: data[k] for k in ("dirty", "paused", "scanned", "error", "unread", "remaining", "truncated")
        }
        visible = not any(data[k] for k in ("paused", "dirty", "error"))
        new = [row for row in data["items"] if not row["reaction"]] if visible else []
        fields = ("version", "question", "category", "status", "prior", "summary", "next", "can_draft")
        return dict(brief, items=[{k: row[k] for k in fields} for row in new[:3]])

    def react(self, version, action):
        if action not in ("read", "useful", "mute", "reset"):
            raise ValueError("请选择有效的反馈")
        with self.w.conn(True) as db:
            card = _require(db, version, self.w.clock())
            if action == "reset":
                db.execute("DELETE FROM reactions WHERE version=?", (version,))
            else:
                db.execute(
                    "INSERT INTO reactions VALUES(?,?,?,?) ON CONFLICT(version) DO UPDATE SET "
                    "action=excluded.action,at=excluded.at",
                    (version, action, card["category"], self.w.clock()),
                )
            db.execute("UPDATE pulse_control SET serial=serial+1")
            return dict(version=version, action=action)

    def draft(self, version):
        with self.w.conn() as db:
            return _compose(_require(db, version, self.w.clock()))

    def task(self, version):
        with self.w.conn() as db:
            return _compose(_require(db, version, self.w.clock()), transfer=True)

    def follow(self, query):
        query = field(query, 240)
        name = normalize(query)
        with self.w.conn(True) as db:
            row = db.execute("SELECT id,query,at FROM interests WHERE name=?", (name,)).fetchone()
            if row:
                return dict(row)
            if db.execute("SELECT count(*) FROM interests").fetchone()[0] >= 12:
                raise ValueError("每个项目可持续关注最多 12 个问题")
            key, now = uuid.uuid4().hex, self.w.clock()
            db.execute("INSERT INTO interests VALUES (?,?,?,?)", (key, name, query, now))
            return dict(id=key, query=query, at=now)

    def unfollow(self, id):
        with self.w.conn(True) as db:
            if not db.execute("DELETE FROM interests WHERE id=?", (token(id),)).rowcount:
                raise KeyError("未找到该关注项")
            return {"removed": True}

    def control(self, paused, epoch):
        if type(paused) is not bool:
            raise ValueError("暂停设置必须为布尔值")
        with self.w.conn(True) as db:
            if token(epoch) != _state(db)["epoch"]:
                raise ValueError("暂停状态已发生变化，请刷新")
            db.execute(
                "UPDATE pulse_control SET paused=?,epoch=?,serial=serial+1", (int(paused), uuid.uuid4().hex)
            )
            return _meta(db, self.w.clock())

    def tick(self, *, stop=None):
        result = dict(scanned=False, processed=0)
        with self.w.conn() as db:
            before = _state(db)
            pending = db.execute("SELECT 1 FROM studies WHERE status='pending' LIMIT 1").fetchone()
            if before["paused"] or (not pending and not _stale(before, self.w.clock())):
                return result

        def allowed(db):
            state = _state(db)
            return not state["paused"] and state["epoch"] == before["epoch"] and not (stop and stop.is_set())

        if pending:
            result["processed"] = int(self.w.trials.work(allowed=allowed) is not None)
        with self.w.conn() as db:
            stamp = _state(db)
            now = self.w.clock()
            if not allowed(db) or not _stale(stamp, now):
                return result
            frame = signals.capture(db, now)
        # 不在写锁下做解析和候选对比，允许用户同时暂停、修订或删除证据。
        findings = signals.investigate(frame)
        with self.w.conn(True) as db:
            after = _state(db)
            end = self.w.clock()
            if (
                not allowed(db)
                or after["revision"] != stamp["revision"]
                or after["cycle"] != stamp["cycle"]
                or end < now
                or (frame["wake"] is not None and end >= frame["wake"])
            ):
                return result
            db.execute("DELETE FROM findings")
            for item in findings["items"]:
                _record(db, item, end)
            db.execute(
                "UPDATE pulse_control SET checked=revision,cycle=cycle+1,scanned=?,wake=?,remaining=?,"
                "truncated=?,serial=serial+1",
                (end, frame["wake"], findings["remaining"], int(findings["truncated"])),
            )
        result["scanned"] = True
        return result

    @contextmanager
    def running(self, interval=3.0):
        """仅随本机服务存在。关闭服务即停止。"""
        stop = threading.Event()

        def loop():
            while not stop.is_set():
                try:
                    self.tick(stop=stop)
                    self.error = False
                except (sqlite3.Error, OSError, ValueError, KeyError, RuntimeError, ArithmeticError):
                    self.error = True
                stop.wait(interval if not self.error else min(60, interval * 4))

        worker = threading.Thread(target=loop, name="Johnny-Pulse", daemon=True)
        worker.start()
        try:
            yield
        finally:
            stop.set()
            worker.join(timeout=10)
