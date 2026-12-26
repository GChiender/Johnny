"""可选的本机 PDF 验证。显式提供两篇论文的路径，不下载、不保存正文、不调用模型。"""

import argparse
from pathlib import Path

from johnny.reader_io import load_source
from johnny.reading import draft, study


def verify(path, work, length, questions):
    src = load_source(path)
    src["title"] = work
    pages = src["text"].replace("\r\n", "\n").replace("\r", "\n").split("\f")
    assert len(pages) == length, (work, "文件页数", len(pages))
    print(f"{work}，{length} 页")
    total = 0
    for question, target in questions:
        doc = study([src], question)["documents"][0]
        hits = doc["matches"]
        positions = [row["page"] for row in hits]
        print(f"{question}，候选页 {positions}，核对页 {target}")
        assert target in positions
        for entry in hits:
            page = pages[entry["page"] - 1]
            lines = page.split("\n")
            offset = sum(len(s) + 1 for s in lines[: entry["line"] - 1])
            pos = page.find(entry["quote"], offset)
            assert pos >= 0 and page.count("\n", 0, pos) + 1 == entry["line"]
            total += 1
    return src, total


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("diffusion", type=Path, help="arXiv 2303.04137v5")
    parser.add_argument("bimanual", type=Path, help="arXiv 2304.13705v1")
    args = parser.parse_args()
    a, n = verify(
        args.diffusion,
        "2303.04137v5",
        19,
        [("Push-T 成功率", 9), ("推理延迟", 4), ("随机种子", 7), ("局限性", 13)],
    )
    b, m = verify(
        args.bimanual,
        "2304.13705v1",
        18,
        [("ACT 成功率", 9), ("动作序列", 5), ("随机种子", 9), ("局限性", 10)],
    )
    result = study([a, b], "成功率", "compare")
    chosen = [doc["matches"][0]["id"] for doc in result["documents"]]
    goal = draft([a, b], "成功率", "compare", chosen)["goal"]
    assert all(doc["title"] in goal and doc["matches"][0]["quote"] in goal for doc in result["documents"])
    print(f"{n + m} 个候选片段对应提取文本页行，跨论文草稿已核对。仅检查指定页是否出现，不评估答案准确率。")
