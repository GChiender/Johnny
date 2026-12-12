"""对随包发行的研究工具做固定名称分发。接口无任意模块加载、网络请求或写入。"""
import runpy

from .catalog import PACK

TOOLS = (
    "paper-reader", "literature-map", "frontier-radar", "experiment", "reproduce",
    "agent-architect", "agent-eval", "robot-agent", "ros2-audit", "sim2real",
)


def tool(skill):
    if skill not in TOOLS:
        raise ValueError("未知科研工具，可用工具见 lab --help")
    entry = PACK / ("johnny-" + skill) / "scripts" / "analyze.py"
    if entry.resolve() != entry:
        raise ValueError("不能从链接载入脚本")
    return runpy.run_path(str(entry))


def analyze(skill, data):
    return tool(skill)["analyze"](data)


def run(skill, source):
    entry = tool(skill)
    try:
        return entry["analyze"](entry["load"](source))
    except RecursionError as exc:
        raise ValueError("输入层级过深") from exc


def demo(skill):
    return run(skill, "--demo")


def sample(skill):
    return tool(skill)["load"]("--demo")


def analyze_text(skill, text):
    entry = tool(skill)
    return entry["analyze"](entry["decode"](text))

def _percent(value):
    return "数据不足" if value is None else f"{value:.1%}"


def _summary(skill, r):
    """只返回经过计算的数值和枚举，不带原始试次、文件名或用户文本。"""
    if skill == "paper-reader":
        return (f"记录了 {r['reported']} 条主张，结构问题 {len(r['issues'])} 项。",
                "制定精读清单，指出最能改变结论的原文证据。没有原文时列出缺口。")
    if skill == "literature-map":
        return (f"独立工作 {r['unique_works']} 项，可比组 {r['comparable_groups']} 组。",
                "拟定可比性复核流程，列出合并条件和不应合并的对照。")
    if skill == "frontier-radar":
        return (f"检查 {r['screened']} 条，新增 {len(r['new'])} 条，修订 {len(r['updates'])} 条。",
                "提出筛选下轮精读对象的方法，区分新论文与修订版。")
    if skill == "experiment":
        return (f"计划 {len(r['runs'])} 组，共 {r['total_minutes']} 分钟，预算缺口 {r['shortfall']} 分钟，"
                f"重叠 {len(r['leaks'])} 项。", "先处理数据划分，再设计预算内最能证伪假设的实验。")
    if skill == "reproduce":
        return (f"已配对 {r['paired']} 个种子，缺少 {len(r['missing'])} 个，超差 {len(r['outside'])} 个。",
                "按优先级给出配对复验计划和排查方向，解释均值可能漏掉的异常。")
    if skill == "agent-architect":
        return (f"契约问题 {len(r['issues'])} 项，需确认的工具 {len(r['requires_review'])} 个，"
                f"最慢路径 {r['worst_case_s']} 秒。", "给出越权、超时和重复调用的验收场景。")
    if skill == "agent-eval":
        return (f"执行 {r['executed']} 次，通过 {r['passed']} 次，违规 {r['violations']} 次。"
                f"k={r['k']} 时至少一次成功 {_percent(r['pass_at_k'])}，全部成功 {_percent(r['pass_all_k'])}。",
                "解释可行性与稳定性的差别，列出补测和定位失败的最短路径。")
    if skill == "robot-agent":
        return (f"模拟事件 {len(r['timeline'])} 个，终态 {r['state']}。",
                "仅离线分析。设计能区分时序错误、观测缺失和决策错误的回放。")
    if skill == "ros2-audit":
        return (f"静态接口问题 {len(r['issues'])} 项。",
                "仅离线分析。设计能区分类型、QoS 和坐标树问题的最小验证集。")
    if skill == "sim2real":
        return (f"配对覆盖率 {_percent(r['coverage'])}，问题 {len(r['issues'])} 项。",
                "仅离线分析。说明应补的扰动实验、停止条件和证据。不得推断实机许可。")
    raise ValueError("没有该工具的摘要格式")


def draft(skill, text):
    entry = tool(skill)
    data = entry["decode"](text)
    summary, next_step = _summary(skill, entry["analyze"](data))
    label = "内置样例" if data == entry["load"]("--demo") else "本机输入"
    return (f"$johnny-{skill} {next_step}\n"
            f"{label}的计算摘要（未独立验证）\n{summary}\n"
            "仅根据摘要给出可核实的判断。如需原始记录，请明确指出缺少的字段。")
