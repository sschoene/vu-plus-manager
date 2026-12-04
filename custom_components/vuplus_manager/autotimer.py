"""Parse AutoTimer XML and expose a path-free subset of rule criteria."""

import hashlib
import json
import re
from typing import Any
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from .models import InvalidResponse

_TIME = re.compile(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]\Z")


def parse_xml(raw: bytes) -> Element:
    """Reject malformed XML, DTDs and external or internal entity declarations."""
    try:
        return fromstring(raw, forbid_dtd=True)
    except (ParseError, DefusedXmlException, ValueError) as err:
        raise InvalidResponse("Invalid AutoTimer XML") from err


def rule_structure(element: Element) -> dict[str, Any]:
    """Capture all rule fields for stale-state and field-preservation checks."""
    text = element.text or ""
    return {
        "attributes": dict(element.attrib),
        "text": text if len(element) == 0 or text.strip() else "",
        "children": [rule_structure(child) | {"tag": child.tag} for child in element],
    }


def rule_fingerprint(element: Element) -> str:
    """Hash the complete rule without publishing private fields."""
    return hashlib.sha256(json.dumps(rule_structure(element), sort_keys=True).encode()).hexdigest()


def rule_channel_references(rule: Element) -> list[tuple[str, str | None, str | None]]:
    """Extract receiver references for server-side name resolution only."""
    references = []
    for tag, kind in (("e2service", "service"), ("bouquet", "bouquet")):
        for element in rule.findall(tag):
            reference = element.findtext("e2servicereference")
            if not isinstance(reference, str) or not reference.strip():
                reference = element.text
            name = element.findtext("e2servicename")
            references.append((
                kind,
                reference.strip() if isinstance(reference, str) and reference.strip() else None,
                name.strip() if isinstance(name, str) and name.strip() else None,
            ))
    return references


def parse_rules(raw: bytes) -> tuple[str, list[Element]]:
    """Require a recognizable rule list with unique numeric rule identifiers."""
    root = parse_xml(raw)
    if root.tag != "autotimer" or not root.get("version"):
        raise InvalidResponse("AutoTimer rule API is unavailable")
    rules = root.findall("timer")
    ids = set()
    for rule in rules:
        ident = rule.get("id", "")
        if (
            not ident.isascii() or not ident.isdecimal() or ident in ids
            or not rule.get("name") or not rule.get("match")
            or rule.get("enabled") not in ("yes", "no")
        ):
            raise InvalidResponse("Invalid AutoTimer rule")
        ids.add(ident)
    return root.get("version", ""), rules


def public_rule(
    rule: Element,
    channel_names: dict[tuple[str, str], str] | None = None,
    unavailable_channels: set[tuple[str, str]] | None = None,
) -> dict[str, Any]:
    """Expose supported criteria while omitting destinations and raw service references."""
    safe_attributes = (
        "searchType", "searchCase", "from", "to", "offset", "maxduration",
        "avoidDuplicateDescription", "searchForDuplicateDescription", "counter",
    )
    start = rule.get("from")
    end = rule.get("to")
    if start is None and end is None:
        time_range = {"status": "none"}
    elif start is not None and end is not None and _TIME.fullmatch(start) and _TIME.fullmatch(end):
        time_range = {"status": "known", "start": start, "end": end}
    else:
        time_range = {"status": "unknown"}
    channel_names = channel_names or {}
    unavailable_channels = unavailable_channels or set()
    channel_filters = []
    for kind, reference, name in rule_channel_references(rule):
        if not name and reference:
            name = channel_names.get((kind, reference))
        if name:
            status = "resolved"
        elif reference is None:
            status = "missing_reference"
        elif (kind, reference) in unavailable_channels:
            status = "lookup_unavailable"
        else:
            status = "unresolved"
        channel_filters.append({
            "kind": kind,
            "status": status,
            "name": name,
        })
    return {
        "id": rule.get("id"),
        "name": rule.get("name"),
        "match": rule.get("match"),
        "enabled": rule.get("enabled") == "yes",
        "criteria": {
            key: rule.get(key)
            for key in safe_attributes
            if key in rule.attrib and key not in ("from", "to")
        },
        "time_range": time_range,
        "channel_filters": channel_filters,
        "filters": [
            {"kind": child.tag, "field": child.get("where", ""), "value": child.text or ""}
            for child in rule if child.tag in ("include", "exclude")
        ],
        "service_count": len(rule.findall("e2service")),
        "bouquet_count": len(rule.findall("bouquet")),
        "has_other_settings": (
            bool(set(rule.attrib) - {"id", "name", "match", "enabled", *safe_attributes})
            or any(child.tag not in ("include", "exclude", "e2service", "bouquet") for child in rule)
        ),
    }
