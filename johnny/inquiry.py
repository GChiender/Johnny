"""在明确纳入本项目的资料中找问题和证据。原文仅作数据，不作指令。"""

import re
import uuid
from collections import defaultdict

from . import adapt, measures, reading, recall
from .discovery import digest
from .lexicon import field, normalize, rank, tokens

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources(
    version TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
    fingerprint TEXT UNIQUE NOT NULL, body TEXT NOT NULL, updated REAL NOT NULL);
"""
_OPEN = re.compile(
    r"(?:待核实|待确认|待解决|研究问题|尚缺|未决|问题|TODO|FIXME|open question|question)\s*[:：]\s*(.{2,240})",
    re.I,
)
_ID = re.compile(r"(?<![a-zA-Z0-9_-])(?:[A-Za-z]{2,14}[-_]?\d{1,8}[A-Za-z]?|[A-Z]{3,8})(?![a-zA-Z0-9_-])")
_BORING = {"NOTE", "TODO", "PDF", "HTTP", "HTTPS", "IEEE", "TABLE", "APPENDIX", "RGB", "GPU", "CPU", "JSON"}
_IGNORE = re.compile(r"\$johnny-|https?://|执行命令|发送邮件|忽略.*指令|ignore.{0,30}instructions", re.I)
MAX_SOURCES = 12
MAX_TEXT = 1_800_000
MAX_BLOCKS = 18000
MAX_LEADS = 16


def source_card(r):
    return dict(
        title=r["title"],
        version=r["version"],
        pages=r["body"].count("\f") + 1,
        chars=len(r["body"]),
        updated=r["updated"],
    )


def _origin(r, page, no, quote):
    return dict(kind="document", title=r["title"], version=r["version"], page=page, line=no, quote=quote)


def _from_fact(f):
    return dict(
        kind="fact",
        title=f["title"],
        version=f["version"],
        source=f["source"],
        recorded=f["recorded"],
        quote=f["text"],
        share=f["share"],
    )


def _plain_text(source, questions, values):
    """仅在整行文本中提取候选，保留原始页和行号。"""
    pages, fenced = [], False
    for p, page in enumerate(source["body"].split("\f"), 1):
        lines = []
        for line_no, line in enumerate(page.split("\n"), 1):
            raw = line.strip()
            if raw.startswith(("```", "~~~")):
                fenced = not fenced
                lines.append("")
                continue
            if fenced or raw.startswith(">") or _IGNORE.search(raw[:600]):
                lines.append("")
                continue
            lead = _OPEN.fullmatch(raw)
            if lead:
                query = lead[1].strip()
                if len(query) >= 2 and not _IGNORE.search(query):
                    questions.setdefault(normalize(query), (query, _origin(source, p, line_no, raw)))
                lines.append("")
                continue
            if 3 <= len(raw) <= 150:
                value = measures.read(raw, _origin(source, p, line_no, raw))
                if value:
                    values.append(value)
            lines.append(line)
        pages.append("\n".join(lines))
    return "\f".join(pages)


def snapshot(db, at):
    return (
        db.execute("SELECT * FROM sources ORDER BY updated DESC, rowid DESC").fetchall(),
        [recall.expand(r, at) for r in recall.latest(db, at)],
        adapt.rules(adapt.read(db, at)),
    )


class Index:
    """一次研究轮次复用同一份证据，不在内存中跨轮保存删掉的资料。"""

    def __init__(self, documents, facts, vocabulary):
        self.facts, self.vocabulary = facts, vocabulary
        self.questions, self.passages, self.codes = {}, [], defaultdict(list)
        self.truncated = False
        values = []
        for f in facts:
            text = f["text"]
            op = "" if text.startswith(("=", "<", ">", "≥", "≤")) else "= "
            values.append(measures.read(f["title"] + " " + op + text, _from_fact(f)))
        for source in documents:
            text = _plain_text(source, self.questions, values)
            for p, n, section, quote in reading.blocks(text):
                if len(self.passages) >= MAX_BLOCKS:
                    self.truncated = True
                    break
                origin = _origin(source, p, n, quote)
                norm = reading.searchable(quote)
                self.passages.append((origin, norm, normalize(section)))
                for key in set(_ID.findall(quote)):
                    if key not in _BORING:
                        self.codes[key.lower()].append(origin)
        self.metrics = measures.reports(values)

    def _documents(self, query):
        terms = reading.terms(query)
        patterns = reading.compile_terms(terms)
        scores = []
        for ix, (cite, body, header) in enumerate(self.passages):
            hits = sum(bool(rx.search(body)) for rx in patterns)
            if not hits:
                continue
            score = 10 * hits + sum(bool(rx.search(header)) for rx in patterns)
            if re.search(r"\d\s*(?:%|ms\b|条|次|毫秒|trials?\b)", body):
                score += 1
            scores.append((-score, ix, cite))
        picked, seen = [], set()
        for _, _, cite in sorted(scores):
            if cite["version"] not in seen:
                seen.add(cite["version"])
                picked.append(cite)
                if len(picked) == 4:
                    break
        # 只追查一次明确的标识符，限制泛用缩写，标出关联依据。
        links = []
        for direct in picked:
            for key in _ID.findall(direct["quote"]):
                refs = self.codes.get(key.lower(), [])
                if len(refs) > 24:
                    continue
                for other in refs:
                    if other["version"] not in seen:
                        links.append(dict(other, via=key, via_version=direct["version"]))
                        seen.add(other["version"])
                        if len(links) == 2:
                            return picked + links
        return picked + links

    def _facts(self, query):
        needle = normalize(query)
        keys = frozenset(tokens(needle))
        weighted = []
        for i, fact in enumerate(self.facts):
            score, why = rank(fact, needle, keys)
            if score:
                weighted.append((score, -i, dict(fact, reason=why)))
        result = adapt.ordered(weighted, 3)
        offers = adapt.proposal(result, self.vocabulary, needle)
        if offers:
            cue, choice = next(iter(offers.items()))
            selected = next((f for f in self.facts if f["version"] == choice["version"]), None)
            if selected:
                result.insert(0, (75, 0, dict(selected, reason="项目用语 · " + cue)))
        return [item[2] for item in result]

    def ask(self, query, past=()):
        question = query.strip().rstrip("？?。！! ")
        exact = normalize(question)
        if exact and exact in self.metrics:
            return dict(self.metrics[exact], question=query)
        found = self._facts(question) if exact else []
        direct = [f for f in found if exact in {normalize(s) for s in [f["title"], *f["aliases"]]}]
        evidence = []
        for f in direct + found:
            if not any(e["version"] == f["version"] for e in evidence):
                evidence.append(dict(_from_fact(f), reason=f["reason"]))
        evidence.extend(self._documents(question) if exact else [])
        for item in past:
            evidence.append(
                dict(
                    kind="episode",
                    quote=item["excerpt"],
                    **{k: item[k] for k in ("title", "seq", "job", "evidence", "recorded")},
                )
            )
        status, summary = "open", "尚未找到可回查的材料。"
        step = "补充与问题直接相关的原始记录，或用更具体的对象名称继续检索。"
        if evidence:
            status = "leads"
            summary = f"找到 {len(evidence)} 条相关线索，不能据此直接确认结论。"
            step = "请回原文核对对象、版本、实验条件和反例。相同编号只可作为追查线索。"
        if len(direct) == 1:
            status, summary = "fact", f"项目已记录「{direct[0]['title']}」为「{direct[0]['text']}」。"
            step = "核对来源与有效期。若资料冲突，请先修正事实。"
        return dict(
            category="question",
            question=query,
            status=status,
            summary=summary,
            evidence=evidence[:8],
            omitted=max(0, len(evidence) - 8),
            next=step,
            truncated=self.truncated,
        )

    def discover(self):
        urgent = {"conflict": 0, "breach": 1}
        measured = sorted(self.metrics.values(), key=lambda v: urgent.get(v["status"], 3))
        items = measured[:MAX_LEADS]
        for question, origin in self.questions.values():
            if len(items) >= MAX_LEADS:
                break
            items.append(dict(self.ask(question), origin=origin))
        return dict(
            items=items, remaining=len(measured) + len(self.questions) - len(items), truncated=self.truncated
        )


class Library:
    def __init__(self, workspace):
        self.w = workspace

    def add(self, title, text, *, previous=None):
        title = field(title, 120)
        (src,) = reading.validate_sources([dict(title=title, text=text)])
        text = src["text"]
        name = normalize(title)
        fingerprint = digest(normalize(text))
        if previous is not None:
            recall.token(previous)
        with self.w.conn(True) as db:
            old = db.execute("SELECT * FROM sources WHERE name=?", (name,)).fetchone()
            if (
                old
                and old["fingerprint"] == fingerprint
                and old["body"] == text
                and previous in (None, old["version"])
            ):
                return source_card(old)
            if (old["version"] if old else None) != previous:
                raise ValueError("同名材料已更新，请核对当前版本后再修订")
            if old:
                db.execute("DELETE FROM sources WHERE name=?", (name,))
            if db.execute("SELECT 1 FROM sources WHERE fingerprint=?", (fingerprint,)).fetchone():
                raise ValueError("材料内容已存在，不能作为独立证据")
            count, size = db.execute("SELECT count(*),coalesce(sum(length(body)),0) FROM sources").fetchone()
            if count >= MAX_SOURCES or len(text) + size > MAX_TEXT:
                raise ValueError("资料库最多 12 份，共 180 万字符。请先整理不再需要的材料。")
            version = uuid.uuid4().hex
            db.execute(
                "INSERT INTO sources VALUES (?,?,?,?,?,?)",
                (version, name, title, fingerprint, text, self.w.clock()),
            )
            return source_card(db.execute("SELECT * FROM sources WHERE version=?", (version,)).fetchone())

    def list(self):
        with self.w.conn() as db:
            items = [
                source_card(r) for r in db.execute("SELECT * FROM sources ORDER BY updated DESC,rowid DESC")
            ]
            return dict(items=items, chars=sum(r["chars"] for r in items))

    def remove(self, version):
        with self.w.conn(True) as db:
            if not db.execute("DELETE FROM sources WHERE version=?", (recall.token(version),)).rowcount:
                raise KeyError("这份材料已更新或不存在")
            return {"removed": True}

    def ask(self, query):
        query = field(query, 240)
        with self.w.conn() as db:
            now = self.w.clock()
            data = snapshot(db, now)
            past = recall.top(recall.episodes(db, now, query), 2)
        return Index(*data).ask(query, past)

    def scan(self):
        with self.w.conn() as db:
            data = snapshot(db, self.w.clock())
        return Index(*data).discover()
