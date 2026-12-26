"""本地时间建议。只在有明确日期和时钟，或明确提醒意图与时长时提供候选。"""

import re
import unicodedata
from datetime import date, timedelta

DIGITS = "零一二三四五六七八九"
NUM = r"[0-9零〇一二两三四五六七八九十]"
RELATIVE = {
    "今天": 0,
    "今日": 0,
    "今晚": 0,
    "今早": 0,
    "明天": 1,
    "明日": 1,
    "明早": 1,
    "明晚": 1,
    "后天": 2,
}
PERIOD = {"明早": "早上", "今早": "早上", "今晚": "晚上", "明晚": "晚上"}
WEEK = re.compile(r"(本|这|下)?(?:周|星期)([一二三四五六日天])")
DAY = re.compile(
    "|".join(RELATIVE)
    + r"|(?<![上下本这每])"
    + WEEK.pattern
    + r"|(?<![\d年])(?:\d{4}年)?\d{1,2}月\d{1,2}[号日]|(?<!\d)\d{4}-\d{2}-\d{2}(?!\d)"
)
CLOCK = re.compile(
    rf"(凌晨|上午|早上|中午|下午|晚上|傍晚)?({NUM}{{1,3}})"
    rf"(?::([0-9]{{2}})|[点时](?:(半|一刻|三刻)|({NUM}{{1,3}})分?)?)"
    rf"(?!{NUM}|[:半刻多几]|左右|上下|[+-]\d\d:?\d\d)"
)
DELAY = re.compile(
    rf"(?<![.\-+~约到至或和、几小时分])(?<!{NUM})"
    rf"(?P<span>半个?小时|[一两二三]刻钟|{NUM}{{1,5}}个?半?小时(?:{NUM}{{1,3}}分钟)?|{NUM}{{1,5}}分钟)后"
)
ENGLISH = re.compile(r"\bremind me in ([0-9]{1,5})\s*(minutes?|hours?)\b")
EXCLUDE = re.compile(
    r"不要|不用|别在|别提醒|取消|无需|不必|每天|每日|每周|每星期|每隔|每月|大约|大概|左右|差不多|"
    r"北京时间|当地时间|时区|美东时间|夏令时|格林威治|(?<![a-z])(?:utc|gmt|[epmc][ds]t|cest|cet)(?![a-z])|"
    r"\b(?:cancel|every|don't|do not)\b"
)
QUOTED = re.compile(r'「[^」]*」|“[^”]*”|"[^"]*"|‘[^’]*’|`[^`]*`')


def number(token):
    token = token.replace("两", "二").replace("〇", "零")
    if token.isascii() and token.isdecimal():
        return int(token)
    if len(token) == 1 and token in DIGITS:
        return DIGITS.index(token)
    if re.fullmatch("零[一二三四五六七八九]", token):
        return DIGITS.index(token[1])
    if re.fullmatch("[二三四五六七八九]?十[一二三四五六七八九]?", token):
        a, b = token.split("十")
        return (DIGITS.index(a) if a else 1) * 10 + (DIGITS.index(b) if b else 0)
    raise ValueError("无法确定数词")


def duration(span):
    if span in ("半小时", "半个小时"):
        return 30
    if span.endswith("刻钟"):
        return number(span[0]) * 15
    if "小时" not in span:
        return number(span[:-2])
    first, rest = span.split("小时")
    hours = number(first.removesuffix("半").removesuffix("个"))
    minutes = number(rest[:-2]) if rest else 0
    if minutes >= 60 or ("半" in first and rest):
        raise ValueError("时长格式不明确")
    return hours * 60 + minutes + (30 if "半" in first else 0)


def calendar_day(token, today):
    if token in RELATIVE:
        return {"days": RELATIVE[token]}
    week = WEEK.fullmatch(token)
    if week:
        target = "一二三四五六日".index(week[2].replace("天", "日"))
        delta = target - today.weekday()
        if not week[1]:
            delta %= 7
        elif week[1] == "下":
            delta += 7
        day = today + timedelta(days=delta)
    elif "-" in token:
        day = date.fromisoformat(token)
    else:
        parts = [int(n) for n in re.findall(r"\d+", token)]
        if len(parts) == 3:
            day = date(*parts)
        else:
            month, day_of_month = parts
            year = today.year + int((month, day_of_month) < (today.month, today.day))
            day = date(year, month, day_of_month)
    return {"date": day.isoformat()}


def clock_fields(match, token):
    period, h, colon, quarter, m = match.groups()
    implicit = PERIOD.get(token)
    if implicit and period and period != implicit:
        raise ValueError("早晚描述冲突")
    period = period or implicit
    hour = number(h)
    minute = {"半": 30, "一刻": 15, "三刻": 45}[quarter] if quarter else number(colon or m or "0")
    if hour > 23 or minute > 59 or (period and not 1 <= hour <= 12):
        raise ValueError("时间越界")
    if period in ("早上", "上午", "晚上", "傍晚") and hour == 12:
        raise ValueError("十二点的日界不明确")
    if period == "中午" and hour not in (1, 2, 11, 12):
        raise ValueError("时段冲突")
    if period in ("下午", "晚上", "中午", "傍晚") and not (period == "中午" and hour == 11):
        hour = hour % 12 + 12
    if period == "凌晨":
        hour %= 12
    return {"hour": hour, "minute": minute}


def time_hint(text, *, today=None):
    text = QUOTED.sub(" ", unicodedata.normalize("NFKC", text).casefold())
    # 保留日期和时钟相邻数字间的分隔，避免把 01-02 18:00 当成一个数字。
    plain = re.sub(r"(?<=\d)\s+(?=\d)", " ", text)
    plain = re.sub(r"(?<!\d)\s+|\s+(?!\d)", "", plain)
    if EXCLUDE.search(text) or re.search(
        r"(?:或|和|至|到|[-~—、])(?:上午|下午|晚上)?" + NUM + r"+(?:小时|分钟)", plain
    ):
        return None
    days = list(DAY.finditer(plain))
    # 星期一的“一”属于星期名称，不能与后面的钟点拼接。
    tail = plain[days[0].end() :].lstrip() if days else plain
    clocks = list(CLOCK.finditer(tail))
    relative = list(DELAY.finditer(plain))
    english = list(ENGLISH.finditer(text))
    try:
        if relative or english:
            if len(relative) + len(english) != 1 or days or clocks:
                return None
            if english:
                n, unit = english[0].groups()
                minutes = int(n) * (60 if unit.startswith("hour") else 1)
            else:
                delay = relative[0]
                if not (
                    re.match("提醒|叫我|通知", plain[delay.end() :])
                    or re.search("(提醒我|叫我|通知我)(?:在)?$", plain[: delay.start()])
                ):
                    return None
                minutes = duration(delay["span"])
            return {"minutes": minutes} if 1 <= minutes <= 10080 else None
        if len(days) != 1 or len(clocks) != 1 or clocks[0].start():
            return None
        token = days[0][0]
        before = plain[: days[0].start()]
        if CLOCK.search(before) or re.search(r"[约几上下]$", before):
            return None
        return {**calendar_day(token, today or date.today()), **clock_fields(clocks[0], token)}
    except (ValueError, OverflowError):
        return None
