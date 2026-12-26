"""把一份隔离的项目快照转成可核验的发现。这里不运行命令、不写任务。"""

import json
import re
from collections import defaultdict

from . import inquiry, patterns, recall
from .discovery import digest
from .lexicon import normalize, request

PRIORITY = {
    "revoked": 100,
    "blocked": 98,
    "conflict": 90,
    "breach": 88,
    "refuted": 86,
    "fact": 77,
    "expired": 75,
    "supported": 72,
    "leads": 60,
    "unconfirmed": 57,
    "expiring": 52,
    "inadequate": 49,
    "duplicate": 42,
    "open": 37,
    "met": 35,
    "equivalent": 30,
    "stable": 26,
}
WHY = {
    "metric": "发现同名指标的几条数值声明",
    "question": "在项目资料里读到一项待核实问题",
    "caveat": "同一份材料里既有量化结果，也写到了局限",
    "follow": "你关注的问题有新的核对结果",
    "expiry": "项目事实即将到期或需要重新确认",
    "study": "配对观测已完成一次独立检查",
    "duplicate": "多个未完成任务使用相同的目标",
    "repair": "你曾反馈缺少出处，现在有可核对的材料",
    "pattern": "不同目标的澄清记录包含相同问题，且都有带出处的后续答复",
    "answer": "已有资料与未解决的问题相关",
}
_RESULT = re.compile(r"\d+(?:\.\d+)?\s*(?:%|％|ms\b|毫秒)", re.I)
_EXPERIMENT = re.compile(r"experiments?|results?|key findings|evaluation|评估|实验|结果|实测")
_WEAK = re.compile(r"introduction|abstract|引言|摘要|概述")
_UNRELATED = re.compile(r"related work|literature review|相关工作|文献综述|背景介绍|acknowledg")
_LIMIT = re.compile(r"limitations?|failure modes?|局限|失败模式")
_MEASURE = re.compile(
    r"(?:success|accuracy|achiev|latency|outperform|improv|error|成功率|精度|耗时|延迟|准确率)"
)
_CAUTION = re.compile(
    r"局限|未覆盖|不适用|退化|失败|仅限|缺少|尚未验证|"
    r"\b(?:limitations?|fails?|failed|degrades?|failures?|limited to|unable to|cannot|struggles?|slower)\b",
    re.I,
)
_FALSE_ALARM = re.compile(
    r"\b(?:no|without|zero) (?:observed )?(?:limitations?|failures?)\b|没有失败|未观察到失败"
)


def _card(key, data, **fields):
    item = dict(data, **fields)
    group = item["category"]
    identity = digest([group, key])[:32]
    return dict(item, id=identity, version=digest([identity, item])[:32], reason=WHY[group])


def _caveats(index):
    articles = defaultdict(dict)
    for cite, text, header in index.passages:
        if _UNRELATED.search(header):
            continue
        pair = articles[cite["version"]]
        body = _FALSE_ALARM.sub("", text)
        # 普通转折不是局限，单独的试次数也不足以说明效果。优先找实验章节的直接表述。
        if _CAUTION.search(body) and not re.search(r"discussion (?:about|of) limitations", body):
            kind = "risk"
            score = 5 * bool(_LIMIT.search(header)) + 4 * bool(
                re.search(
                    r"failure modes?|our (?:method|policy|model)|we (?:observe|fail)|我们|本方法|未覆盖|仅限",
                    body,
                )
            )
        elif _RESULT.search(text) and not _LIMIT.search(header):
            kind = "result"
            score = 4 * bool(_EXPERIMENT.search(header)) + 3 * bool(_MEASURE.search(text))
            score += bool(re.search(r"\d+\s*(?:trials?|episodes?|次试验|次实验)", text))
        else:
            continue
        score -= 3 * bool(_WEAK.search(header))
        score -= 3 * bool(re.search(r"previous (?:method|work)|prior (?:work|methods?)|先前研究", text))
        if kind not in pair or score > pair[kind][0]:
            pair[kind] = (score, cite)
    for version, items in articles.items():
        if len(items) != 2:
            continue
        result, risk = items["result"][1], items["risk"][1]
        title = result["title"]
        yield _card(
            version,
            dict(
                category="caveat",
                status="leads",
                question=f"「{title}」的量化结果也覆盖文中提到的局限吗？",
                summary="数值和局限出现在不同段落。尚未证实两处描述的是同一实验。",
                evidence=[result, risk],
                next="先核对两段中的场景、分母和任务，再提出能区分两种解释的对照实验。",
            ),
        )


def _study(row):
    report = json.loads(row["report"])
    check, state, title = report["validation"], report["status"], report["title"]
    summary = {
        "unconfirmed": "有探索候选，留出组还不够。",
        "revoked": "后续观测触发了撤回，暂停使用原方案。",
        "supported": "冻结方案在这批留出观测上通过。",
        "blocked": "存在禁止项，停止建议。",
        "inadequate": "探索组不够，尚不能选出稳健方案。",
        "refuted": "留出组未通过，保留反例。",
        "stable": "没有找到符合门槛的替换方案。",
    }[state]
    stopped = report.get("batch") or check or {}
    if stopped.get("blocked"):
        summary += f"「{stopped['blocked'][0]}」组触发禁止项。"
    elif stopped.get("loss_blocks"):
        summary += (
            f"退化超限组包括「{stopped['loss_blocks'][0]}」。"
            f"最差条件退化 {-stopped['worst']:.6g}，上限为 {report['max_loss']:.6g}。"
        )
    if check and check["gain"] is not None:
        summary += f"组均改善 {check['gain']:.6g}，涉及 {check['affected']} 个留出组。"
    return _card(
        row["id"],
        dict(
            category="study",
            study=row["id"],
            study_version=row["version"],
            question=report["question"],
            status=state,
            summary=title + " · " + summary,
            next=report["next"],
            evidence=[
                dict(
                    kind="study",
                    title=title,
                    version=row["version"],
                    quote=f"探索比较 {report['search']['tested']} 个候选。仅用于离线验证。",
                )
            ],
        ),
    )


def _deadline(row, now):
    expired = row["expires"] <= now
    return _card(
        row["name"],
        dict(
            category="expiry",
            question=f"「{row['title']}」是否仍然适用？",
            status="expired" if expired else "expiring",
            summary="已经到期，停止使用。" if expired else "将在 24 小时内到期。",
            evidence=[
                dict(
                    kind="expiry",
                    title=row["title"],
                    version=row["version"],
                    expires=row["expires"],
                    quote="只核对有效期，不使用过期内容。",
                )
            ],
            next="如有更新，登记当前来源和有效期；不再需要时可删除整条事实。",
        ),
    )


def _questions(db):
    rows = db.execute(
        "SELECT j.id,j.goal,j.question,j.status,j.updated, "
        "(SELECT text FROM events WHERE job=j.id AND kind='reply' ORDER BY seq DESC LIMIT 1) AS reply "
        "FROM jobs j WHERE j.status IN ('ready','waiting') OR (j.status='done' AND "
        "EXISTS(SELECT 1 FROM reviews r JOIN notes n ON n.id=r.note WHERE r.job=j.id "
        "AND n.topic='missing-source' AND r.receipt=(SELECT max(seq) FROM events WHERE job=j.id))) "
        "ORDER BY j.status='waiting' DESC,j.due IS NULL,j.due,j.updated DESC,j.rowid DESC"
    )
    duplicates, wanted = defaultdict(list), []
    for r in rows:
        last = request(r["reply"] or r["goal"])
        if r["status"] == "ready":
            if not r["reply"]:
                duplicates[normalize(r["goal"])].append(
                    dict(kind="task", job=r["id"], title=last[:100], quote=last[:180])
                )
            if not last.endswith(("?", "？")):
                continue
        subject = r["question"] if r["status"] == "waiting" else last
        if not subject.strip():
            continue
        query = " ".join(subject.split())[:240]
        group = "repair" if r["status"] == "done" else "answer"
        wanted.append((r["id"], group, query))
    return wanted[:16], [group for group in duplicates.values() if len(group) > 1], max(0, len(wanted) - 16)


def capture(db, now):
    sources = inquiry.snapshot(db, now)
    prior, pending, omitted = patterns.capture(db, now)
    wanted, duplicates, deferred = _questions(db)
    topics = db.execute("SELECT id,query FROM interests ORDER BY rowid").fetchall()
    queries = [(query, job) for job, _, query in wanted] + [(query, None) for _, query in topics]
    matches = recall.batch(db, now, queries)
    jobs = [(job, category, query, matches[query, job]) for job, category, query in wanted]
    interests = [(key, query, matches[query, None]) for key, query in topics]
    studies = db.execute(
        "SELECT id,version,report FROM studies WHERE status!='pending' ORDER BY updated DESC,rowid DESC LIMIT 41"
    ).fetchall()
    facts = db.execute(
        "SELECT version,name,title,expires,recorded FROM facts "
        "WHERE seq IN (SELECT max(seq) FROM facts GROUP BY name) ORDER BY seq DESC"
    ).fetchall()
    alarms, deadlines = [], []
    for row in facts:
        if row["recorded"] > now:
            alarms.append(row["recorded"])
            continue
        expires = row["expires"]
        if expires is None:
            continue
        if expires - now <= 86400:
            deadlines.append(_deadline(row, now))
        alarms.extend(t for t in (expires - 86400, expires) if t > now)
    return dict(
        sources=sources,
        jobs=jobs,
        interests=interests,
        duplicates=duplicates,
        studies=studies[:40],
        deferred=deferred + omitted + max(0, len(studies) - 40),
        deadlines=deadlines,
        prior=prior,
        pending=pending,
        wake=min(alarms, default=None),
    )


def investigate(frame):
    index = inquiry.Index(*frame["sources"])
    discovered = index.discover()
    cards = []
    for item in discovered["items"]:
        key = item["question"]
        if item["category"] == "metric" and item.get("evidence"):
            key = item["question"].split("的记录能否")[0].split("是否符合记录")[0]
        cards.append(_card(key, item))
    cards.extend(_caveats(index))
    learned, skipped = patterns.infer(frame["prior"], frame["pending"], index)
    cards.extend(_card(subject, item) for subject, item in learned)
    for id, query, past in frame["interests"]:
        cards.append(_card(id, index.ask(query, past), category="follow", interest=id))
    for job, category, query, past in frame["jobs"]:
        target = index.ask(query, past)
        if target["status"] != "open":
            cards.append(_card(job, target, category=category, job=job))
    for group in frame["duplicates"]:
        cards.append(
            _card(
                [v["job"] for v in group],
                dict(
                    category="duplicate",
                    status="duplicate",
                    question="是否重复安排了同一目标？",
                    evidence=group[:6],
                    summary=f"「{group[0]['title']}」出现 {len(group)} 次。",
                    next="逐项核对版本和截止时间；没有自动合并、执行或取消任何任务。",
                ),
            )
        )
    cards.extend(frame["deadlines"])
    cards.extend(_study(row) for row in frame["studies"])
    unique = {item["id"]: item for item in cards}
    ordered = sorted(unique.values(), key=lambda r: -PRIORITY[r["status"]])
    return dict(
        items=ordered[:72],
        remaining=max(0, len(ordered) - 72) + skipped + frame["deferred"] + discovered["remaining"],
        truncated=discovered["truncated"],
    )
