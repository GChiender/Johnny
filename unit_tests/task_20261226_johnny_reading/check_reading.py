"""使用真实本机 HTTP 与可选的 PDF 子进程。不发起订阅请求，不下载任何资料。"""

import io
import json
import tempfile
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from johnny.desk import Desk, Handler
from johnny.reader_io import pdf_available
from johnny.workspace import Workspace


def document(lines, *, encrypt=False):
    """只用标准库生成简单的合成 PDF，坐标和字节偏移由本函数给出。"""
    kids = " ".join(f"{i * 2 + 4} 0 R" for i in range(len(lines)))
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        f"<< /Type /Pages /Count {len(lines)} /Kids [{kids}] >>",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    for i, text in enumerate(lines):
        stream = f"BT /F1 12 Tf 50 500 Td ({text}) Tj ET"
        objects.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] "
            "/Resources << /Font << /F1 3 0 R >> >> "
            f"/Contents {i * 2 + 5} 0 R >>"
        )
        objects.append(f"<< /Length {len(stream)} >>\nstream\n{stream}\nendstream")
    data = bytearray(b"%PDF-1.4\n")
    offsets = []
    for idx, obj in enumerate(objects, 1):
        offsets.append(len(data))
        data.extend(f"{idx} 0 obj\n{obj}\nendobj\n".encode())
    last = len(data)
    n = len(objects) + 1
    data.extend(f"xref\n0 {n}\n0000000000 65535 f \n".encode())
    for pos in offsets:
        data.extend(f"{pos:010d} 00000 n \n".encode())
    data.extend(f"trailer\n<< /Size {n} /Root 1 0 R >>\nstartxref\n{last}\n%%EOF\n".encode())
    if not encrypt:
        return bytes(data)
    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(data)))
    writer.encrypt("test-only")
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def check(w):
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.desk = Desk(w)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_port}"
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))

        def post(path, body, expect=200, origin=base, mime=None):
            raw = isinstance(body, bytes)
            headers = {
                "Origin": origin,
                "Content-Type": mime or ("application/pdf" if raw else "application/json"),
            }
            req = urllib.request.Request(
                base + "/api/" + path, headers=headers, data=body if raw else json.dumps(body).encode()
            )
            try:
                with client.open(req, timeout=40) as r:
                    assert r.status == expect, (path, r.status, expect)
                    return json.loads(r.read())
            except urllib.error.HTTPError as exc:
                assert exc.code == expect, (path, exc.code, expect)
                return json.loads(exc.read())

        try:
            item = {
                "sources": [
                    {
                        "title": "A",
                        "text": "Methods\n"
                        + ("some data. " * 3200)
                        + "\fResults\n60% success rate on 50 trials.",
                    }
                ],
                "question": "成功率",
                "mode": "read",
            }
            post("add", item, 403)
            post("reading", item, 403, origin="https://example.org")
            item_id = post("reading", item)["documents"][0]["matches"][0]["id"]
            selected = {**item, "selected": [item_id]}
            assert "第 2 页" in post("reading-draft", selected)["goal"]
            post("reading-draft", {**selected, "question": "其他问题"}, 400)
            pdf = document(["A method", "", "A success rate of 75% in 4 trials."])
            post("pdf", pdf, 403, origin="https://example.org")
            post("pdf", pdf, 403, mime="application/json")
            post("pdf", b"not pdf", 400)
            if pdf_available():
                assert post("pdf", pdf)["blank_pages"] == [2]
                text = post("pdf", pdf)["text"]
                report = post("reading", {**item, "sources": [{"title": "Paper", "text": text}]})
                quote = report["documents"][0]["matches"][0]
                assert quote["page"] == 3 and "75%" in quote["quote"]
                assert "OCR" in post("pdf", document(["", ""]), 400)["error"]
                assert "密码" in post("pdf", document(["Test"], encrypt=True), 400)["error"]
                assert "页数" in post("pdf", document(["Limit"] * 241), 400)["error"]
                assert post("pdf", pdf)["pages"] == 3
                print("PDF 独立进程通过。三页定位、无文本、加密、页数超限和失败后恢复。")
            else:
                assert "pypdf" in post("pdf", pdf, 400)["error"]
                print("未安装可选 PDF 依赖。已验证降级提示，未执行 PDF 成功路径。")
            assert w.list() == [] and w.lessons() == []
            print("HTTP 研读、跨来源和体积限制、失效选择、起草不落盘均通过。")
        finally:
            server.shutdown()
            thread.join(timeout=3)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Workspace(tmp, Path(tmp) / "state"))
