#!/usr/bin/env python3
"""User-operated isolated OpenWebif timer-edit probe."""

import base64
from datetime import datetime
from getpass import getpass
import json
import secrets
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


DESCRIPTION = "VU-MANAGER-DESCRIPTION-TEST"
PRESERVED_FIELDS = (
    "serviceref", "begin", "end", "description", "disabled", "state",
    "repeated", "justplay", "cancelled", "eit", "afterevent", "tags",
    "dirname", "vpsplugin_enabled", "vpsplugin_overwrite", "vpsplugin_time",
    "autoadjust", "always_zap", "dontsave", "allow_duplicate", "asrefs", "filename",
)


class ProbeError(Exception):
    """A check failed; the operator must inspect the receiver."""


class NoRedirect(HTTPRedirectHandler):
    """Do not forward credentials or write requests to another endpoint."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class Receiver:
    """Minimal local OpenWebif client for the isolated probe."""

    def __init__(self, base_url, username, password):
        try:
            parts = urlsplit(base_url)
            host = parts.hostname
            _ = parts.port
        except ValueError as error:
            raise ProbeError("Invalid receiver URL.") from error
        if (
            parts.scheme not in ("http", "https") or not host
            or parts.username is not None or parts.password is not None
            or parts.path not in ("", "/") or parts.query or parts.fragment
        ):
            raise ProbeError("Invalid receiver URL; use only http(s)://host[:port].")
        self.base_url = urlunsplit((parts.scheme, parts.netloc, "", "", ""))
        self.opener = build_opener(NoRedirect())
        self.authorization = None
        if username:
            encoded = base64.b64encode(f"{username}:{password}".encode()).decode("ascii")
            self.authorization = f"Basic {encoded}"

    def request(self, path, params=None):
        url = self.base_url + path
        if params:
            url += "?" + urlencode(params)
        request = Request(url)
        if self.authorization:
            request.add_header("Authorization", self.authorization)
        try:
            with self.opener.open(request, timeout=15) as response:
                body = json.load(response)
        except HTTPError as error:
            raise ProbeError(f"Receiver returned HTTP {error.code}.") from error
        except (URLError, TimeoutError, OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ProbeError("Receiver unreachable or response invalid.") from error
        if not isinstance(body, dict):
            raise ProbeError("Receiver response is not a JSON object.")
        return body

    def timers(self):
        timers = self.request("/api/timerlist").get("timers")
        if not isinstance(timers, list) or not all(isinstance(item, dict) for item in timers):
            raise ProbeError("The timer list is invalid.")
        return timers

    def write(self, path, params):
        result = self.request(path, params)
        if result.get("result") is not True:
            raise ProbeError("Receiver did not explicitly confirm the action.")


def timer_key(item):
    """Read the receiver's mutation identity without accepting malformed values."""
    service = item.get("serviceref")
    try:
        raw_begin, raw_end = item["begin"], item["end"]
        if any(isinstance(value, bool) or not isinstance(value, (int, str)) for value in (raw_begin, raw_end)):
            raise ValueError
        begin, end = int(raw_begin), int(raw_end)
    except (KeyError, TypeError, ValueError):
        raise ProbeError("A timer has an invalid identity.") from None
    if not isinstance(service, str) or not service.rstrip(":") or end <= begin:
        raise ProbeError("A timer has an invalid identity.")
    return service.rstrip(":"), begin, end


def find_unique(timers, key, name):
    matches = [item for item in timers if timer_key(item) == key]
    if len(matches) != 1 or matches[0].get("name") != name:
        raise ProbeError("The test timer is not uniquely identified by service, times and name.")
    return matches[0]


def verify_profile(timer):
    expected = {
        "description": DESCRIPTION, "disabled": 0, "state": 0, "repeated": 0,
        "justplay": 0, "cancelled": False, "afterevent": 3, "tags": "",
        "dirname": "None", "vpsplugin_enabled": False, "vpsplugin_overwrite": False,
        "vpsplugin_time": -1, "autoadjust": 0, "always_zap": -1,
        "dontsave": 0, "allow_duplicate": 1, "asrefs": "", "filename": None,
    }
    if any(field not in timer or timer[field] != value for field, value in expected.items()):
        raise ProbeError("The test timer does not match the required initial profile.")
    if not isinstance(timer.get("eit"), int) or isinstance(timer["eit"], bool) or timer["eit"] < 0:
        raise ProbeError("The test timer's EPG event ID is invalid.")


def confirm(message, word):
    if input(f"{message} (enter {word}): ").strip() != word:
        raise ProbeError("Cancelled by the user.")


def run(receiver, service, now=None):
    """Create, edit and remove only the explicitly confirmed isolated test."""
    now = int(time.time()) if now is None else now
    if not service or len(service) > 512 or not service.strip(": "):
        raise ProbeError("Invalid service reference.")
    begin = ((now + 7 * 86400) // 60 + 1) * 60
    end = begin + 300
    key = (service.rstrip(":"), begin, end)
    name = "VU-MANAGER-TEST-" + secrets.token_hex(4).upper()
    edited = name + "-EDITED"
    timers = receiver.timers()
    for timer in timers:
        other = timer_key(timer)
        if other[0] == key[0] and (
            timer.get("repeated") not in (0, False) or begin < other[2] and end > other[1]
        ):
            raise ProbeError("An existing timer on this service may conflict.")
    print(f"Test timer: {name}; {datetime.fromtimestamp(begin):%Y-%m-%d %H:%M} - {datetime.fromtimestamp(end):%H:%M} (this computer's local time).")
    confirm("Create a new enabled test timer", "CREATE")
    try:
        receiver.write("/api/timeradd", {
            "sRef": service, "begin": begin, "end": end, "name": name,
            "description": DESCRIPTION, "disabled": 0, "justplay": 0, "afterevent": 3, "repeated": 0,
        })
        before = find_unique(receiver.timers(), key, name)
        verify_profile(before)
        confirm("Rename this test timer", "RENAME")
        fresh = find_unique(receiver.timers(), key, name)
        verify_profile(fresh)
        if any(fresh[field] != before[field] for field in PRESERVED_FIELDS):
            raise ProbeError("The test timer changed before editing.")
        receiver.write("/api/timerchange", {
            "sRef": service, "begin": begin, "end": end,
            "channelOld": service, "beginOld": begin, "endOld": end,
            "name": edited, "description": DESCRIPTION, "disabled": 0, "justplay": 0,
            "afterevent": 3, "repeated": 0, "vpsplugin_enabled": 0,
            "vpsplugin_overwrite": 0, "vpsplugin_time": -1,
        })
        after = find_unique(receiver.timers(), key, edited)
        changed = [field for field in PRESERVED_FIELDS if field not in after or after[field] != before[field]]
        if changed:
            raise ProbeError("Unexpectedly changed fields: " + ", ".join(changed))
        print("Rename confirmed; checked properties are unchanged.")
        confirm("Delete only this test timer", "DELETE")
        current = find_unique(receiver.timers(), key, edited)
        if any(field not in current or current[field] != after[field] for field in PRESERVED_FIELDS):
            raise ProbeError("The test timer changed before deletion.")
        receiver.write("/api/timerdelete", {"sRef": service, "begin": begin, "end": end})
        if any(timer_key(item) == key for item in receiver.timers()):
            raise ProbeError("Deletion could not be verified unambiguously.")
        print("Test timer deleted and verified.")
    except (ProbeError, EOFError, KeyboardInterrupt):
        print(f"Stop: inspect test timer {name} or {edited} in OpenWebif; do not retry blindly.", file=sys.stderr)
        raise


def main():
    print("Only a new isolated test timer will be used. Existing timers are not intentionally changed.")
    base_url = input("Receiver URL (http(s)://host[:port]): ").strip()
    username = input("Username (leave empty if authentication is disabled): ").strip()
    password = getpass("Password: ") if username else ""
    receiver = Receiver(base_url, username, password)
    if username and receiver.base_url.startswith("http://"):
        print("Warning: Basic authentication over HTTP is unencrypted.")
    service = input("Service reference from OpenWebif: ").strip()
    run(receiver, service)


if __name__ == "__main__":
    try:
        main()
    except (ProbeError, EOFError, KeyboardInterrupt) as error:
        print(f"Test stopped: {error}", file=sys.stderr)
        sys.exit(1)
