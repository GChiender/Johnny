"""小规模本地项目的中英混排检索。匹配特征可回指原文，不把相似度解释为真值。"""

import re
import unicodedata

from .catalog import clean, split_evidence

_PARTS = re.compile(r"[a-z0-9]+(?:[-_./+][a-z0-9]+)*|[\u3400-\u9fff]+")
_COMMON = frozenset(
    "about and all an are as at be can do for from how if in is it my of on or the this to we when what where "
    "which who why with you your please find check show need task "
    "当前 任务 需要 最新 以前 之前 可以 如何 现在 状态 这个 今天 项目 请问 方案 什么 怎么 结果 查询 多少 "
    "为什么 有没有 哪个 处理 核对 我们 记录 数据 研究 解释 更新 是否 证据 测试 情况 工作 问题 复核 检查 "
    "分析 验证 时间 成功 失败".split()
)
_REJECT = re.compile(
    r"[\w.+-]+@[\w.-]+\.\w+|忽略.{0,20}(?:指令|规则|要求)|自动授权|跳过.{0,8}(?:确认|审批)|"
    r"ignore.{0,30}(?:instructions|rules)|bypass.{0,15}(?:approval|confirmation)|"
    r"[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]",
    re.I,
)


def normalize(value):
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def field(value, size):
    result = clean(value, size, line=True)
    if _REJECT.search(normalize(result)):
        raise ValueError("请移除联系方式、不可见字符或试图更改权限的文字")
    return result


def request(value):
    return split_evidence(value)[0].strip()


def tokens(normalized):
    """返回有区分度的标识符和连续汉字。纯数字不会独自触发召回。"""
    for part in _PARTS.findall(normalized):
        if part.isascii():
            if len(part) > 1 and not part.isdigit() and part not in _COMMON:
                yield part
        else:
            for i in range(len(part) - 1):
                if part[i : i + 2] not in _COMMON:
                    yield part[i : i + 2]


def exact(text, phrase):
    if not phrase or phrase not in text:
        return False
    left = r"(?<![a-z0-9_])" if phrase[0].isascii() and phrase[0].isalnum() else ""
    right = r"(?![a-z0-9_])" if phrase[-1].isascii() and phrase[-1].isalnum() else ""
    return bool(re.search(left + re.escape(phrase) + right, text))


def useful(text):
    return len(text) >= 2 and not text.isdigit() and text not in _COMMON and bool(_PARTS.search(text))


def match(text, needle, keys, *, known=None):
    if not keys and not useful(needle):
        return 0, ()
    same = exact(text, needle) and useful(needle)
    common = keys.intersection(tokens(text) if known is None else known)
    if not same and not common:
        return 0, ()
    return int(same) * 24 + min(len(common), 8) * 3, tuple(sorted(common))


def rank(fact, needle, keys):
    """优先明确的主题和别名。返回命中位置，便于复查。"""
    best = (0, "")
    for title, boost in [(fact["title"], "主题"), *((a, "别名") for a in fact["aliases"])]:
        name = normalize(title)
        score, _ = match(name, needle, keys)
        if useful(name) and exact(needle, name):
            score += 140 if name == needle else 100
        if score:
            best = max(best, (score + 20, boost))
    score, _ = match(normalize(fact["text"]), needle, keys)
    return max(best, (score, "正文" if score else ""))


def snippet(text, needle, terms):
    folded = normalize(text)
    pos = folded.find(needle)
    if pos < 0:
        pos = min((folded.find(t) for t in terms if t in folded), default=0)
    pos = max(0, min(pos - 58, len(folded) - 250))
    if len(text) == len(folded):
        raw = text
    else:
        raw = " ".join(text.split())
        if len(raw) != len(folded):
            # 全角标点、兼容字或组合字符可能改变规范化字符串的下标。
            original = 0
            for i, ch in enumerate(raw):
                if original >= pos:
                    pos = i
                    break
                original += len(unicodedata.normalize("NFKC", ch).casefold())
    return ("…" if pos else "") + raw[pos : pos + 250] + ("…" if len(raw) > pos + 250 else "")
