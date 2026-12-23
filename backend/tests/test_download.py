"""The range-request downloader against a local server holding a fake 400-route file."""
import importlib.util
import json
import threading
import uuid
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from random import Random

import pytest

spec = importlib.util.spec_from_file_location(
    "download_amazon", Path(__file__).parents[2] / "data" / "download_amazon.py")
dl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dl)


@pytest.fixture(scope="module")
def remote():
    rng = Random(1)
    ids = ["RouteID_" + str(uuid.UUID(int=rng.getrandbits(128))) for _ in range(400)]
    ids = sorted(ids[:320]) + sorted(ids[320:])  # like the real files: two sorted runs, not one
    data = {r: {"AA": {"n": i, "pad": "x" * rng.randint(100, 200_000)}} for i, r in enumerate(ids)}
    blob = json.dumps(data).encode()

    class Handler(BaseHTTPRequestHandler):
        def do_HEAD(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(blob)))
            self.end_headers()

        def do_GET(self):
            a, b = map(int, self.headers["Range"].removeprefix("bytes=").split("-"))
            self.send_response(206)
            self.end_headers()
            self.wfile.write(blob[a:b + 1])

        def log_message(self, *_):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}/f", data, len(blob)
    server.shutdown()


def test_fetches_only_what_is_needed(remote):
    url, data, size = remote
    ids = list(data)
    f = dl.RemoteFile(url, ids)
    for r in [ids[0], ids[-1], *Random(2).sample(ids, 12)]:
        assert f.fetch(r) == data[r]
    assert f.bytes_read < size / 2


def test_unknown_route_is_reported(remote):
    with pytest.raises(LookupError):
        dl.RemoteFile(remote[0], list(remote[1])).fetch("RouteID_12345678-0000-0000-0000-000000000000")
