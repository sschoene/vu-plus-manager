"""Tests for the user-operated isolated timer probe."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import Thread
from urllib.parse import parse_qs, urlsplit

import pytest

from scripts import active_timer_probe as probe


class FakeReceiver:
    def __init__(self, *, mutate_description=False, reject_edit=False):
        self.items = []
        self.writes = []
        self.mutate_description = mutate_description
        self.reject_edit = reject_edit

    def timers(self):
        return [item.copy() for item in self.items]

    def write(self, path, params):
        self.writes.append(path)
        if path == "/api/timeradd":
            self.items.append({
                "serviceref": params["sRef"], "begin": params["begin"], "end": params["end"],
                "name": params["name"], "description": params["description"], "disabled": 0,
                "state": 0, "repeated": 0, "justplay": 0, "cancelled": False, "eit": 42,
                "afterevent": 3, "tags": "", "dirname": "None", "vpsplugin_enabled": False,
                "vpsplugin_overwrite": False, "vpsplugin_time": -1, "autoadjust": 0,
                "always_zap": -1, "dontsave": 0, "allow_duplicate": 1, "asrefs": "", "filename": None,
            })
        elif path == "/api/timerchange":
            self.items[0]["name"] = params["name"]
            if self.mutate_description:
                self.items[0]["description"] = ""
            if self.reject_edit:
                raise probe.ProbeError("Receiver rejected edit")
        elif path == "/api/timerdelete":
            self.items.clear()


def test_probe_creates_verifies_and_deletes_only_after_confirmations(monkeypatch):
    receiver = FakeReceiver()
    confirmations = iter(("CREATE", "RENAME", "DELETE"))
    monkeypatch.setattr("builtins.input", lambda _prompt: next(confirmations))
    probe.run(receiver, "service:", now=2_000_000_000)
    assert receiver.writes == ["/api/timeradd", "/api/timerchange", "/api/timerdelete"]
    assert receiver.items == []


@pytest.mark.enable_socket
def test_probe_runs_through_local_http_stub(monkeypatch):
    receiver = FakeReceiver()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            parsed = urlsplit(self.path)
            if parsed.path == "/api/timerlist":
                result = {"timers": receiver.timers()}
            else:
                params = {key: values[0] for key, values in parse_qs(parsed.query).items()}
                receiver.write(parsed.path, params)
                result = {"result": True, "message": "OK"}
            body = json.dumps(result).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, _format, *_args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever)
    thread.start()
    try:
        confirmations = iter(("CREATE", "RENAME", "DELETE"))
        monkeypatch.setattr("builtins.input", lambda _prompt: next(confirmations))
        client = probe.Receiver(f"http://127.0.0.1:{server.server_port}", "", "")
        probe.run(client, "service:", now=2_000_000_000)
        assert receiver.writes == ["/api/timeradd", "/api/timerchange", "/api/timerdelete"]
        assert receiver.items == []
    finally:
        server.shutdown()
        thread.join()
        server.server_close()


@pytest.mark.parametrize("reason", ["changed", "rejected"])
def test_probe_does_not_delete_or_retry_after_uncertain_edit(monkeypatch, reason):
    receiver = FakeReceiver(mutate_description=reason == "changed", reject_edit=reason == "rejected")
    confirmations = iter(("CREATE", "RENAME"))
    monkeypatch.setattr("builtins.input", lambda _prompt: next(confirmations))
    with pytest.raises(probe.ProbeError):
        probe.run(receiver, "service:", now=2_000_000_000)
    assert receiver.writes == ["/api/timeradd", "/api/timerchange"]
    assert len(receiver.items) == 1


def test_probe_stops_before_writing_if_timer_might_conflict(monkeypatch):
    receiver = FakeReceiver()
    receiver.items.append({"serviceref": "service:", "begin": 2_000_000_000,
                           "end": 2_000_000_100, "repeated": 1})
    monkeypatch.setattr("builtins.input", lambda _prompt: pytest.fail("Must not ask to write"))
    with pytest.raises(probe.ProbeError, match="conflict"):
        probe.run(receiver, "service:", now=2_000_000_000)
    assert receiver.writes == []


@pytest.mark.parametrize("url", ["http://user:pass@receiver", "http://receiver/path", "http://[bad", "file:///etc"])
def test_probe_rejects_unsafe_urls(url):
    with pytest.raises(probe.ProbeError):
        probe.Receiver(url, "", "")
