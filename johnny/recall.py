"""项目事实保留修订和出处。任务经历只读时间线，禁止把它偷偷并入另一个任务。"""

import heapq
import json
import re
import uuid

from .catalog import clean
from .lexicon import field, match, normalize, rank, request, snippet, tokens

SCHEMA = """
CREATE TABLE IF NOT EXISTS facts(
    seq INTEGER PRIMARY KEY AUTOINCREMENT, version TEXT UNIQUE NOT NULL, name TEXT NOT NULL,
    title TEXT NOT NULL, text TEXT NOT NULL, source TEXT NOT NULL, aliases TEXT NOT NULL,
    recorded REAL NOT NULL, expires REAL, share INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS facts_latest ON facts(name,seq DESC);
CREATE INDEX IF NOT EXISTS receipts_time ON events(kind,at);
"""
VISIBLE = ("version", "title", "text", "source", "recorded", "expires")


def token(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{32}", value):
        raise ValueError("版本编号无效")
    return value


def page(offset):
    if type(offset) is not int or not 0 <= offset <= 2**31 - 1:
        raise ValueError("起始位置必须为非负整数")
    return offset


def expand(r, at):
    return dict(
        {k: r[k] for k in VISIBLE},
        aliases=json.loads(r["aliases"]),
        share=bool(r["share"]),
        expired=r["expires"] is not None and r["expires"] <= at,
    )


def latest(db, at, *, shared=False):
    # 先确定该时刻最新版本，之后才判断是否已过期或允许分享。
    query = (
        "SELECT * FROM facts WHERE seq IN (SELECT max(seq) FROM facts WHERE recorded<=? GROUP BY name) "
        "AND (expires IS NULL OR expires>?) "
    )
    if shared:
        query += "AND share=1 "
    return db.execute(query + "ORDER BY seq DESC", (at, at))


def head(db, version):
    row = db.execute(
        "SELECT * FROM facts WHERE name=(SELECT name FROM facts WHERE version=?) ORDER BY seq DESC LIMIT 1",
        (token(version),),
    ).fetchone()
    if row is None:
        raise KeyError("本项目没有这条记录")
    if row["version"] != version:
        raise ValueError("记录已更新，请重新核对")
    return row


def candidates(db, at, query, *, shared=False):
    needle = normalize(query)
    keys = frozenset(tokens(needle))
    for r in latest(db, at, shared=shared):
        item = expand(r, at)
        score, reason = rank(item, needle, keys)
        if score:
            yield score, r["seq"], dict(item, reason=reason)


def _receipts(db, at):
    """每项任务只取当时最后一个事件。没有独立出处的回执不能作证据。"""
    return db.execute(
        "SELECT e.seq,e.job,e.at,e.text,j.goal,s.evidence FROM events e "
        "JOIN jobs j ON j.id=e.job JOIN event_sources s ON s.seq=e.seq "
        "LEFT JOIN reviews r ON r.job=e.job AND r.receipt=e.seq AND r.updated<=? "
        "WHERE e.kind='done' AND e.at<=? AND r.note IS NULL "
        "AND e.seq=(SELECT max(o.seq) FROM events o WHERE o.job=e.job AND o.at<=?)",
        (at, at, at),
    )


def _item(row, refs, needle, common):
    return dict(
        seq=row["seq"],
        job=row["job"],
        title=request(row["goal"])[:100],
        recorded=row["at"],
        excerpt=snippet(row["text"], needle, common),
        evidence=refs[:3],
        reason="历史答复，需回原始依据复核",
    )


def episodes(db, at, query, exclude=None):
    needle = normalize(query)
    keys = frozenset(tokens(needle))
    for row in _receipts(db, at):
        if row["job"] == exclude:
            continue
        refs = json.loads(row["evidence"])
        if not refs:
            continue
        answer = row["text"]
        score, common = match(normalize(answer), needle, keys)
        if not score:
            continue
        yield score, row["seq"], _item(row, refs, needle, common)


def batch(db, at, questions):
    """一次快照的查证共用词项，只保留每个问题的前两项。无跨轮正文缓存。"""
    if not questions:
        return {}
    interests = {}
    for query, exclude in questions:
        needle = normalize(query)
        interests[query, exclude] = (needle, frozenset(tokens(needle)), [])
    sought = frozenset().union(*(keys for _, keys, _ in interests.values()))
    for row in _receipts(db, at):
        refs = json.loads(row["evidence"])
        if not refs:
            continue
        body = normalize(row["text"])
        known = sought.intersection(tokens(body))
        for (_, exclude), (needle, keys, selected) in interests.items():
            if row["job"] == exclude:
                continue
            score, common = match(body, needle, keys, known=known)
            key = (score, row["seq"])
            if score and (len(selected) < 2 or key > selected[0][:2]):
                entry = (*key, _item(row, refs, needle, common))
                if len(selected) == 2:
                    heapq.heapreplace(selected, entry)
                else:
                    heapq.heappush(selected, entry)
    return {key: top(selected, 2) for key, (_, _, selected) in interests.items()}


def top(rows, limit):
    return [r[2] for r in heapq.nlargest(limit, rows, key=lambda r: (r[0], r[1]))]


class Memory:
    def __init__(self, workspace):
        self.w = workspace

    def put(self, title, text, source, *, aliases=None, share=False, expires=None, previous=None):
        from .workspace import due_epoch

        title, text, source = field(title, 80), field(text, 600), field(source, 160)
        aliases = [] if aliases is None else aliases
        if type(share) is not bool or not isinstance(aliases, list) or len(aliases) > 6:
            raise ValueError("请确认分享选项，别名最多六个")
        if previous is not None:
            token(previous)
        name = normalize(title)
        names = {name: title}
        for alias in aliases:
            alias = field(alias, 40)
            names.setdefault(normalize(alias), alias)
        alt = list(names.values())[1:]
        expiry = due_epoch(expires)
        payload = dict(title=title, text=text, source=source, aliases=alt, share=share, expires=expiry)
        with self.w.conn(True) as db:
            now = self.w.clock()
            if expiry is not None and expiry <= now:
                raise ValueError("有效期必须晚于现在")
            row = db.execute("SELECT * FROM facts WHERE name=? ORDER BY seq DESC LIMIT 1", (name,)).fetchone()
            if row:
                if now < row["recorded"] or (previous and previous != row["version"]):
                    raise ValueError("记录已更新或时钟回退，请重新核对")
                prior = expand(row, now)
                if all(prior[k] == value for k, value in payload.items()):
                    return prior
                if not previous:
                    raise ValueError("已有同名事实，请打开当前版本核对后修正")
            elif previous:
                raise ValueError("原始主题不存在或已改变")
            version = uuid.uuid4().hex
            db.execute(
                "INSERT INTO facts(version,name,title,text,source,aliases,recorded,expires,share) "
                "VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    version,
                    name,
                    title,
                    text,
                    source,
                    json.dumps(alt, ensure_ascii=False),
                    now,
                    expiry,
                    int(share),
                ),
            )
            return dict(payload, version=version, recorded=now, expired=False)

    def registry(self, offset=0):
        with self.w.conn() as db:
            now = self.w.clock()
            total = db.execute("SELECT count(DISTINCT name) FROM facts").fetchone()[0]
            rows = db.execute(
                "SELECT * FROM facts WHERE seq IN (SELECT max(seq) FROM facts GROUP BY name) "
                "ORDER BY seq DESC LIMIT 20 OFFSET ?",
                (page(offset),),
            )
            return dict(total=total, items=[expand(r, now) for r in rows])

    def history(self, version):
        with self.w.conn() as db:
            current = head(db, version)
            now = self.w.clock()
            rows = db.execute("SELECT * FROM facts WHERE name=? ORDER BY seq DESC", (current["name"],))
            return [expand(r, now) for r in rows]

    def erase(self, version):
        with self.w.conn(True) as db:
            current = head(db, version)
            count = db.execute("DELETE FROM facts WHERE name=?", (current["name"],)).rowcount
            return {"removed": count}

    def search(self, query, *, at=None, limit=6, exclude=None):
        from .adapt import retrieve
        from .workspace import due_epoch

        text = request(clean(query))
        if type(limit) is not int or not 1 <= limit <= 12:
            raise ValueError("每类结果须为 1 到 12 条")
        with self.w.conn() as db:
            now = self.w.clock()
            when = now if at is None else due_epoch(at)
            if when > now:
                raise ValueError("不能查询未来的记忆")
            return dict(
                at=when,
                historical=at is not None,
                facts=top(candidates(db, when, text), limit) if at else retrieve(db, when, text, limit),
                episodes=top(episodes(db, when, text, exclude), limit),
            )

    def projection(self, query):
        with self.w.conn() as db:
            rows = top(candidates(db, self.w.clock(), request(query), shared=True), 3)
            return [{key: item[key] for key in VISIBLE} for item in rows]
