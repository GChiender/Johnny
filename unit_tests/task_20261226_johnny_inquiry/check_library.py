"""用明确提供的公开 PDF 检查后台无问题选题、跨资料查证和移除，输出仅含页码与计数。"""

import argparse
import json
import tempfile
from pathlib import Path

from johnny.reader_io import load_source
from johnny.workspace import Workspace


def check(files):
    with tempfile.TemporaryDirectory() as d:
        project = Path(d) / "project"
        project.mkdir()
        w = Workspace(project, Path(d) / "state")
        content = {}
        for path in files:
            source = load_source(path)
            card = w.library.add(**source)
            content[card["version"]] = source["text"].replace("\r\n", "\n").replace("\r", "\n").split("\f")
        assert not w.list() and not w.pulse.feed()["interests"]
        assert w.pulse.tick()["scanned"]
        work = w.pulse.feed()["items"]
        linked = w.library.ask("成功率")
        assert len(linked["evidence"]) >= 2
        assert len([r for r in work if r["category"] == "caveat"]) == 2
        found = []
        for row in [*work, linked]:
            for ev in row["evidence"]:
                page = content[ev["version"]][ev["page"] - 1]
                offset = sum(len(v) + 1 for v in page.split("\n")[: ev["line"] - 1])
                pos = page.find(ev["quote"], offset)
                assert pos >= 0 and page.count("\n", 0, pos) + 1 == ev["line"]
                found.append((ev["page"], ev["line"]))
        refresh = Workspace(project, Path(d) / "state")
        assert not refresh.pulse.tick()["scanned"]
        for version in content:
            refresh.library.remove(version)
        assert not refresh.pulse.feed()["items"]
        assert refresh.pulse.tick()["scanned"] and not refresh.pulse.feed()["items"]
        print(
            json.dumps(
                dict(
                    docs=len(files),
                    unprompted=len(work),
                    page_lines=found,
                    query_sources=len(linked["evidence"]),
                    removed=True,
                ),
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("papers", type=Path, nargs=2)
    check(parser.parse_args().papers)
