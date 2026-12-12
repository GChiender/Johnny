"""用原生子进程运行安装副本，不依赖仓库的工作目录或模型服务。"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from johnny import lab
from johnny.catalog import Catalog


def execute(path, cwd, *args):
    run = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(path), *args],
                         cwd=cwd, capture_output=True, encoding="utf-8", check=False, timeout=12)
    if run.returncode:
        raise AssertionError(f"{path.name} 运行失败。{run.stderr}")
    return json.loads(run.stdout)


def check():
    pack = Catalog()
    with tempfile.TemporaryDirectory() as directory:
        cwd = Path(directory)
        dest = cwd / "另一个项目" / ".agents" / "skills"
        assert set(pack.install(dest)) == set(pack.routes)
        assert pack.install(dest) == []
        for name in lab.TOOLS:
            folder = dest / ("johnny-" + name)
            entry = folder / "scripts" / "analyze.py"
            expected = lab.demo(name)
            assert execute(entry, cwd, "--demo") == expected
            assert execute(entry, cwd, str(folder / "assets" / "example.json")) == expected
            print(name, "样例和指定文件一致")
        ratio = execute(dest / "johnny-ui-ux" / "scripts" / "contrast.py", cwd, "#fff", "#000")
        assert ratio == {"ratio": 21, "normal": True, "large": True}
        print("独立安装与重复安装通过。")


if __name__ == "__main__":
    check()
