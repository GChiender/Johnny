"""按任务汇总可撤回的人工反馈和固定自评。只有固定检查项能进入下次任务。"""

from . import history
from .protocol import CHECKS

VALUES = ("helpful", *CHECKS, "clear")
SCHEMA = """
CREATE TABLE IF NOT EXISTS reviews(
    job TEXT PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
    receipt INTEGER NOT NULL REFERENCES events(seq) ON DELETE CASCADE,
    note TEXT REFERENCES notes(id) ON DELETE CASCADE,
    revision TEXT NOT NULL, updated REAL NOT NULL);
CREATE INDEX IF NOT EXISTS reviews_note ON reviews(note);
CREATE VIEW IF NOT EXISTS effective_samples AS
    SELECT s.note,s.job,'model' AS origin FROM samples s
    WHERE NOT EXISTS (SELECT 1 FROM reviews r WHERE r.job=s.job)
    UNION ALL
    SELECT note,job,'user' AS origin FROM reviews WHERE note IS NOT NULL;
"""


def feedback(db, task):
    row = db.execute(
        "SELECT r.receipt,r.revision,r.updated,coalesce(n.topic,'helpful') AS value "
        "FROM reviews r LEFT JOIN notes n ON r.note=n.id WHERE r.job=?",
        (task,),
    ).fetchone()
    return dict(row) if row else None


def record(w, task, value, receipt, previous, revision):
    if (
        not isinstance(task, str)
        or not isinstance(value, str)
        or value not in VALUES
        or type(receipt) is not int
        or not 0 < receipt < 2**63
        or (previous is not None and not isinstance(previous, str))
    ):
        raise ValueError("反馈需要有效的任务、答复版本和固定类别")
    with w.conn(True) as db:
        w._row(db, task)
        old = feedback(db, task)
        if previous != (old["revision"] if old else None):
            raise ValueError("反馈已更新，请重新打开并核对")
        if value == "clear":
            if not old or old["receipt"] != receipt:
                raise ValueError("没有这条答复的反馈可撤回")
            db.execute("DELETE FROM reviews WHERE job=?", (task,))
        else:
            event = db.execute(
                "SELECT seq,kind FROM events WHERE job=? ORDER BY seq DESC LIMIT 1", (task,)
            ).fetchone()
            if not event or event["kind"] != "done" or receipt != event["seq"]:
                raise ValueError("只能评价当前已完成的最新答复，请刷新后重试")
            if old and old["receipt"] == receipt and old["value"] == value:
                return old
            note = None if value == "helpful" else w._note(db, "check", value, CHECKS[value])
            db.execute(
                "INSERT INTO reviews(job,receipt,note,revision,updated) VALUES(?,?,?,?,?) "
                "ON CONFLICT(job) DO UPDATE SET receipt=excluded.receipt,note=excluded.note,"
                "revision=excluded.revision,updated=excluded.updated",
                (task, receipt, note, revision, w.clock()),
            )
        # 清理失去所有来源的分类，保留被人工评价暂时盖住的自评以便撤回。
        if old and old["value"] in CHECKS:
            db.execute(
                "DELETE FROM notes WHERE kind='check' AND topic=? "
                "AND NOT EXISTS (SELECT 1 FROM samples WHERE note=notes.id) "
                "AND NOT EXISTS (SELECT 1 FROM reviews WHERE note=notes.id)",
                (old["value"],),
            )
        return feedback(db, task)


def signals(w, entry, offset=0):
    if not isinstance(entry, str) or type(offset) is not int or not 0 <= offset < 2**63:
        raise ValueError("请输入有效的检查项和分页位置")
    with w.conn() as db:
        if not db.execute("SELECT 1 FROM notes WHERE id=? AND kind='check'", (entry,)).fetchone():
            raise KeyError("当前项目没有此检查项")
        total = db.execute("SELECT count(*) FROM effective_samples WHERE note=?", (entry,)).fetchone()[0]
        rows = db.execute(
            "SELECT j.id,j.status,j.due,j.updated,j.goal,j.skills,j.question,s.origin "
            "FROM effective_samples s JOIN jobs j ON j.id=s.job WHERE s.note=? "
            "ORDER BY j.updated DESC,j.rowid DESC LIMIT 20 OFFSET ?",
            (entry, offset),
        )
        items = [dict(id=r["id"], headline=history.card(r)["headline"], origin=r["origin"]) for r in rows]
    return dict(total=total, offset=offset, items=items)
