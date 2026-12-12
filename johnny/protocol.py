"""模型只能返回文本成果与固定自评类别，不接受可执行操作。"""
from .catalog import clean

CHECKS = {
    "missing-source": "复核关键结论的来源和日期。",
    "unclear-scope": "先确认目标对象、适用范围与时间段。",
    "weak-comparison": "比较之前统一样本、分母和评测条件。",
    "untested": "明确标注关键未测范围和影响。",
    "too-verbose": "先给结论和下一步，收起次要细节。",
}
FIELDS = {
    "status": {"type": "string", "enum": ["done", "waiting"]},
    "answer": {"type": "string"},
    "evidence": {"type": "array", "items": {"type": "string"}},
    "question": {"type": "string"},
    "reflection": {"type": "string", "enum": ["none", *CHECKS]},
}
SCHEMA = {"type": "object", "properties": FIELDS, "required": list(FIELDS), "additionalProperties": False}


def validate(result):
    if (not isinstance(result, dict) or result.keys() != FIELDS.keys()
            or result["status"] not in FIELDS["status"]["enum"]
            or result["reflection"] not in FIELDS["reflection"]["enum"]):
        raise ValueError("结果状态、字段或自评类别不符合协议")
    evidence = result["evidence"]
    if not isinstance(evidence, list) or len(evidence) > 20:
        raise ValueError("依据必须是最多 20 条的列表")
    waiting = result["status"] == "waiting"
    question = result["question"]
    if not waiting and question != "":
        raise ValueError("已交付任务不应包含阻塞性问题")
    return dict(result, answer=clean(result["answer"], 24000),
                evidence=[clean(v, 1200) for v in evidence],
                question=clean(question, 600) if waiting else "")
