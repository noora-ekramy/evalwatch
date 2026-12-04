from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from evalwatch import CallableTarget, HttpTarget, Response
from evalwatch.target import TargetError, load_callable, to_response


def test_string_becomes_response() -> None:
    assert to_response("hi") == Response(output="hi")


def test_mapping_with_top_level_tokens() -> None:
    r = to_response({"output": "x", "model": "m", "input_tokens": 3, "output_tokens": 4})
    assert (r.model, r.input_tokens, r.output_tokens) == ("m", 3, 4)


def test_mapping_with_openai_style_usage() -> None:
    r = to_response({"output": "x", "usage": {"prompt_tokens": 10, "completion_tokens": 2}})
    assert (r.input_tokens, r.output_tokens) == (10, 2)


def test_mapping_with_retrieval() -> None:
    r = to_response({"output": "x", "retrieved_ids": ["a", 2], "retrieved_context": ["p"]})
    assert r.retrieved_ids == ("a", "2")
    assert r.retrieved_context == ("p",)


def test_structured_output_is_kept() -> None:
    call = {"tool": "cancel_order", "args": {"order_id": "1"}}
    assert to_response({"output": call}).output == call


@pytest.mark.parametrize("bad", [5, None, {"answer": "x"}])
def test_unusable_return_values(bad: object) -> None:
    with pytest.raises(TargetError):
        to_response(bad)


def test_callable_target() -> None:
    target = CallableTarget(lambda q: f"echo: {q}")
    assert target("hi").output == "echo: hi"


def test_load_callable() -> None:
    fn = load_callable("examples.support_bot:answer")
    assert fn("Do you ship to Egypt?")["retrieved_ids"] == ["policy-shipping"]


@pytest.mark.parametrize(
    ("spec", "message"),
    [
        ("no_colon", "expected 'module:function'"),
        ("not_a_real_module_xyz:f", "could not import"),
        ("examples.support_bot:missing", "has no attribute"),
        ("examples.support_bot:POLICIES", "is not callable"),
    ],
)
def test_load_callable_errors(spec: str, message: str) -> None:
    with pytest.raises(TargetError, match=message):
        load_callable(spec)


# --- HTTP target against a local server ------------------------------------------------------


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        question = body["input"]
        if question == "boom":
            self.send_response(500)
            self.end_headers()
            return
        if question == "not-json":
            payload = b"<html>"
        else:
            payload = json.dumps(
                {
                    "output": f"answer to {question}",
                    "model": "m",
                    "usage": {"input_tokens": 5, "output_tokens": 7},
                    "metadata": {"auth": self.headers.get("Authorization")},
                }
            ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args: object) -> None:  # keep test output quiet
        pass


@pytest.fixture
def server_url() -> Iterator[str]:
    server = HTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}/chat"
    server.shutdown()


def test_http_target(server_url: str) -> None:
    target = HttpTarget(server_url, headers={"Authorization": "Bearer test"})
    r = target("hello")
    assert r.output == "answer to hello"
    assert (r.input_tokens, r.output_tokens) == (5, 7)
    assert r.metadata == {"auth": "Bearer test"}


def test_http_errors(server_url: str) -> None:
    target = HttpTarget(server_url)
    with pytest.raises(TargetError, match="HTTP 500"):
        target("boom")
    with pytest.raises(TargetError, match="not valid JSON"):
        target("not-json")


def test_http_unreachable_and_bad_url() -> None:
    with pytest.raises(TargetError, match="could not reach"):
        HttpTarget("http://127.0.0.1:9/x", timeout=1)("hi")
    with pytest.raises(TargetError, match="must start with http"):
        HttpTarget("ftp://example.com")
