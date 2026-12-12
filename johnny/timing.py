"""小范围离线时间识别。仅用于建议，最终以用户选择的带时区时间为准。"""
import re

DELAY = re.compile(r"(?<![\d.])(\d{1,4})\s*(分钟|小时)后\s*(?:提醒|叫我|通知)|"
                   r"\bremind me in (\d{1,4})\s*(minutes?|hours?)\b")
CLOCK = re.compile(
    r"(今天|明天|后天|明早|今晚|明晚)\s*(凌晨|上午|早上|中午|下午|晚上)?\s*"
    r"(\d{1,2})\s*(?:点\s*(半|\d{1,2}\s*分)?|:(\d{2}))(?!\d)")
RANGE = re.compile(r"(?:到|至|[-~—]|和|或)\s*(?:上午|下午|晚上)?\s*\d{1,2}\s*(?::|点)")


def time_hint(text):
    relative = DELAY.findall(text)
    clocks = list(CLOCK.finditer(text))
    if len(relative) + len(clocks) != 1 or RANGE.search(text):
        return None
    if relative:
        n, unit, en, en_unit = relative[0]
        minutes = int(n or en) * (60 if unit == "小时" or en_unit.startswith("hour") else 1)
        return {"minutes": minutes} if 1 <= minutes <= 10080 else None
    when, period, hour, part, minute = clocks[0].groups()
    hour = int(hour)
    period = period or {"明早": "早上", "今晚": "晚上", "明晚": "晚上"}.get(when)
    minute = 30 if part == "半" else int(minute or (part or "0").rstrip("分"))
    if hour > 23 or minute > 59 or (period and not 1 <= hour <= 12):
        return None
    if period in ("下午", "晚上", "中午"):
        if period == "中午" and hour not in (1, 2, 11, 12):
            return None
        if period == "晚上" and hour == 12:
            return None
        hour = hour if period == "中午" and hour == 11 else hour % 12 + 12
    elif period:
        hour %= 12
    days = 2 if when == "后天" else int(when.startswith("明"))
    return {"days": days, "hour": hour, "minute": minute}
