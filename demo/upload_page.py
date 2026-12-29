"""A one-page local demo:  python demo/upload_page.py  then open http://127.0.0.1:8765

Listens on this computer only. Uploaded files are deleted as soon as the report is made.
"""
from __future__ import annotations

import sys
import tempfile
from email.parser import BytesParser
from email.policy import HTTP
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from reportcheck.cli import run_check
from reportcheck.reader import ReaderError
from reportcheck.report import render_html
from reportcheck.report.html import CSS

PORT = 8765
MAX_BYTES = 60 * 1024 * 1024

FORM = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReportGuard</title><style>%s
label{display:block;font-weight:600;margin:18px 0 4px}input{font:inherit;color:inherit}input[type=text]{padding:8px;border:1px solid var(--line);
border-radius:6px;background:var(--bg);width:100%%;max-width:260px}button{font:inherit;font-weight:600;margin-top:22px;padding:10px 18px;border:0;
border-radius:6px;background:var(--ink);color:var(--bg);cursor:pointer}</style></head><body><main><h1>Check a report</h1>
<p class="soft">Compares your report with the college formatting rules. Files stay on this computer and are deleted after the check.</p>%s
<form class="card" method="post" action="/check" enctype="multipart/form-data">
<label for="d">Word file (.docx)</label><input id="d" name="docx" type="file" accept=".docx" required>
<label for="p">PDF exported from the same Word file</label><input id="p" name="pdf" type="file" accept=".pdf">
<p class="small soft">Without the PDF, page numbers cannot be checked.</p>
<label for="b">Your batch</label><input id="b" name="batch" type="text" placeholder="2023-2028">
<br><button>Check report</button></form></main></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def page(self, html, status=200):
        data = html.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'")
        self.end_headers()
        self.wfile.write(data)

    def form(self, problem="", status=200):
        self.page(FORM % (CSS, f'<div class="note">{escape(problem)}</div>' if problem else ""), status)

    def do_GET(self):
        self.form() if self.path == "/" else self.form("That page does not exist.", 404)

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        if not 0 < size <= MAX_BYTES:
            self.close_connection = True
            return self.form("The files are too large. The limit is 60 MB.", 413)
        head = f"Content-Type: {self.headers.get('Content-Type', '')}\r\n\r\n".encode()
        message = BytesParser(policy=HTTP).parsebytes(head + self.rfile.read(size))
        parts = {p.get_param("name", header="content-disposition"): p for p in message.iter_parts()} if message.is_multipart() else {}
        files = {k: parts[k].get_payload(decode=True) for k in ("docx", "pdf") if k in parts}
        if not files.get("docx"):
            return self.form("Choose the Word file first.", 400)
        batch = parts["batch"].get_payload(decode=True).decode("utf-8", "replace").strip() if "batch" in parts else ""
        with tempfile.TemporaryDirectory(prefix="reportguard-") as tmp:
            paths = {}
            for kind, data in files.items():
                if data:
                    paths[kind] = Path(tmp) / f"report.{kind}"
                    paths[kind].write_bytes(data)
            try:
                run = run_check(paths["docx"], paths.get("pdf"), batch=batch or None)
                self.page(render_html(run, parts["docx"].get_filename() or "report"))
            except ReaderError as e:
                self.form(str(e), 400)

    def log_message(self, *args):
        pass  # file names can identify a student, so nothing is logged


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    print(f"Open http://127.0.0.1:{port}  (Ctrl+C stops it)")
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
