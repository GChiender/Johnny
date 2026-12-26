"""只比对独占一行、对象完全相同的声明。换算使用十进制，绝不求值原文。"""

import re
from collections import defaultdict
from decimal import Decimal, localcontext

from .lexicon import normalize

_UNITS = {
    "s": ("s", "1"),
    "秒": ("s", "1"),
    "ms": ("s", ".001"),
    "毫秒": ("s", ".001"),
    "us": ("s", ".000001"),
    "μs": ("s", ".000001"),
    "微秒": ("s", ".000001"),
    "min": ("s", "60"),
    "分钟": ("s", "60"),
    "h": ("s", "3600"),
    "小时": ("s", "3600"),
    "Hz": ("Hz", "1"),
    "kHz": ("Hz", "1000"),
    "赫兹": ("Hz", "1"),
    "m": ("m", "1"),
    "米": ("m", "1"),
    "cm": ("m", ".01"),
    "厘米": ("m", ".01"),
    "mm": ("m", ".001"),
    "毫米": ("m", ".001"),
    "%": ("%", "1"),
    "％": ("%", "1"),
}
_NUMBER = re.compile(
    r"(?P<topic>[\w\u3400-\u9fff][\w\u3400-\u9fff .·/()（）_-]{0,79}?)\s*"
    r"(?P<op><=|>=|≤|≥|=)\s*(?P<value>[+-]?\d{1,12}(?:\.\d{1,9})?)\s*"
    r"(?P<unit>" + "|".join(map(re.escape, _UNITS)) + r")[。.]?"
)


def read(line, source):
    match = _NUMBER.fullmatch(line.strip())
    if not match:
        return None
    title = match["topic"].strip()
    unit = match["unit"]
    dimension, factor = _UNITS[unit]
    return dict(
        title=title,
        op={"<=": "≤", ">=": "≥"}.get(match["op"], match["op"]),
        unit=unit,
        dimension=dimension,
        factor=Decimal(factor),
        value=Decimal(match["value"]) * Decimal(factor),
        source=source,
    )


def format_value(number):
    if number == 0:
        return "0"
    return format(number.normalize(), "f")


def compare(entries):
    actual = {e["value"] for e in entries if e["op"] == "="}
    bounds = [e for e in entries if e["op"] != "="]
    if not actual or len(entries) < 2:
        return None
    title = entries[0]["title"]
    origins = [e["source"] for e in entries]
    result = dict(
        category="metric",
        status="conflict",
        question=f"{title}的记录能否相互印证？",
        evidence=origins[:8],
        omitted=max(0, len(origins) - 8),
        calculation=None,
        next="核对对象、单位、观测条件和版本，再决定应采用哪一条记录。",
    )
    if len({v["dimension"] for v in entries}) != 1:
        return dict(result, summary=f"{title}使用不同量纲的单位，不能直接比较。")
    if len(actual) > 1:
        return dict(result, summary=f"{title}有 {len(actual)} 种不同的测量值，不能确定当前值。")
    if not bounds:
        if len({e["unit"] for e in entries}) == 1:
            return None
        return dict(
            result,
            status="equivalent",
            summary=f"{title}的数值换算后一致。",
            next="检查记录的对象与测量方法是否也相同。",
        )
    if len({(v["op"], v["value"]) for v in bounds}) > 1:
        return dict(result, summary=f"{title}有不同门槛，请先确认适用条件。")
    bound = bounds[0]
    with localcontext() as ctx:
        ctx.prec = 36
        delta = next(iter(actual)) - bound["value"]
        signed = delta if bound["op"] == "≤" else -delta
        # 对无法有限表示的分钟、小时差回到秒，避免将舍入写成精确结果。
        factor, unit = bound["factor"], bound["unit"]
        if unit in ("min", "分钟", "h", "小时"):
            unit, factor = "秒", Decimal(1)
        gap = format_value(abs(signed) / factor)
        shown = "个百分点" if bound["dimension"] == "%" else " " + unit
    passed = signed <= 0
    if passed:
        phrase = "恰好达到门槛" if not signed else f"达到门槛，余量 {gap}{shown}"
    else:
        phrase = ("超出上限 " if bound["op"] == "≤" else "低于下限 ") + gap + shown
    return dict(
        result,
        status="met" if passed else "breach",
        summary=f"{title}{phrase}。",
        question=f"{title}是否符合记录中的门槛？",
        calculation=dict(gap=gap, unit=unit, operator=bound["op"]),
        next="结论只适用于所列记录。复查是否同一工况，保留一组新记录独立复验。",
    )


def reports(values):
    groups = defaultdict(list)
    for value in values:
        if value:
            groups[normalize(value["title"])].append(value)
    return {k: r for k, g in groups.items() if (r := compare(g))}
