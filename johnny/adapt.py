"""按时间顺序验证项目词汇。仅使用明确选择，不从浏览或模型生成内容学习。"""

import collections
import json
import re
import uuid

from .lexicon import field, normalize, useful
from .recall import candidates, expand, head, token

SCHEMA = """
CREATE TABLE IF NOT EXISTS choices(
    seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
    version TEXT NOT NULL REFERENCES facts(version) ON DELETE CASCADE,
    query TEXT NOT NULL, shape TEXT UNIQUE NOT NULL, learned TEXT NOT NULL,
    recorded REAL NOT NULL);
CREATE INDEX IF NOT EXISTS choice_target ON choices(version);
CREATE TRIGGER IF NOT EXISTS retire_choices AFTER INSERT ON facts BEGIN
    DELETE FROM choices WHERE version IN (
        SELECT version FROM facts WHERE name=new.name AND seq<new.seq
    );
END;
"""
_WORDS = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+)*|[\u3400-\u9fff]+")
_SPLIT = re.compile(r"的|是|怎么|如何|查询|看看|帮我|有没有|在哪|还有|有关|需要")
_SKIP = frozenset(
    "请问 查找 昨天 最近 明天 搜索 了解 最新 当前 提醒 进度 记录 文档 资料 计划 日志 检查 还有".split()
)
MAX_LABELS = 500


def features(query):
    labels = set()
    for raw in _WORDS.findall(normalize(query)):
        for word in _SPLIT.split(raw):
            if useful(word) and len(word) <= 32:
                labels.add(word)
    return sorted(labels)


def read(db, now):
    entries = db.execute(
        "SELECT c.*,f.title FROM choices c JOIN facts f ON f.version=c.version "
        "WHERE c.recorded<=? AND (f.expires IS NULL OR f.expires>?) ORDER BY c.seq",
        (now, now),
    )
    return [
        dict(
            id=r["id"],
            title=r["title"],
            query=r["query"],
            version=r["version"],
            recorded=r["recorded"],
            keys=json.loads(r["shape"]),
            learned=json.loads(r["learned"]),
        )
        for r in entries
    ]


def rules(rows):
    by_word = collections.defaultdict(list)
    for row in rows:
        for cue in row["keys"]:
            if cue not in _SKIP:
                by_word[cue].append(row)
    result = []
    for cue, votes in by_word.items():
        if len(votes) < 2:
            continue
        first = votes[0]
        train = [row["id"] for row in votes[:2]]
        # 只有当时确实试过、且当时的训练证据仍在的检验，才能用作证明。
        proof = next((r["id"] for r in votes[2:] if r["learned"].get(cue) == train), None)
        conflict = any(r["version"] != first["version"] for r in votes[1:])
        state = "conflict" if conflict else "active" if proof else "trial"
        result.append(
            dict(
                cue=cue,
                title=first["title"],
                version=first["version"],
                state=state,
                training=train,
                proof=proof if not conflict else None,
                votes=len(votes),
            )
        )
    return result


def summary(row):
    return {k: row[k] for k in ("id", "query", "title", "version", "recorded")} | {
        "improved": bool(row["learned"])
    }


def proposal(items, words, query, *, trial=False):
    # 明确的主题或别名始终优先。两个简称指向不同对象时保留原检索。
    if items and items[0][0] >= 120:
        return {}
    allowed = {"trial", "active"} if trial else {"active"}
    keys = set(features(query))
    matches = [r for r in words if r["state"] in allowed and r["cue"] in keys]
    if len({r["version"] for r in matches}) != 1:
        return {}
    if items and items[0][2]["version"] == matches[0]["version"]:
        return {}
    return {m["cue"]: m for m in matches}


def ordered(rows, limit):
    return sorted(rows, key=lambda v: (v[0], v[1]), reverse=True)[:limit]


def retrieve(db, now, query, limit):
    base = ordered(candidates(db, now, query), limit)
    offers = proposal(base, rules(read(db, now)), normalize(query))
    if offers:
        cue = max(offers, key=len)
        active = head(db, offers[cue]["version"])
        record = dict(expand(active, now), reason="项目用语 · " + cue)
        return ([record] + [r[2] for r in base if r[2]["version"] != record["version"]])[:limit]
    return [r[2] for r in base]


class Adapt:
    def __init__(self, workspace):
        self.w = workspace

    def teach(self, query, version):
        query = field(query, 120)
        keys = features(query)
        if len(keys) < 2 or "$" in normalize(query):
            raise ValueError("请填写含简称和具体语境的检索，例如“小鲸 轮速”，不含技能指令")
        shape = json.dumps(keys, ensure_ascii=False)
        with self.w.conn(True) as db:
            now = self.w.clock()
            fact = head(db, version)
            if fact["recorded"] > now or expand(fact, now)["expired"]:
                raise ValueError("仅能选择当前有效的记录")
            if db.execute("SELECT 1 FROM choices WHERE recorded>? LIMIT 1", (now,)).fetchone():
                raise ValueError("学习记录时间晚于现在，请先核对时钟")
            db.execute(
                "DELETE FROM choices WHERE version IN (SELECT version FROM facts WHERE expires<=?)", (now,)
            )
            prior = read(db, now)
            for row in prior:
                if row["keys"] == keys:
                    if row["version"] != version:
                        raise ValueError("该措辞已有不同选择，请撤回原样本后再试")
                    return summary(row)
            if db.execute("SELECT count(*) FROM choices").fetchone()[0] >= MAX_LABELS:
                raise ValueError("已达到本地学习样本上限，请先整理样本")
            base = ordered(candidates(db, now, query), 1)
            offers = proposal(base, rules(prior), normalize(query), trial=True)
            # 在加入这次选择前预测。只有原检索首条不正确的情况下才计一次改进。
            learned = {k: r["training"] for k, r in offers.items() if k in keys and r["version"] == version}
            entry = uuid.uuid4().hex
            db.execute(
                "INSERT INTO choices(id,version,query,shape,learned,recorded) VALUES(?,?,?,?,?,?)",
                (entry, version, query, shape, json.dumps(learned), now),
            )
            return dict(
                id=entry,
                query=query,
                title=fact["title"],
                recorded=now,
                version=version,
                improved=bool(learned),
            )

    def report(self):
        with self.w.conn() as db:
            entries = read(db, self.w.clock())
            return dict(samples=[summary(r) for r in reversed(entries)], rules=rules(entries))

    def undo(self, id):
        with self.w.conn(True) as db:
            if not db.execute("DELETE FROM choices WHERE id=?", (token(id),)).rowcount:
                raise KeyError("此样本不存在或已撤销")
            return {"removed": True}
