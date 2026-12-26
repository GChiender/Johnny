"""仅由 reader_io 通过隔离子进程唤起。标准输入/输出传输，不保留原文件。"""

import io
import json
import logging
import sys

BUDGET = 640 * 1024 * 1024


def limit_memory():
    if sys.platform == "win32":
        # 将当前子进程置入单进程内存上限受控的 Windows Job，句柄随进程关闭。
        import ctypes as c
        from ctypes import wintypes as w

        class Basic(c.Structure):
            _fields_ = [
                ("times", c.c_int64 * 2),
                ("flags", w.DWORD),
                ("min", c.c_size_t),
                ("max", c.c_size_t),
                ("active", w.DWORD),
                ("affinity", c.c_size_t),
                ("priority", w.DWORD),
                ("schedule", w.DWORD),
            ]

        class Extended(c.Structure):
            _fields_ = [
                ("basic", Basic),
                ("io", c.c_uint64 * 6),
                ("process_memory", c.c_size_t),
                ("job_memory", c.c_size_t),
                ("peak_process", c.c_size_t),
                ("peak_job", c.c_size_t),
            ]

        kernel = c.WinDLL("kernel32", use_last_error=True)
        create = kernel.CreateJobObjectW
        create.restype = w.HANDLE
        create.argtypes = (c.c_void_p, w.LPCWSTR)
        info = kernel.SetInformationJobObject
        info.argtypes = (w.HANDLE, c.c_int, c.c_void_p, w.DWORD)
        assign = kernel.AssignProcessToJobObject
        assign.argtypes = (w.HANDLE, w.HANDLE)
        job = create(None, None)
        config = Extended()
        config.basic.flags = 0x100  # JOB_OBJECT_LIMIT_PROCESS_MEMORY
        config.process_memory = BUDGET
        if not job or not info(job, 9, c.byref(config), c.sizeof(config)) or not assign(job, w.HANDLE(-1)):
            raise OSError("job")
    else:
        import resource

        _, hard = resource.getrlimit(resource.RLIMIT_AS)
        bound = BUDGET if hard == resource.RLIM_INFINITY else min(BUDGET, hard)
        resource.setrlimit(resource.RLIMIT_AS, (bound, hard))


def run():
    logging.disable(logging.CRITICAL)
    try:
        limit_memory()
    except (ImportError, AttributeError, OSError, ValueError):
        return {"error": "budget"}
    try:
        from pypdf import PdfReader
    except ImportError:
        return {"error": "missing"}
    try:
        raw = sys.stdin.buffer.read(12582913)
        if len(raw) > 12582912 or not raw.startswith(b"%PDF-"):
            return {"error": "invalid"}
        doc = PdfReader(io.BytesIO(raw))
        if doc.is_encrypted:
            return {"error": "encrypted"}
        if len(doc.pages) > 240:
            return {"error": "large"}
        pages = []
        size = 0
        for page in doc.pages:
            content = page.get_contents()
            if content is not None and len(content.get_data()) > 8 * 1024 * 1024:
                return {"error": "large"}
            text = (page.extract_text() or "").replace("\f", "\n")
            size += len(text) + 1
            if size > 600001:
                return {"error": "large"}
            pages.append(text)
        return {"pages": pages}
    except MemoryError:
        return {"error": "large"}
    except Exception:
        # 不把解析器异常或源文件片段送回网页。
        return {"error": "invalid"}


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
