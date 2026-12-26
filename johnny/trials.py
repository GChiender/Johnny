"""本地观测与研究结果。选择在事务外运行，只有相同版本可以提交复核结论。"""

import json
import uuid

from . import discovery as method
from .lexicon import normalize
from .recall import page, token

SCHEMA = """
CREATE TABLE IF NOT EXISTS studies(
    id TEXT PRIMARY KEY, version TEXT UNIQUE NOT NULL, origin TEXT UNIQUE NOT NULL,
    training TEXT UNIQUE NOT NULL, title TEXT NOT NULL, status TEXT NOT NULL,
    updated REAL NOT NULL, dataset TEXT NOT NULL, report TEXT, batch TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS pending_studies ON studies(status, updated);
CREATE TABLE IF NOT EXISTS study_history(
    seq INTEGER PRIMARY KEY AUTOINCREMENT, study TEXT NOT NULL REFERENCES studies(id) ON DELETE CASCADE,
    at REAL NOT NULL, status TEXT NOT NULL, version TEXT NOT NULL, diagnostic TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS prior_studies ON study_history(study, seq);
"""


def _row(db, id, version=None):
    row = db.execute("SELECT * FROM studies WHERE id=?", (token(id),)).fetchone()
    if not row:
        raise KeyError("当前项目没有这组观测")
    if version is not None and row["version"] != token(version):
        raise ValueError("观测已更新，请核对当前版本")
    return row


def card(row):
    return {k: row[k] for k in ("id", "title", "version", "status", "updated")}


def detail(db, row):
    item = card(row)
    data = json.loads(row["dataset"])
    item["factors"] = {k: sorted({r["factors"][k] for r in data["rows"]}) for k in data["rows"][0]["factors"]}
    item["report"] = json.loads(row["report"]) if row["report"] and row["status"] != "pending" else None
    rows = db.execute("SELECT * FROM study_history WHERE study=? ORDER BY seq", (row["id"],))
    item["history"] = [
        dict(status=r["status"], at=r["at"], version=r["version"], **json.loads(r["diagnostic"]))
        for r in rows
    ]
    return item


def check_followup(data, report, groups, previous):
    # 复核时不让过去的大样本掩盖新批次失败。零散的新组累计到能单独检验为止。
    if not previous or previous["status"] != "supported":
        return []
    if previous["candidate"] != report["candidate"]:
        raise ValueError("冻结方案发生变化，需要人工核对")
    fresh = [row for row in data["rows"] if row["block"] in groups]
    state, check = method.evaluate(data, fresh, report["candidate"])
    report["batch"] = check
    if state in ("blocked", "refuted") or report["status"] != "supported":
        report.update(status="revoked", solution=None, next=method.advice("revoked", check))
    return sorted(groups) if state == "unconfirmed" else []


class Trials:
    def __init__(self, w):
        self.w = w

    def observe(self, dataset):
        data = method.normalize_data(dataset)
        original = method.digest(data)
        training = method.digest({**data, "rows": [r for r in data["rows"] if r["stage"] == "train"]})
        with self.w.conn(True) as db:
            known = db.execute("SELECT * FROM studies WHERE training=?", (training,)).fetchone()
            if known:
                if known["origin"] != original:
                    raise ValueError("已有相同探索数据，请追加新组，不得替换原留出观测")
                return detail(db, known)
            key = uuid.uuid4().hex
            db.execute(
                "INSERT INTO studies VALUES(?,?,?,?,?,'pending',?,?,NULL,'[]')",
                (
                    key,
                    uuid.uuid4().hex,
                    original,
                    training,
                    data["title"],
                    self.w.clock(),
                    method.canonical(data),
                ),
            )
            return detail(db, _row(db, key))

    def extend(self, id, version, rows):
        token(version)
        method.require(isinstance(rows, list) and 0 < len(rows) <= method.MAX_ROWS)
        with self.w.conn(True) as db:
            row = _row(db, id, version)
            if row["status"] not in ("unconfirmed", "supported"):
                raise ValueError("只有待复核或已获支持的方案可以追加留出组")
            data = json.loads(row["dataset"])
            incoming = method.normalize_data({**data, "rows": data["rows"] + rows})
            known = {normalize(r["block"]) for r in data["rows"]}
            groups = set(json.loads(row["batch"]))
            for r in rows:
                if r["stage"] != "test" or normalize(r["block"]) in known:
                    raise ValueError("只能追加从未使用过的新留出组")
                groups.add(r["block"])
            db.execute(
                "UPDATE studies SET version=?,updated=?,status='pending',dataset=?,batch=? WHERE id=?",
                (
                    uuid.uuid4().hex,
                    self.w.clock(),
                    method.canonical(incoming),
                    method.canonical(sorted(groups)),
                    id,
                ),
            )
            return detail(db, _row(db, id))

    def work(self, *, allowed=None):
        with self.w.conn() as db:
            if allowed and not allowed(db):
                return None
            row = db.execute(
                "SELECT * FROM studies WHERE status='pending' ORDER BY updated,rowid LIMIT 1"
            ).fetchone()
            if not row:
                return None
        data = json.loads(row["dataset"])
        report = method.analyze(data)
        if report["training_id"] != row["training"]:
            raise ValueError("原始探索组发生变化，请核对")
        previous = json.loads(row["report"]) if row["report"] else None
        pending = check_followup(data, report, set(json.loads(row["batch"])), previous)
        version, status = uuid.uuid4().hex, report["status"]
        check = report["validation"] or {}
        summary = dict(
            gain=check.get("gain"),
            affected=check.get("affected"),
            need=check.get("need"),
            rejected=len(check.get("loss_blocks", [])),
            blocked=len(check.get("blocked", [])),
        )
        with self.w.conn(True) as db:
            if allowed and not allowed(db):
                return None
            now = self.w.clock()
            written = db.execute(
                "UPDATE studies SET status=?,updated=?,version=?,report=?,batch=? "
                "WHERE id=? AND version=? AND status='pending'",
                (
                    status,
                    now,
                    version,
                    method.canonical(report),
                    method.canonical(pending),
                    row["id"],
                    row["version"],
                ),
            ).rowcount
            if not written:
                return None
            db.execute(
                "INSERT INTO study_history(study,at,status,version,diagnostic) VALUES(?,?,?,?,?)",
                (row["id"], now, status, version, method.canonical(summary)),
            )
            return detail(db, _row(db, row["id"]))

    def get(self, id):
        with self.w.conn() as db:
            return detail(db, _row(db, id))

    def studies(self, offset=0):
        with self.w.conn() as db:
            total = db.execute("SELECT count(*) FROM studies").fetchone()[0]
            rows = db.execute(
                "SELECT id,title,version,status,updated FROM studies ORDER BY updated DESC,rowid DESC LIMIT 20 OFFSET ?",
                (page(offset),),
            )
            return dict(items=[card(r) for r in rows], total=total)

    def remove(self, id, version):
        with self.w.conn(True) as db:
            _row(db, id, token(version))
            db.execute("DELETE FROM studies WHERE id=?", (id,))
            return {"removed": True}

    def replay(self, id, version, factors):
        with self.w.conn() as db:
            row = _row(db, id, token(version))
            if row["status"] != "supported":
                raise ValueError("只有当前仍获支持的方案可以离线复演")
            data = json.loads(row["dataset"])
            choices = method.columns(factors, 1, 5, method.label)
            method.require(choices.keys() == data["rows"][0]["factors"].keys(), "请提供原有的全部条件列")
            rule = json.loads(row["report"])["solution"]
            covered = {r["stage"] for r in data["rows"] if r["factors"] == choices} == {"train", "test"}
            use = covered and method.matches(rule, choices)
            return dict(
                offline=True,
                version=version,
                covered=covered,
                matched=use,
                option=rule["choose"] if use else rule["otherwise"],
            )
