"""读取显式指定的论文。网页只传文件内容，文件路径仅允许来自命令行。"""

import json
import os
import re
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path

from .reading import MAX_PAGES, validate_sources

MAX_PDF = 12 * 1024 * 1024
MAX_TEXT = 2400003
WORKER = Path(__file__).with_name("pdf_worker.py")
SLOT = threading.BoundedSemaphore(1)
PROTECTED = {"id", ".ssh", ".aws", ".gemini", ".codex", ".gnupg", ".git", ".kube", ".azure"}
FAILURES = {
    "encrypted": "文件受密码保护，请自行解密后再导入已获准使用的副本",
    "large": "文件的页数或解压内容超出限制，请分段导出",
    "missing": "当前 Python 环境没有可用的 pypdf，请改用 TXT、Markdown 或粘贴文本",
    "invalid": "无法解析此 PDF，请检查文件或改用提取后的文本",
    "budget": "无法为解析器设置资源上限，请改用纯文本",
}


@lru_cache(maxsize=1)
def pdf_available():
    """探测与 PDF 子进程一致的隔离环境，不在服务进程加载外部解析器。"""
    try:
        check = subprocess.run(
            [sys.executable, "-I", "-B", "-c", "from pypdf import PdfReader"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=6,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return check.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def extract_pdf(raw):
    if not isinstance(raw, bytes) or not raw.startswith(b"%PDF-"):
        raise ValueError("请选择带有 PDF 文件头的文本型论文")
    if len(raw) > MAX_PDF:
        raise ValueError("PDF 文件超过 12 MiB，请先分段")
    if not SLOT.acquire(blocking=False):
        raise ValueError("本机正在读取另一份 PDF，请稍后重试")
    try:
        env = {
            k: os.environ[k]
            for k in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "LANG")
            if k in os.environ
        }
        try:
            run = subprocess.run(
                [sys.executable, "-I", "-B", "-X", "utf8", str(WORKER)],
                input=raw,
                timeout=30,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if run.returncode or len(run.stdout) > 4 * 1024 * 1024:
                raise ValueError
            payload = json.loads(run.stdout)
            if not isinstance(payload, dict):
                raise ValueError
        except subprocess.TimeoutExpired as exc:
            raise ValueError("读取 PDF 超时，请缩小页数或粘贴片段") from exc
        except (OSError, ValueError, subprocess.SubprocessError, RecursionError) as exc:
            raise ValueError(FAILURES["invalid"]) from exc
        if "error" in payload:
            raise ValueError(FAILURES.get(str(payload["error"]), FAILURES["invalid"]))
        pages = payload.get("pages")
        if not isinstance(pages, list) or not 1 <= len(pages) <= MAX_PAGES:
            raise ValueError(FAILURES["large"])
        if any(not isinstance(p, str) or "\f" in p for p in pages):
            raise ValueError(FAILURES["invalid"])
        # PDF 字体映射有时把公式符号提取为 C0 字符。明确标记损坏位置，保留页码与行号。
        pages = [re.sub(r"[\x00-\x08\x0b\x0e-\x1f\x7f]", "�", p) for p in pages]
        blank = [i for i, p in enumerate(pages, 1) if not p.replace("�", "").strip()]
        if len(blank) == len(pages):
            raise ValueError("未提取到文字。扫描件请先进行 OCR，或粘贴可复制的段落")
        text = "\f".join(pages)
        validate_sources([{"title": "PDF", "text": text}])
        return {"text": text, "pages": len(pages), "blank_pages": blank}
    finally:
        SLOT.release()


def _allowed(path, *, extensions=(".pdf", ".md", ".txt")):
    stem = path.stem.casefold().replace("-", "_").replace(" ", "_")
    credentials = (
        "api_key",
        "password",
        "passwd",
        "secret",
        "secrets",
        "credentials",
        "token",
        "tokens",
        "auth",
        "oauth_creds",
        "access_token",
        "密钥",
        "口令",
        "密码",
    )
    if (
        path.suffix.casefold() not in extensions
        or any(x.casefold() in PROTECTED for x in path.parts)
        or stem in credentials
        or stem.endswith(("_access_token", "_password", "_api_key", "_secret"))
        or stem.startswith((".env", "oauth_", "credentials_", "secret_"))
    ):
        raise ValueError("只读取指定的论文文本或 PDF，请勿提供凭证文件")


def load_source(file):
    requested = Path(file).expanduser()
    _allowed(requested)
    path = requested.resolve()
    _allowed(path)
    if not path.is_file():
        raise ValueError("请检查本地文稿是否存在")
    pdf = path.suffix.casefold() == ".pdf"
    limit = MAX_PDF if pdf else MAX_TEXT
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("论文文件过大，请先按章节拆分")
    if pdf:
        text = extract_pdf(data)["text"]
    else:
        try:
            text = data.decode("utf-8-sig")
        except UnicodeError as exc:
            raise ValueError("文本或 Markdown 须使用 UTF-8 编码") from exc
    return {"title": requested.stem, "text": text}
