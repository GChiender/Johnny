"""整批预检。只允许显式升级与已知发布快照完全一致的目录，保留可恢复的原件。"""

import hashlib
import json
import os
import tempfile
from pathlib import Path

from .catalog import files


def known():
    # 只信任随发行包明确列出的清单，同一技能可以从多个原版直接升级。
    versions = {}
    for manifest in ("v0.1.0.json", "v0.2.0.json"):
        snapshots = json.loads(Path(__file__).with_name(manifest).read_text(encoding="utf-8"))
        for name, fingerprint in snapshots.items():
            versions.setdefault(name, set()).add(fingerprint)
    return versions


def _matches(prior, current):
    if isinstance(prior, (set, frozenset)):
        return current in prior
    return current == prior


def digest(content):
    entries = {p.as_posix(): hashlib.sha256(raw).hexdigest() for p, raw in content.items()}
    canonical = json.dumps(entries, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(canonical).hexdigest()


def fingerprint(path):
    if not path.is_dir() or path.is_symlink() or path.resolve() != path:
        return None
    return digest(files(path))


def publish(dest, todo, backup):
    # 所有待发布的新文件先落在同一文件系统，程序只删除自身创建的暂存目录。
    with tempfile.TemporaryDirectory(dir=dest, prefix=".johnny-stage-") as tmp:
        stage = Path(tmp)
        for name, (content, _) in todo.items():
            for rel, body in content.items():
                (stage / name / rel).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                (stage / name / rel).write_bytes(body)
        originals, published = {}, []
        try:
            for name, (content, previous) in todo.items():
                target = dest / name
                if previous is not None:
                    saved = backup / name
                    target.rename(saved)
                    originals[target] = saved
                    if fingerprint(saved) != previous:
                        raise FileExistsError(f"升级期间技能已改变 {name}")
                if os.path.lexists(target):
                    raise FileExistsError(f"安装期间出现同名目录 {name}")
                (stage / name).rename(target)
                published.append((target, digest(content)))
        except BaseException as exc:
            # 仅撤回本次写入且仍保持原样的副本。遇到外部编辑时保留现场与备份。
            incomplete = False
            for path, expected in reversed(published):
                try:
                    if fingerprint(path) == expected:
                        path.rename(stage / path.name)
                    else:
                        incomplete = True
                except (OSError, ValueError):
                    incomplete = True
            for path, saved in originals.items():
                try:
                    if os.path.lexists(path):
                        incomplete = True
                    else:
                        saved.rename(path)
                except OSError:
                    incomplete = True
            if incomplete:
                where = f"。原件备份目录 {backup}" if backup else ""
                raise OSError("安装期间文件发生变化，请核对技能目录" + where) from exc
            raise


def manage(catalog, dest=None, *, upgrade=False, preview=False):
    root = Path(dest or Path.home() / ".agents" / "skills").expanduser().resolve()
    legacy = known() if upgrade else {}
    report = dict(preview=preview, installed=[], upgraded=[], unchanged=[], conflicts=[], backup=None)
    todo = {}
    for name in catalog.validate():
        target = root / name
        content = files(catalog.pack / name)
        if not os.path.lexists(target):
            report["installed"].append(name)
            todo[name] = content, None
            continue
        try:
            current = fingerprint(target)
        except (OSError, ValueError):
            current = None
        if current == digest(content):
            report["unchanged"].append(name)
        elif current and _matches(legacy.get(name), current):
            report["upgraded"].append(name)
            todo[name] = content, current
        else:
            report["conflicts"].append(name)
    if preview:
        return report
    if report["conflicts"]:
        raise FileExistsError("已有不同内容，整批未写入。请先检查 " + "、".join(report["conflicts"]))
    if not todo:
        return report
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    backup = None
    if report["upgraded"]:
        backup = Path(tempfile.mkdtemp(dir=root.parent, prefix="johnny-backup-"))
        report["backup"] = str(backup)
    publish(root, todo, backup)
    return report
