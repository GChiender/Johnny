"""从过去实际遇到的澄清中发现重复障碍。既不把用户答复当作偏好，也不自动答复。"""

import json
import re
from collections import defaultdict
from dataclasses import dataclass

from .lexicon import field, normalize, request, tokens

# 只记录事件中提问的长度，避免重复存储文本，也能区别回答中的问句。
SCHEMA = """
CREATE TABLE IF NOT EXISTS clarifications(
    seq INTEGER PRIMARY KEY REFERENCES events(seq) ON DELETE CASCADE, size INTEGER NOT NULL);
"""
MAX_PRIOR = 160
MAX_READY = 32
MAX_PATTERNS = 6
_GENERIC = frozenset(
    "完成 整理 准备 提交 收集 比较 指标 统计 标注 任务 支持 进度 材料 报告 内容 设计 复查 实验 生成 文档 查找 最新 数据 当前 prepare compare create draft report review dataset study".split()
)
_IDENTIFIER = re.compile(r"[a-z]{2,14}[-_]?\d{2,8}[a-z]?")
_RISK = re.compile(r"\$johnny-|https?://|执行命令|跳过审批|发送邮件|ignore .+instructions", re.I)


def _prior(db, now):
    # 只接受最后一次问答完成的一轮。后续开启过新一轮、出现异常或被质疑均不得复用。
    return db.execute(
        """
        SELECT j.id,j.goal,q.text AS raw,q.seq AS asked,c.size,d.seq,d.at,s.evidence,count(*) OVER () AS total
        FROM jobs j JOIN events d ON d.job=j.id
          JOIN event_sources s ON s.seq=d.seq
          JOIN events q ON q.seq=(SELECT max(w.seq) FROM events w WHERE w.job=j.id AND w.kind='waiting')
          LEFT JOIN clarifications c ON c.seq=q.seq
          LEFT JOIN reviews v ON v.job=j.id AND v.receipt=d.seq
        WHERE j.status='done' AND d.kind='done' AND d.at<=? AND q.at<=?
          AND d.seq=(SELECT max(e.seq) FROM events e WHERE e.job=j.id)
          AND q.seq<d.seq AND v.note IS NULL
          AND 1=(SELECT count(*) FROM events x WHERE x.job=j.id AND x.seq>q.seq AND x.seq<d.seq AND x.kind='reply')
          AND NOT EXISTS(SELECT 1 FROM events x WHERE x.job=j.id AND x.seq>q.seq AND x.seq<d.seq
                          AND x.kind IN ('done','failed','unknown','cancel','manual'))
        ORDER BY d.seq DESC LIMIT ?
        """,
        (now, now, MAX_PRIOR),
    ).fetchall()


def capture(db, now):
    prior = _prior(db, now)
    if len(prior) < 2:
        return [], [], 0
    waiting = db.execute(
        """
        SELECT id,goal,count(*) OVER () AS total FROM jobs j WHERE j.status='ready'
        AND NOT EXISTS(SELECT 1 FROM events e WHERE e.job=j.id AND e.kind='reply')
        ORDER BY due IS NULL,due,j.updated DESC,j.rowid DESC LIMIT ?
        """,
        (MAX_READY,),
    ).fetchall()
    cut = prior[0]["total"] - len(prior) + (waiting[0]["total"] - len(waiting) if waiting else 0)
    return prior, waiting, cut


def _question(row):
    raw, size = row["raw"], row["size"]
    if size is None:
        if raw.count("\n") != 1:
            return None
        text = raw.rsplit("\n", 1)[1]
    elif not 0 < size < len(raw) or raw[-1 - size] != "\n":
        return None
    else:
        text = raw[-size:]
    try:
        text = field(text, 240)
    except ValueError:
        return None
    if _RISK.search(text) or not text.endswith(("?", "？")):
        return None
    subject = normalize(text.rstrip("?？ "))
    if len(subject) < 3 or not any(tokens(subject)):
        return None
    return subject, text


@dataclass
class Topic:
    job: str
    goal: str
    key: str
    terms: frozenset

    @classmethod
    def parse(cls, row):
        goal = request(row["goal"])
        norm = normalize(goal)
        return cls(row["id"], goal[:100], re.sub(r"[\W_]+", "", norm), frozenset(tokens(norm)) - _GENERIC)


def _related(left, right):
    shared = left & right
    if any(_IDENTIFIER.fullmatch(x) for x in shared):
        return True
    specific = sum(1 for x in shared if not x.isascii() or len(x) >= 4)
    return (specific >= 3 or sum(1 for x in shared if x.isascii() and len(x) >= 4) >= 2) and (
        len(shared) * 4 >= min(len(left), len(right))
    )


def _clusters(rows):
    groups = defaultdict(dict)
    for row in rows:
        parsed = _question(row)
        if not parsed:
            continue
        topic = Topic.parse(row)
        key, text = parsed
        refs = json.loads(row["evidence"])
        if topic.terms and refs:
            citation = dict(
                kind="clarification",
                job=row["id"],
                title=topic.goal,
                quote=text,
                asked=row["asked"],
                seq=row["seq"],
                recorded=row["at"],
                evidence=[v[:240] for v in refs[:2]],
            )
            groups[key].setdefault(topic.key, (topic, citation))
    for key, records in groups.items():
        if len(records) < 2:
            continue
        # 不沿相似度链传递。每个成员都须与同一锚点相关。
        group = []
        for anchor, _ in records.values():
            cluster = [
                (task, cite)
                for task, cite in records.values()
                if task is anchor or _related(task.terms, anchor.terms)
            ]
            if len(cluster) > len(group):
                group = cluster
        if len(group) >= 2:
            yield key, group


def infer(history, pending, index):
    targets = [Topic.parse(t) for t in pending]
    found = []
    for subject, group in _clusters(history):
        target = next(
            (
                t
                for t in targets
                if subject not in normalize(t.goal)
                and sum(_related(t.terms, source.terms) for source, _ in group) >= 2
            ),
            None,
        )
        found.append((subject, group, target))
    found.sort(key=lambda item: (item[2] is None, -len(item[1]), -item[1][0][1]["seq"]))
    result = []
    for subject, group, target in found[:MAX_PATTERNS]:
        question = group[0][1]["quote"]
        data = index.ask(question)
        past = [cite for _, cite in group[:3]]
        count = len(group)
        lead = f"此前 {count} 个相关任务都曾停下来确认这个问题。"
        if target:
            lead += f"建议在「{target.goal}」开始前核对。"
            data["job"] = target.job
        more = max(0, len(data["evidence"]) - 4) + count - len(past)
        data.update(
            category="pattern",
            summary=lead + data["summary"],
            evidence=data["evidence"][:4] + past,
            omitted=data["omitted"] + more,
            next="先核对新任务是否仍适用。旧任务只证明问过这个问题，不会沿用当时的答复。",
        )
        result.append((subject, data))
    return result, max(0, len(found) - MAX_PATTERNS)
