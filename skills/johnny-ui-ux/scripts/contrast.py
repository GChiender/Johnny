"""离线计算两个不透明 sRGB 色值的文字对比度。"""
import argparse
import json
import re


def luminance(color):
    if not isinstance(color, str) or not re.fullmatch(r"#(?:[0-9a-fA-F]{3}){1,2}", color):
        raise ValueError("请输入 #RGB 或 #RRGGBB 实色")
    raw = color[1:]
    if len(raw) == 3:
        raw = "".join(c * 2 for c in raw)
    rgb = (v / 255 for v in bytes.fromhex(raw))
    linear = (v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb)
    return sum(a * b for a, b in zip(linear, (0.2126, 0.7152, 0.0722)))


def contrast(foreground, background):
    dark, light = sorted(map(luminance, (foreground, background)))
    ratio = (light + 0.05) / (dark + 0.05)
    return {"ratio": round(ratio, 4), "normal": ratio >= 4.5, "large": ratio >= 3}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("foreground")
    parser.add_argument("background")
    args = parser.parse_args()
    try:
        print(json.dumps(contrast(args.foreground, args.background)))
    except ValueError as exc:
        parser.error(str(exc))
