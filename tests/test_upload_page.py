import sys
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "demo"))


@pytest.fixture(scope="module")
def url():
    from upload_page import Handler

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def post(url, **files):
    body = b""
    for name, data in files.items():
        body += (f'--XX\r\nContent-Disposition: form-data; name="{name}"; filename="r.{name}"\r\n'
                 "Content-Type: application/octet-stream\r\n\r\n").encode() + data + b"\r\n"
    request = urllib.request.Request(url + "/check", body + b"--XX--\r\n", {"Content-Type": "multipart/form-data; boundary=XX"})
    try:
        with urllib.request.urlopen(request) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def test_upload_returns_the_report(url, fixtures):
    docx, pdf = fixtures()
    status, page = post(url, docx=docx.read_bytes(), pdf=pdf.read_bytes(), batch=b"2023-2028")
    assert status == 200 and "100%" in page and "0 errors" in page


def test_bad_file_gives_a_message_not_a_crash(url):
    status, page = post(url, docx=b"hello")
    assert status == 400 and "not a readable .docx" in page
