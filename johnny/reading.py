"""离线抽取原文并定位。仅使用本次请求的数据，不持久化全文或调用模型。"""

import hashlib
import heapq
import html
import json
import re
import unicodedata

from .catalog import SOURCE_DELIMITER, clean

MAX_CHARS = 600_000
MAX_PAGES = 240
MAX_MATCHES = 6
MODES = {
    "read": ("", "先说明作者主张和原文依据，再列出需要回到全文核实的条件。"),
    "compare": (
        "$johnny-literature-map",
        "逐项比较任务、数据划分、指标和分母。先判断是否可比，再讨论差异。",
    ),
    "reproduce": ("$johnny-reproduce", "列出复现需要的版本、样本、种子和判据，设计一个最小证伪实验。"),
    "robot": ("$johnny-robot-agent", "仅离线分析。区分仿真、回放和实测，检查时钟、坐标系和异常证据。"),
}

# 同组中英术语用于扩展检索。没有证据时不生成推测性答案。
CONCEPTS = (
    ("成功率", "success rate", "success rates", "task success", "success ratio", "% success"),
    ("基线", "baseline", "baselines", "对照组"),
    ("消融", "ablation", "ablations"),
    ("精度", "准确率", "accuracy", "precision"),
    ("样本量", "试次数", "trials", "episodes", "sample size", "rollouts"),
    ("随机种子", "种子", "seed", "seeds"),
    ("数据集", "训练集", "dataset", "datasets", "training set"),
    ("划分", "测试集", "split", "held-out", "test set", "test split"),
    ("评估指标", "评价指标", "指标", "metric", "metrics", "evaluation criteria"),
    ("限制", "局限", "局限性", "limitations", "limitation", "failure", "failures", "fails", "失败"),
    ("泛化", "generalization", "generalize", "unseen", "out-of-distribution"),
    ("方法", "模型架构", "method", "methods", "methodology", "architecture", "approach"),
    ("损失函数", "loss function", "objective function", "training objective"),
    ("训练时长", "训练时间", "training time", "training hours"),
    ("检查点", "checkpoint", "checkpoints"),
    ("推理", "inference"),
    ("轨迹", "trajectory", "trajectories"),
    ("延迟", "时延", "latency", "delay"),
    ("时钟", "clock", "timestamp", "timestamps"),
    ("坐标系", "reference frame", "coordinate frame", "tf2"),
    ("相机", "摄像头", "camera", "cameras"),
    ("遮挡", "occlusion", "occluded", "occlusions"),
    ("抓取", "grasp", "grasping", "pick and place"),
    ("仿真", "simulation", "simulated", "simulator"),
    ("实机", "实测", "真实环境", "real-world", "real world", "realworld", "physical robot", "hardware"),
    ("扩散策略", "diffusion policy"),
    ("动作序列", "action sequence", "action chunk"),
    ("复现", "reproducibility", "reproduce", "replication"),
    ("智能体", "agent", "agents"),
    ("机器人", "robot", "robots", "robotics", "robotic"),
    ("工具调用", "tool use", "tool calling", "function calling"),
    ("违规", "violation", "violations"),
    ("可靠性", "reliability"),
)
KINDS = {
    "局限": r"局限|失败|不足|不适用|退化|limitations?|fail(?:s|ures?|ed)?\b|degrad(?:e|ation)",
    "结果": r"成功率|准确率|提升|降低|结果|实验|性能|试次|评估|results?|experiments?|evaluation|accuracy|baseline|success|trials|\d\s*%",
    "方法": r"模型|方法|架构|训练|样本|算法|策略|我们提出|methods?|approach|training|policy|architecture|framework|we propose",
}
KIND_PATTERNS = {k: re.compile(v, re.I) for k, v in KINDS.items()}
GAP_PATTERNS = {
    "方法": r"方法|模型|算法|架构|策略|\b(methods?|approach|architecture|policy|model)\b",
    "样本与划分": r"样本|数据集|划分|测试集|试验|dataset|split|held.out|episodes?|trials?",
    "指标与分母": r"指标|准确率|成功率|覆盖率|metric|accuracy|success rate|coverage|denominator",
    "局限与失败": KINDS["局限"],
    "种子与重复": r"随机种子|重复试验|重复实验|seeds?|repeat(?:ed|s)?|replicat",
    "版本与检查点": r"版本|检查点|权重|checkpoint|version|commit",
    "实测与仿真条件": r"实机|实测|仿真|real[ -]?world|hardware|simulation|simulated",
    "时序与延迟": r"延迟|时延|时间戳|频率|latency|timestamp|delay|\bhz\b",
    "坐标与单位": r"坐标系|单位|reference frame|coordinate frame|units?\b|tf2",
}
COMMON = ("方法", "样本与划分", "指标与分母", "局限与失败")
STOP_WORDS = set(
    "a an the or and of to for in did how when where which what are does is was do on about this that paper".split()
)
REFERENCES = re.compile(r"^(?:references|bibliography|参考文献|参考资料)\s*[:.：]?$", re.I)
HEADER = re.compile(
    r"^(?:abstract|introduction|background|related work|methods?|methodology|approach|model|"
    r"experiments?(?:al (?:setup|results))?|evaluation|results?(?: and discussion)?|"
    r"discussion|limitations?|conclusions?|appendix|摘要|引言|背景|相关工作|方法|实验(?:结果|设置)?|"
    r"结论|局限性?|讨论|附录)$",
    re.I,
)
NUMBER = re.compile(
    r"^(?:[0-9]{1,2}(?:\.[0-9]{1,2})*\.?|[A-Z](?:\.\d{1,2})+|[IVX]+\.|[一二三四五六七八九十]+、)\s+"
)
APPENDIX = re.compile(r"^(?:appendix(?:\s+[A-Z])?(?:$|\s+[^.]+$)|附录|[A-Z]\.\d+(?:\.\d+)*\s+)", re.I)
APPENDIX_PROSE = re.compile(r"^[A-Z]\.\d+(?:\.\d+)*\s+[A-Z]")
BODY = re.compile(
    r"\d+\s+(?:trials?|episodes?|rollouts?|samples?|demonstrations?|ms)\b|"
    r"\bwe\s+(?:used|trained|evaluated|measured|ran)\b|\d\s*%",
    re.I,
)
CJK = re.compile(r"[\u3400-\u9fff]+")
TOKEN = re.compile(r"[a-z0-9]+(?:[_.-][a-z0-9]+)*")


def normalize(text):
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def searchable(text):
    # 仅在检索副本中修复英文换行。保留名称中的连字符，如 Stack-\nBox。
    if "-\n" in text:
        text = re.sub(r"(?<=[a-z])-\n[ \t]*(?=[a-z])", "", text)
        text = re.sub(r"-\n[ \t]*(?=[A-Z0-9])", "-", text)
    return normalize(text)


def heading_text(label):
    # 某些双栏论文的首字母与后续小型大写字母分开。
    return re.sub(r"\b([A-Z]) (?=[A-Z]{3,}\b)", r"\1", NUMBER.sub("", label))


def contains(text, term):
    if not term.isascii():
        return term in text
    if term == "% success":
        return re.search(r"%\s*success(?:ful)?\b", text) is not None
    # ASCII 术语可以紧接中文，但不能截断另一个英文单词。
    return re.search(r"(?<![a-z0-9_])" + re.escape(term) + r"(?![a-z0-9_])", text) is not None


def terms(question):
    query = normalize(question)
    groups = []
    for group in CONCEPTS:
        if any(contains(query, x) for x in group):
            groups.append(group)
    # 一个短语已经作为同义组加入时，不把它拆开的泛词重复计分。
    tokens = query
    for group in groups:
        for word in sorted(group, key=len, reverse=True):
            if " " in word and contains(tokens, word):
                tokens = tokens.replace(word, " ")
    extras = dict.fromkeys(x for x in TOKEN.findall(tokens) if x not in STOP_WORDS)
    for word in CJK.findall(query):
        for term in re.split(
            r"为什么|什么|如何|哪些|多少|有没有|怎样|是否|这个|那[个些]|怎么|实现|用了|采用|针对|谁|的|了|与|和|及|在|中|是|对|比",
            word,
        ):
            if len(term) >= 2 and not any(x in term for group in groups for x in group):
                extras[term] = None
    groups.extend((x,) for x in extras if not any(x in g for g in groups))
    if query and not groups:
        groups.append((query,))
    return groups[:18]


def heading(line):
    value = line.strip()
    marked = re.match(r"^#{1,6}\s+", value)
    label = value.strip("#").strip() if marked else value
    raw = NUMBER.sub("", label)
    if not raw or len(label) > 88:
        return None, False
    if REFERENCES.fullmatch(heading_text(label)):
        return None, True
    if marked:
        # 表格的 “# encoder layers 5” 与 Markdown 的一级标题外形相似。
        if re.match(
            r"^#\s+(?:(?:encoder|decoder)\s+)?(?:layers?|heads?|steps?|trials?)\s+\d+$", value, re.I
        ):
            return None, False
        return label, False
    if (
        value.startswith("#")
        or BODY.search(raw)
        or re.search(
            r"\b(?:university|institute|department|lab)\b.*\s\d|"
            r"^\d+\s+(?:RGB|Hz|ms|hours?|trials?|samples?|frames?)\b",
            value,
            re.I,
        )
    ):
        return None, False
    numbered = (
        label != raw
        and re.match(r"[A-Z\u3400-\u9fff]", raw)
        and not re.search(r"[。,，!%％;]|\d+\.\d+\s|[.]\s+\w", raw)
    )
    is_heading = HEADER.fullmatch(raw) or APPENDIX.match(label) or numbered
    return (label if is_heading else None), False


def blocks(text):
    """在同一页保留连续原文。长行重叠切分以降低把术语拆开的概率。"""
    section = ""
    refs = False
    for page, raw in enumerate(text.split("\f"), 1):
        buf = ""
        first = 0
        for line_no, line in enumerate(raw.split("\n") + [""], 1):
            if not line.strip():
                line = ""
            label, stop = heading(line)
            if stop:
                refs = True
            if refs and APPENDIX_PROSE.match(line.strip()) and not label:
                section = line.strip().split()[0]
                refs = False
            elif refs and label and (APPENDIX.match(label) or APPENDIX.match(NUMBER.sub("", label))):
                refs = False
            if not line or label or stop or len(buf) + len(line) + 1 > 340:
                if buf:
                    yield page, first, section, buf.strip()
                    buf = ""
                if label:
                    section = label
                if not line or label or refs:
                    continue
            if refs:
                continue
            if len(line) > 340:
                # 在英文空格或中文标点处优先断开。
                pos = 0
                while pos < len(line):
                    end = min(len(line), pos + 340)
                    if end < len(line):
                        piece = line[pos:end]
                        cut = max(piece.rfind(x) for x in (" ", "。", "，", "！", "？"))
                        if cut > 215:
                            end = pos + cut + 1
                    part = line[pos:end].strip()
                    if part:
                        yield page, line_no, section, part
                    if end == len(line):
                        break
                    pos = end - 40
            else:
                if not buf:
                    first = line_no
                buf = buf + "\n" + line if buf else line


def _kind(body, section):
    section = heading_text(section)
    if KIND_PATTERNS["局限"].search(section):
        return "局限"
    if re.search(r"\d\s*%|成功率|success rate", body):
        return "结果"
    for text in (body, section):
        for name, pattern in KIND_PATTERNS.items():
            if pattern.search(text):
                return name
    return "背景"


def cues(text):
    """只标记原文明确出现的实验用语和带单位数字，供人工核对。"""
    text = searchable(text)
    found = []
    positive = re.sub(
        r"(?:\b(?:no|without|not in)\s+|没有|未在|不含|未做|尚无)"
        r"(?:real[ -]?world|physical robots?|simulation|实机|实体机器人|真实环境|仿真)",
        "",
        text,
    )
    if re.search(r"\bsimulat(?:ed|ions?|or)\b|仿真", positive):
        found.append("仿真")
    if re.search(r"\breal[- ]?world\b|physical robots?|实机|实体机器人|真实环境", positive):
        found.append("实机")
    pattern = (
        r"(?<![\d.,a-z_~\-–—])(\d{1,8}(?:\.\d{1,5})?)\s*"
        r"(%|ms\b|毫秒|(?:trials?|episodes?|rollouts?)\b|次(?:实机|仿真|抓取|独立)?(?:试验|实验|测试))"
    )
    for hit in re.finditer(pattern, text):
        value, unit = hit.groups()
        before = text[max(0, hit.start() - 20) : hit.start()]
        if re.search(r"\d\s*(?:-|–|—|~|至|到|to)\s*$", before):
            continue
        if unit == "%":
            if float(value) > 100:
                continue
            label = value + "%"
        elif unit in ("ms", "毫秒"):
            label = value + " ms"
        elif "." not in value and int(value) > 0:
            label = value + " 次"
        else:
            continue
        if label not in found:
            found.append(label)
        if len(found) >= 8:
            break
    return found


def cautions(docs, selected=None):
    """避免把同一篇论文内的多个指标错误当成跨文献差异。"""
    cues_by_tag = {}
    for doc in docs:
        terms_present = {
            v for m in doc["matches"] if selected is None or m["id"] in selected for v in m["cues"]
        }
        if terms_present:
            cues_by_tag[doc["tag"]] = terms_present
    env = {key: items & {"仿真", "实机"} for key, items in cues_by_tag.items()}
    runs = {key: {v for v in items if v.endswith(" 次")} for key, items in cues_by_tag.items()}
    checks = []
    if any(a != b and "仿真" in env[a] and "实机" in env[b] for a in env for b in env):
        checks.append("片段分别提到仿真与实机。请核对场景和成功判据，暂不直接相减。")
    counts = {key: next(iter(values)) for key, values in runs.items() if len(values) == 1}
    if len(set(counts.values())) > 1:
        summary = "、".join(k + " " + v for k, v in counts.items())
        checks.append(f"试次数线索不同（{summary}），先核对各项分母和独立性。")
    return checks


def compile_terms(groups):
    patterns = []
    for group in groups:
        choices = []
        for term in group:
            if term == "% success":
                choices.append(r"%\s*success(?:ful)?\b")
            elif term.isascii():
                choices.append(r"(?<![a-z0-9_])" + re.escape(term) + r"(?![a-z0-9_])")
            else:
                choices.append(re.escape(term))
        patterns.append(re.compile("|".join(choices)))
    return patterns


def _document(src, tag, groups, mode, fingerprint):
    pages = src["text"].count("\f") + 1
    samples, seen, signals, best = [], set(), set(), {}
    patterns = compile_terms(groups)
    last_section = None
    checks = {k: re.compile(GAP_PATTERNS[k], re.I) for k in COMMON}
    if mode == "reproduce":
        checks.update({k: re.compile(GAP_PATTERNS[k], re.I) for k in ("种子与重复", "版本与检查点")})
    if mode == "robot":
        checks.update(
            {k: re.compile(GAP_PATTERNS[k], re.I) for k in ("实测与仿真条件", "时序与延迟", "坐标与单位")}
        )
    for index, (page, line, section, snippet) in enumerate(blocks(src["text"])):
        norm = searchable(snippet)
        if not norm or norm in seen:
            continue
        seen.add(norm)
        if last_section != section:
            last_section = section
            chapter = normalize(heading_text(section))
            section_hits = sum(bool(rx.search(chapter)) for rx in patterns)
        if len(signals) < len(checks):
            items = norm + " " + chapter
            signals.update(k for k, rx in checks.items() if k not in signals and rx.search(items))
        hits = sum(bool(rx.search(norm)) for rx in patterns)
        if groups and not hits and not section_hits:
            continue
        kind = _kind(norm, section)
        quantitative = bool(
            re.search(r"\d\s*(?:%|ms\b|毫秒|(?:trials?|episodes?|rollouts?)\b|次(?:试验|实验))", norm)
        )
        section_bonus = 10 if len(groups) == 1 and groups[0][0] in ("限制", "方法") else 0
        priority = (
            8 * hits
            + (2 + section_bonus) * section_hits
            + (kind != "背景")
            + bool(re.search(r"\d", norm))
            + 2 * quantitative
            + int(mode == "reproduce" and bool(re.search(r"seed|checkpoint|split|种子|版本|试次", norm)))
            + int(mode == "robot" and bool(re.search(r"latency|simulation|timestamp|延迟|仿真|实机", norm)))
        )
        # 只保留前六条及每类最佳段落。相同质量按原始页序和块顺序稳定排列。
        keep_category = not groups and (kind not in best or priority > best[kind][0])
        if not keep_category and len(samples) >= MAX_MATCHES and priority <= samples[0][0]:
            continue
        key = hashlib.sha256(f"{fingerprint}/{tag}/{page}/{line}/{snippet}".encode()).hexdigest()[:20]
        match = dict(id=key, page=page, line=line, section=section, quote=snippet, kind=kind)
        if keep_category:
            best[kind] = (priority, match)
        heapq.heappush(samples, (priority, -index, match))
        if len(samples) > MAX_MATCHES:
            heapq.heappop(samples)
    ordered = []
    if not groups:
        # 概览先覆盖不同证据类型，保留原始页码用于回查。
        for kind in ("方法", "结果", "局限", "背景"):
            if kind in best:
                ordered.append(best[kind][1])
    for _, _, row in sorted(samples, reverse=True):
        if len(ordered) == MAX_MATCHES:
            break
        if row not in ordered:
            ordered.append(row)
    gaps = [k for k in checks if k not in signals]
    if not ordered:
        gaps.insert(0, "没有匹配的正文，请换关键词或补充原文" if groups else "没有可提取的正文")
    for row in ordered:
        row["cues"] = cues(row["quote"])
        text = searchable(row["quote"])
        row["missing_terms"] = [
            group[0] for group, rx in zip(groups, patterns, strict=True) if not rx.search(text)
        ]
    return dict(
        tag=tag,
        title=src["title"],
        pages=pages,
        matches=ordered,
        gaps=gaps,
        uncertain_pages=[i for i, p in enumerate(src["text"].split("\f"), 1) if "�" in p],
        blank_pages=[i for i, p in enumerate(src["text"].split("\f"), 1) if not p.strip()],
    )


def validate_sources(sources):
    if not isinstance(sources, list) or not 1 <= len(sources) <= 3:
        raise ValueError("一次需要 1 到 3 份论文")
    prepared = []
    total = 0
    seen = set()
    for src in sources:
        if not isinstance(src, dict) or set(src) != {"title", "text"}:
            raise ValueError("每份材料只接受标题和文本")
        title = clean(src["title"], 120, line=True)
        raw = src["text"]
        if not isinstance(raw, str) or raw.count("\f") >= MAX_PAGES:
            raise ValueError(f"需要文字，每份最多 {MAX_PAGES} 页")
        total += len(raw)
        if total > MAX_CHARS:
            raise ValueError("本次文本合计超过 60 万字符，请按章节缩短")
        raw = raw.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        if re.search(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", raw):
            raise ValueError("正文中包含无法显示的控制字符")
        clean(raw.replace("\f", "\n"), MAX_CHARS)
        norm = normalize(raw)
        if norm in seen:
            raise ValueError("检测到重复文稿，请检查论文版本")
        seen.add(norm)
        prepared.append({"title": title, "text": raw})
    return prepared


def study(sources, question="", mode="read"):
    sources = validate_sources(sources)
    if not isinstance(mode, str) or mode not in MODES:
        raise ValueError("选择研读、比较、复现或机器人分析")
    if mode == "compare" and len(sources) < 2:
        raise ValueError("对比需要至少两份不同的文稿")
    if not isinstance(question, str):
        raise ValueError("问题必须是文本")
    question = clean(question, 240, line=True) if question.strip() else ""
    signature = json.dumps([mode, question, sources], ensure_ascii=False, sort_keys=True)
    fingerprint = hashlib.sha256(signature.encode()).hexdigest()
    groups = terms(question)
    docs = [_document(src, chr(65 + i), groups, mode, fingerprint) for i, src in enumerate(sources)]
    return dict(
        mode=mode, question=question, guidance=MODES[mode][1], documents=docs, cautions=cautions(docs)
    )


def _safe(text):
    return re.sub(r"([\\`*_\[\]()#|])", r"\\\1", html.escape(text, quote=False)).replace("://", "&#58;//")


def render(report, selected=None):
    """Markdown 本地笔记。明确标注抽取范围，保留需回查的原文。"""
    question = report["question"] or "方法、结果和局限分别有哪些依据？"
    lines = [
        "# 研读笔记",
        "",
        _safe(question),
        "",
        report["guidance"],
        "",
        "以下为离线检索片段。请回原文核对图表、公式、分母与适用范围。",
        "",
    ]
    for warning in cautions(report["documents"], selected):
        lines.extend([warning, ""])
    for doc in report["documents"]:
        rows = [m for m in doc["matches"] if selected is None or m["id"] in selected]
        if not rows and selected is not None:
            continue
        lines.extend([f"## {doc['tag']} · {_safe(doc['title'])}", ""])
        if any("�" in row["quote"] for row in rows):
            lines.extend(["部分文字存在失真标记（�），请回到原文确认。", ""])
        if doc["gaps"]:
            lines.extend(["未定位到的线索或待核项包括" + "、".join(doc["gaps"]) + "。", ""])
        for row in rows:
            if row["missing_terms"]:
                lines.extend(
                    ["片段未直接提及的检索词包括" + _safe("、".join(row["missing_terms"])) + "。", ""]
                )
            section = " · " + _safe(row["section"]) if row["section"] else ""
            lines.extend(
                [
                    f"**{row['kind']}** · 第 {row['page']} 页，第 {row['line']} 行{section}",
                    "",
                    "> " + _safe(row["quote"]).replace("\n", "\n> "),
                    "",
                ]
            )
    lines.extend(["## 我的判断", "", "- 可复核的主张", "", "- 替代解释", "", "- 下一次验证", ""])
    return "\n".join(lines)


def draft(sources, question, mode, selected):
    if (
        not isinstance(selected, list)
        or not 1 <= len(selected) <= 6
        or not all(isinstance(item, str) for item in selected)
        or len(set(selected)) != len(selected)
    ):
        raise ValueError("选取 1 至 6 条不同的证据")
    report = study(sources, question, mode)
    mode_skill, instruction = MODES[mode]
    tags = " ".join(x for x in ("$johnny-paper-reader", mode_skill) if x)
    lines, used = [], 0
    for doc in report["documents"]:
        rows = [r for r in doc["matches"] if r["id"] in selected]
        if rows:
            lines.append(doc["tag"] + " · " + doc["title"])
            used += 1
            for row in rows:
                lines.append(f"第 {row['page']} 页，第 {row['line']} 行 · {row['kind']}\n{row['quote']}")
    if sum(m["id"] in selected for d in report["documents"] for m in d["matches"]) != len(selected):
        raise ValueError("原文、问题或选项已变化，请重新选择证据")
    if mode == "compare" and used < 2:
        raise ValueError("比较时至少各选两篇论文中的一条证据")
    task = f"{tags} {instruction}\n" + (report["question"] or "哪些结论最值得核实？")
    for warning in cautions(report["documents"], selected):
        task += "\n" + warning
    if any("�" in line for line in lines):
        task += "\n选中的文字含失真标记（�），请标注待复核位置，勿推断缺失数字或符号。"
    task += "\n仅以所选片段为依据，注明出处。证据不足时指出缺口。"
    goal = clean(task + SOURCE_DELIMITER + "\n\n".join(lines))
    return {"goal": goal, "markdown": render(report, selected)}
