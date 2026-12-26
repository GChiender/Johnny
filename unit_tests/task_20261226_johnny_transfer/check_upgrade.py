"""使用官方历史版本的本地副本复查技能、备份和旧版项目接续。仅接受下列三个发布文件。"""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from johnny.catalog import Catalog
from johnny.workspace import Workspace

ARCHIVES = {
    "0.1.0": ("fbea1c4f61b4eb3df867177eabdce02b081ff962373e8977b7bf08e48b0feaa4", "Johnny-skills"),
    "0.2.0": ("7c8a35098d0966d79a26c8977f9d31d8882161eda6840919f461980f1ff91abf", "Johnny-skills-v0.2.0"),
    "app": ("267c1dbbcacb133c4ed8777e6e8fc65b84db0ec217a947f6a510a2402b1537c2", "Johnny-v0.2.0"),
}


def extract(path, version, root):
    expected, folder = ARCHIVES[version]
    if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError("文件与官方发行记录不匹配")
    with ZipFile(path) as files:
        if any(not (root / name).resolve().is_relative_to(root) for name in files.namelist()):
            raise ValueError("意外的文件名")
        files.extractall(root)
    return root / folder


def content(folder):
    return {
        p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in folder.rglob("*")
        if p.is_file()
    }


def upgrade(path, version, root):
    package = Catalog()
    home = extract(path, version, root) / "skills"
    before = content(home)
    preview = package.manage(home, upgrade=True, preview=True)
    assert preview["preview"] and not preview["conflicts"] and not preview["installed"]
    assert content(home) == before and not preview["backup"]
    changed = {
        "johnny-" + k
        for k in [
            "assistant",
            "research",
            "brief",
            "self-improving",
            "paper-reader",
            "experiment",
            "agent-eval",
            "robot-agent",
        ]
    }
    if version == "0.1.0":
        changed.add("johnny-agent-architect")
    assert set(preview["upgraded"]) == changed
    report = package.manage(home, upgrade=True)
    assert report["upgraded"] == preview["upgraded"] and len(report["unchanged"]) == 20 - len(changed)
    backup = Path(report["backup"])
    assert backup.parent == home.parent
    assert content(backup) == {p: h for p, h in before.items() if p.split("/")[0] in report["upgraded"]}
    assert content(home) == content(package.pack)
    again = package.manage(home, upgrade=True)
    assert len(again["unchanged"]) == 20 and not again["backup"]
    return dict(
        version=version,
        upgraded=report["upgraded"],
        preserved=len(report["unchanged"]),
        backup_verified=True,
        repeat_unchanged=20,
    )


def continuity(path, root):
    previous = extract(path, "app", root)
    project, store = root / "合成研究", root / "state"
    project.mkdir()
    create = """
from pathlib import Path
import sys,json
from johnny.workspace import Workspace
w=Workspace(Path(sys.argv[1]),Path(sys.argv[2]))
a=w.add("旧版光照记录",key="first-test")
task=a["id"]
r=w.finish(task,w.start(task),dict(status="done",answer="照明设置为侧光",evidence=["试验表第 4 行"],question="",reflection="none"))
w.feedback(task,"helpful",r["version"],None)
w.remember("试验报告","先给组间差异")
pending=w.add("照明设置？")
print(json.dumps([task,pending["id"]]))
"""
    result = subprocess.check_output(
        [sys.executable, "-B", "-X", "utf8", "-c", create, str(project), str(store)], cwd=previous, timeout=60
    )
    done, open_job = json.loads(result)
    updated = Workspace(project, store)
    original = updated.get(done)
    assert original["answer"] == "照明设置为侧光" and original["evidence"] == ["试验表第 4 行"]
    assert "先给组间差异" in str(updated.notes())
    assert updated.memory.search("照明设置")["episodes"][0]["job"] == done
    assert updated.pulse.tick()["scanned"]
    card = updated.pulse.feed()["items"][0]
    assert card["job"] == open_job and card["evidence"][0]["job"] == done
    assert not card["can_draft"]
    updated.memory.put("身份代号", "T-00", "新项目记录")
    again = Workspace(project, store)
    assert again.get(done) == original
    assert again.pulse.tick()["scanned"]
    assert not again.pulse.tick()["scanned"]
    assert again.memory.search("身份代号")["facts"][0]["text"] == "T-00"
    with again.conn() as db:
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
    return dict(migration="0.2.0", tasks=len(again.list()), history=True, new_writes=True, integrity=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("v1", "v2", "previous"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="Johnny 发行核对 ") as tmp:
        base = Path(tmp).resolve()
        print(
            json.dumps(
                [
                    upgrade(args.v1, "0.1.0", base),
                    upgrade(args.v2, "0.2.0", base),
                    continuity(args.previous, base),
                ],
                ensure_ascii=False,
            )
        )
