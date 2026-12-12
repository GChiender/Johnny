"""Johnny robot-agent · 只分析本地结构化数据。"""
import json
import sys
from pathlib import Path


def require(ok, message="请对照样例检查输入"):
    if not ok:
        raise ValueError(message)


def word(x):
    require(isinstance(x, str) and x.strip(), "需要非空字符串")
    return x.strip()


def integer(x, minimum=0):
    require(type(x) is int and x >= minimum, "整数类型或取值范围无效")
    return x


def sequence(x, empty=False):
    require(isinstance(x, list) and (empty or x), "需要列表，请检查是否缺少记录")
    return x


def evaluate(data):
    require(data["mode"] == "simulation","仅支持离线模拟轨迹")
    frame = word(data["frame"])
    limit = integer(data["max_age_ms"],1)
    last = None
    previous_observation = None
    timeline = []
    state, reason = "unknown", "empty"
    flow = {("unknown","observe"):"observed", ("observed","observe"):"observed",
            ("observed","propose"):"proposal", ("proposal","verified"):"verified_in_simulation"}
    for sample in sequence(data["events"],empty=True):
        at = integer(sample["time_ms"])
        observed = integer(sample["observed_ms"])
        event = sample["event"]
        require(event in ("observe","propose","verified"))
        require(all(type(sample[k]) is bool for k in ("sensor_ok","stop","cancel")))
        if sample["stop"]:
            state, reason = "stopped","stop"
        elif state in ("stopped","cancelled"):
            pass
        elif sample["cancel"]:
            state, reason = "cancelled","cancel"
        elif state == "hold":
            pass
        else:
            checks = [
                (last is not None and at <= last,"clock"),
                (observed > at,"future"), (at-observed > limit,"stale"),
                (previous_observation is not None and observed < previous_observation,"out-of-order"),
                (event == "verified" and last is not None and observed <= last,"no-new-evidence"),
                (not sample["sensor_ok"],"sensor"),
                (sample.get("frame") != frame,"frame"), (sample.get("unit") != "m","unit"),
                ((state,event) not in flow,"sequence"),
            ]
            fault = next((label for bad,label in checks if bad),None)
            if fault:
                state, reason = "hold",fault
            else:
                state, reason = flow[state,event], event
        last = at
        previous_observation = observed
        timeline.append({"at_ms":at,"state":state,"reason":reason,"age_ms":at-observed})
    return {"state":state,"reason":reason,"timeline":timeline,"can_execute":False}


def _unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("JSON 字段重复")
    return result


def load(source):
    if source == "--demo":
        source = Path(__file__).resolve().parents[1] / "assets" / "example.json"
    path = Path(source).resolve()
    if (path.name.casefold() in {"auth.json","credentials.json","oauth_creds.json","secrets.json"}
            or any(x.casefold() in {"id",".ssh",".gemini",".aws",".gnupg"} for x in path.parts)):
        raise ValueError("不接收凭证文件或受保护目录")
    if path.suffix.lower() != ".json" or not path.is_file():
        raise ValueError("需要本地 JSON 文件或 --demo")
    with path.open("rb") as stream:
        data = stream.read(4_194_305)
    if len(data) > 4_194_304:
        raise ValueError("输入超过 4 MiB")
    return decode(data.decode("utf-8-sig"))


def decode(text):
    return json.loads(text, object_pairs_hook=_unique, parse_constant=lambda _: require(False))


def analyze(data):
    require(isinstance(data, dict))
    try:
        return evaluate(data)
    except (KeyError, TypeError, AttributeError, ArithmeticError, IndexError, RecursionError) as exc:
        raise ValueError("输入不符合此工具的数据约定，请对照随附样例") from exc


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2, "用法：python analyze.py 文件.json 或 --demo")
        result = analyze(load(sys.argv[1]))
        print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    except (ValueError, OSError, RecursionError) as exc:
        print(f"输入无效。{exc}", file=sys.stderr)
        sys.exit(2)
