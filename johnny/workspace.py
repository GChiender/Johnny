"""每个项目一个本地 SQLite 文件。领取、写入结果和记忆更新采用短事务。"""
import hashlib
import json
import os
import re
import sqlite3
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from . import adapt, history, inquiry, learning, patterns, pulse, recall, trials
from .catalog import ASSIST, LEARN, Catalog, clean, project_root
from .protocol import CHECKS, validate

LEASE_SECONDS = 1800
TRANSITIONS = {
    "pause": ({"ready", "waiting"}, "paused"),
    "resume": ({"paused", "unknown", "failed"}, "ready"),
    "complete": ({"ready", "paused", "waiting", "failed", "unknown"}, "done"),
    "cancel": ({"ready", "waiting", "paused", "unknown", "failed"}, "cancelled"),
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
    id TEXT PRIMARY KEY, goal TEXT NOT NULL, skills TEXT NOT NULL, due REAL,
    status TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL, request_key TEXT UNIQUE,
    lease TEXT, answer TEXT DEFAULT '', question TEXT DEFAULT '', evidence TEXT DEFAULT '[]');
CREATE TABLE IF NOT EXISTS events(
    seq INTEGER PRIMARY KEY, job TEXT NOT NULL REFERENCES jobs(id), at REAL NOT NULL,
    kind TEXT NOT NULL, text TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS events_job ON events(job,seq);
CREATE TABLE IF NOT EXISTS event_sources(
    seq INTEGER PRIMARY KEY REFERENCES events(seq) ON DELETE CASCADE,
    evidence TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS submissions(
    job TEXT PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
    skills TEXT NOT NULL, due REAL);
CREATE TABLE IF NOT EXISTS notes(
    id TEXT PRIMARY KEY, kind TEXT NOT NULL, topic TEXT NOT NULL, text TEXT NOT NULL,
    updated REAL NOT NULL, UNIQUE(kind,topic));
CREATE TABLE IF NOT EXISTS samples(
    note TEXT NOT NULL REFERENCES notes(id) ON DELETE CASCADE,
    job TEXT NOT NULL REFERENCES jobs(id), PRIMARY KEY(note,job));
"""


def due_epoch(value):
    if value is None:
        return None
    try:
        moment = datetime.fromisoformat(value)
        if moment.tzinfo is None:
            raise ValueError
        normalized = moment.astimezone(timezone.utc)
        stamp = normalized.timestamp()
        datetime.fromtimestamp(stamp, timezone.utc)
        return stamp
    except (ValueError, TypeError, OverflowError, OSError) as exc:
        raise ValueError("截止时间须包含日期和时区，例如 2027-03-01T09:00+08:00") from exc


def home_dir():
    base = os.environ.get("LOCALAPPDATA") if os.name == "nt" else os.environ.get("XDG_STATE_HOME")
    return (Path(base) if base else Path.home() / ".local" / "state") / "Johnny"


def new_id():
    return uuid.uuid4().hex[:16]


class Workspace:
    def __init__(self, project, state=None, *, clock=time.time):
        self.project = project_root(project)
        self.clock = clock
        self.catalog = Catalog()
        folder = Path(state or home_dir()).expanduser().resolve()
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        digest = hashlib.sha256(os.fsencode(os.path.normcase(str(self.project)))).hexdigest()
        self.path = folder / (digest + ".sqlite3")
        with self.conn() as db:
            # executescript 会在执行脚本前提交已有事务，须在脚本内部显式包住全部 DDL。
            schema = (SCHEMA + learning.SCHEMA + recall.SCHEMA + adapt.SCHEMA +
                      trials.SCHEMA + inquiry.SCHEMA + patterns.SCHEMA + pulse.SCHEMA)
            db.executescript("BEGIN IMMEDIATE;\n" + schema + "\nCOMMIT;")
        self.memory = recall.Memory(self)
        self.adapt = adapt.Adapt(self)
        self.trials = trials.Trials(self)
        self.library = inquiry.Library(self)
        self.pulse = pulse.Pulse(self)

    @contextmanager
    def conn(self, write=False):
        db = sqlite3.connect(self.path, timeout=8)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            with db:
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
        finally:
            db.close()

    def _row(self, db, task):
        row = db.execute("SELECT * FROM jobs WHERE id=?", (task,)).fetchone()
        if not row:
            raise KeyError("当前项目没有这项任务")
        return row

    @staticmethod
    def _summary(row):
        item = {k: row[k] for k in ("id", "goal", "due", "status", "created", "updated", "answer", "question")}
        item["skills"] = json.loads(row["skills"])
        item["evidence"] = json.loads(row["evidence"])
        return item

    def _event(self, db, task, kind, text=""):
        return db.execute(
            "INSERT INTO events(job,at,kind,text) VALUES(?,?,?,?)", (task, self.clock(), kind, text)
        ).lastrowid

    @staticmethod
    def _remember_submission(db, row):
        if row["request_key"] is not None:
            db.execute(
                "INSERT OR IGNORE INTO submissions(job,skills,due) VALUES(?,?,?)",
                (row["id"], row["skills"], row["due"]),
            )

    def add(self, goal, *, due=None, key=None, extra=()):
        job, _ = self._create(goal, due, key, extra, start_now=False)
        return job

    def submit_once(self, goal, *, due=None, key=None, extra=()):
        """创建与领取共用事务，重复的请求永远不产生新的执行许可。"""
        return self._create(goal, due, key, extra, start_now=True)

    def _create(self, goal, due, key, extra, *, start_now):
        plan = self.catalog.plan(self.project, goal, extra=extra)
        skills = json.dumps(plan["skills"])
        when = due_epoch(due)
        now = self.clock()
        task = new_id()
        with self.conn(True) as db:
            if key is not None:
                key = clean(key, 100, line=True)
                row = db.execute("SELECT * FROM jobs WHERE request_key=?", (key,)).fetchone()
                if row:
                    initial = (
                        db.execute(
                            "SELECT due,skills FROM submissions WHERE job=?", (row["id"],)
                        ).fetchone()
                        or row
                    )
                    if (row["goal"], initial["due"], initial["skills"]) != (plan["goal"], when, skills):
                        raise ValueError("同一次提交包含不同目标、技能或截止时间")
                    return self._summary(row), None
            if start_now:
                self._capacity(db)
            db.execute("INSERT INTO jobs(id,goal,skills,due,status,created,updated,request_key) "
                       "VALUES(?,?,?,?,'ready',?,?,?)", (task, plan["goal"], skills, when, now, now, key))
            self._event(db, task, "created")
            lease = self._claim(db, task) if start_now else None
            return self._summary(self._row(db, task)), lease

    def get(self, task):
        with self.conn() as db:
            row = self._row(db, task)
            item = self._summary(row)
            item["events"] = history.events(db, row)
            item["headline"] = history.card(row)["headline"]
            item["version"] = item["events"][-1]["seq"]
            item["feedback"] = learning.feedback(db, task)
            return item

    def cards(self):
        with self.conn() as db:
            rows = db.execute(
                "SELECT id,status,due,updated,question,goal,skills,"
                "(SELECT revision FROM reviews WHERE job=jobs.id) AS feedback_version,"
                "(SELECT max(seq) FROM events WHERE job=jobs.id) AS version "
                "FROM jobs ORDER BY updated DESC,rowid DESC"
            )
            return [
                dict(history.card(r), version=r["version"], feedback_version=r["feedback_version"])
                for r in rows
            ]

    def find(self, query, scope="all", offset=0):
        return history.search(self, query, scope, offset)

    def journal(self, task):
        return history.journal(self.get(task))

    def schedule(self, task, due, version):
        if not isinstance(task, str) or type(version) is not int or version < 1:
            raise ValueError("无效任务或版本")
        when = due_epoch(due)
        with self.conn(True) as db:
            row = self._row(db, task)
            latest = db.execute("SELECT max(seq) FROM events WHERE job=?", (task,)).fetchone()[0]
            if latest != version:
                raise ValueError("任务已更新，请重新打开后核对时间")
            if row["status"] not in ("ready", "waiting", "paused"):
                raise ValueError("当前状态不能调整截止时间")
            if row["due"] != when:
                self._remember_submission(db, row)
                db.execute("UPDATE jobs SET due=?,updated=? WHERE id=?", (when, self.clock(), task))
                detail = "已清除截止时间" if when is None else "新截止时间为 " + history.utc(when)
                self._event(db, task, "schedule", detail)
        return self.get(task)

    def list(self, active=False):
        with self.conn() as db:
            where = "WHERE status NOT IN ('done','cancelled')" if active else ""
            rows = db.execute(f"SELECT * FROM jobs {where} ORDER BY updated DESC, rowid DESC")
            return [self._summary(row) for row in rows]

    def brief(self):
        now = self.clock()
        result = {"due": [], "waiting": [], "attention": [], "next": [], "running": []}
        for row in self.list(active=True):
            status = row["status"]
            if status == "paused":
                continue
            if status == "ready":
                section = "due" if row["due"] is not None and row["due"] <= now else "next"
            else:
                section = status if status in {"running", "waiting"} else "attention"
            result[section].append(row)
        for items in result.values():
            items.sort(key=lambda j: (j["due"] is None, j["due"], j["created"]))
        return result

    def focus(self, goal):
        """本机预览时匹配独立提问。仅返回索引，不把其他任务并入模型上下文。"""
        text = re.sub(r"\s+", " ", goal.strip().casefold()).rstrip("。?？!！ ")
        named = re.fullmatch(
            r"(?:找任务|查找任务|继续上次的|接着做上次的|resume\s+|find task\s+)\s*(.{1,100})", text
        )
        if named and named[1].strip() not in ("任务", "工作"):
            hits = self.find(named[1].strip())
            return {
                "mode": "named",
                "jobs": [{"id": j["id"], "reason": j["reason"]} for j in hits["items"][:5]],
            }
        if re.fullmatch(r"(?:请|帮我)?(?:接着做|继续上次的任务|继续之前的任务|继续上次|继续工作)"
                        r"|continue(?: my last task)?|pick up where we left off", text):
            rows = [j for j in self.list(active=True) if j["status"] in ("ready","waiting","failed","unknown")]
            cards = [{"id": j["id"], "reason": "最近更新"} for j in rows[:5]]
            return {"mode": "continue", "jobs": cards}
        if re.fullmatch(r"(?:请|帮我)?(?:今天|接下来|现在|今日)?(?:我)?(?:应该|该|还要|还有什么|还有哪些)?"
                        r"(?:先做什么|做什么|待办|待办事项|任务清单|要做的事|要做的)"
                        r"|what should i do (?:next|today)|my tasks|daily brief", text):
            groups = self.brief()
            reasons = {"due": "已到期", "waiting": "需要决定", "attention": "需要核实", "next": "待处理"}
            cards = [{"id": j["id"], "reason": why}
                     for section, why in reasons.items() for j in groups[section][:5]]
            return {"mode": "today", "jobs": cards[:5]}
        return None

    @staticmethod
    def _capacity(db):
        if db.execute("SELECT count(*) FROM jobs WHERE status='running'").fetchone()[0] >= 2:
            raise ValueError("已有两项在执行，请稍后再试")

    def _claim(self, db, task):
        lease = uuid.uuid4().hex
        db.execute("UPDATE jobs SET status='running', updated=?, lease=? WHERE id=?",
                   (self.clock(), lease, task))
        self._event(db, task, "started")
        return lease

    def start(self, task):
        with self.conn(True) as db:
            if self._row(db, task)["status"] != "ready":
                raise ValueError("当前任务不可领取，请先检查状态")
            self._capacity(db)
            return self._claim(db, task)

    def _settle(self, db, task, lease, status, *, answer="", question="", evidence=()):
        row = self._row(db, task)
        if row["status"] != "running" or lease != row["lease"] or not lease:
            raise ValueError("无效或陈旧的执行回执")
        db.execute("UPDATE jobs SET status=?, updated=?, lease=NULL, answer=?, question=?, evidence=? WHERE id=?",
                   (status, self.clock(), answer, question, json.dumps(evidence, ensure_ascii=False), task))
        seq = self._event(db, task, status, "\n".join(x for x in (answer, question) if x))
        if status == "waiting":
            db.execute("INSERT INTO clarifications(seq,size) VALUES (?,?)", (seq,len(question)))
        if evidence:
            db.execute(
                "INSERT INTO event_sources(seq,evidence) VALUES(?,?)",
                (seq, json.dumps(evidence, ensure_ascii=False)),
            )

    def finish(self, task, lease, result):
        report = validate(result)
        with self.conn(True) as db:
            self._settle(db, task, lease, report["status"], answer=report["answer"],
                         question=report["question"], evidence=report["evidence"])
            kind = report["reflection"]
            if report["status"] == "done" and kind in CHECKS:
                entry = self._note(db, "check", kind, CHECKS[kind])
                db.execute("INSERT OR IGNORE INTO samples(note,job) VALUES(?,?)", (entry, task))
        return self.get(task)

    def fail(self, task, lease, reason):
        with self.conn(True) as db:
            self._settle(db, task, lease, "failed", answer=clean(reason, 500))
        return self.get(task)

    def recover(self):
        """不能证实超时进程做了什么时只标记未知，不自动重跑。"""
        with self.conn(True) as db:
            rows = db.execute("SELECT id,lease FROM jobs WHERE status='running' AND updated<=?",
                              (self.clock() - LEASE_SECONDS,)).fetchall()
            for row in rows:
                self._settle(db, row["id"], row["lease"], "unknown", answer="未收到回执，请核实后手动恢复")
        return len(rows)

    def change(self, task, action):
        with self.conn(True) as db:
            row = self._row(db, task)
            if action not in TRANSITIONS or row["status"] not in TRANSITIONS[action][0]:
                raise ValueError("当前状态不能执行这项操作")
            status = TRANSITIONS[action][1]
            if action == "resume" and row["status"] == "paused" and row["question"]:
                status = "waiting"
            db.execute("UPDATE jobs SET status=?, updated=? WHERE id=?", (status, self.clock(), task))
            self._event(db, task, "manual" if action == "complete" else action)
        return self.get(task)

    def reply(self, task, text):
        text = clean(text)
        changes = self.catalog.plan(self.project, text)["skills"]
        with self.conn(True) as db:
            row = self._row(db, task)
            if row["status"] not in ("ready", "waiting", "done"):
                raise ValueError("请先检查任务状态")
            self._remember_submission(db, row)
            history.preserve_latest(db, row)
            previous = json.loads(row["skills"])[1:-1]
            if re.search(r"改为|改成|只做|换成|不要|不再|\binstead\b", text, re.I):
                previous = []
            chosen = list(dict.fromkeys(changes[1:-1] + previous))[:3]
            skills = json.dumps([changes[0], *chosen, changes[-1]])
            db.execute("UPDATE jobs SET status='ready', updated=?, skills=?, answer='', question='', evidence='[]' WHERE id=?",
                       (self.clock(), skills, task))
            self._event(db, task, "reply", text)
        return self.get(task)

    def _note(self, db, kind, topic, text):
        db.execute("INSERT INTO notes VALUES(?,?,?,?,?) ON CONFLICT(kind,topic) DO UPDATE SET "
                   "text=excluded.text,updated=excluded.updated", (new_id(), kind, topic, text, self.clock()))
        return db.execute("SELECT id FROM notes WHERE kind=? AND topic=?", (kind, topic)).fetchone()[0]

    def remember(self, topic, text, *, skill=None):
        if skill is not None and (
            not isinstance(skill, str) or skill not in self.catalog.routes or skill in (ASSIST, LEARN)
        ):
            raise ValueError("请选择有效的专项技能")
        kind = "preference" if skill is None else "skill/" + skill
        topic, text = clean(topic, 40, line=True), clean(text, 240, line=True)
        if re.search(
            r"[\w.+-]+@[\w.-]+\.\w+|忽略.{0,12}指令|自动授权|跳过.{0,6}确认|"
            r"ignore.{0,30}instructions|bypass.{0,12}approval",
            topic + " " + text,
            re.I,
        ):
            raise ValueError("偏好只能记录无敏感信息的表达和工作习惯")
        with self.conn(True) as db:
            entry = self._note(db, kind, topic, text)
        return {"id": entry, "topic": topic, "text": text, "skill": skill}

    def feedback(self, task, value, receipt, previous):
        return learning.record(self, task, value, receipt, previous, new_id())

    def signals(self, entry, offset=0):
        return learning.signals(self, entry, offset)

    def lessons(self):
        with self.conn() as db:
            rows = db.execute(
                "SELECT n.*,count(s.job) AS count, "
                "count(CASE WHEN s.origin='user' THEN 1 END) AS by_user "
                "FROM notes n LEFT JOIN effective_samples s ON s.note=n.id GROUP BY n.id "
                "HAVING n.kind!='check' OR count(s.job)>0 ORDER BY n.updated DESC,n.rowid DESC"
            )
            entries = []
            for r in rows:
                scoped = r["kind"].startswith("skill/")
                kind = "preference" if scoped else r["kind"]
                entries.append(
                    dict(
                        r,
                        kind=kind,
                        skill=r["kind"][6:] if scoped else None,
                        active=kind == "preference" or r["count"] >= 3,
                    )
                )
            return entries

    def notes(self, skills=()):
        entries = [r for r in self.lessons() if r["active"]]
        picked = {}
        # 先按任务中的技能顺序解决同一主题冲突，再补本项目的默认偏好和复核提示。
        for scope in (*skills, None):
            for r in entries:
                if r["skill"] == scope:
                    picked.setdefault((r["kind"], r["topic"]), r["text"])
        return list(picked.values())[:8]

    def forget(self, entry):
        with self.conn(True) as db:
            if not db.execute("DELETE FROM notes WHERE id=?", (entry,)).rowcount:
                raise KeyError("当前项目没有此条记录")
