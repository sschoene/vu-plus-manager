"""Parse AutoTimer XML and expose a path-free subset of rule criteria."""

import hashlib
import json
from typing import Any
from xml.etree.ElementTree import Element, ParseError

from defusedxml.common import DefusedXmlException
from defusedxml.ElementTree import fromstring

from .models import InvalidResponse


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


def public_rule(rule: Element) -> dict[str, Any]:
    """Expose supported criteria while omitting destinations and raw service references."""
    safe_attributes = (
        "searchType", "searchCase", "from", "to", "offset", "maxduration",
        "avoidDuplicateDescription", "searchForDuplicateDescription", "counter",
    )
    return {
        "id": rule.get("id"),
        "name": rule.get("name"),
        "match": rule.get("match"),
        "enabled": rule.get("enabled") == "yes",
        "criteria": {key: rule.get(key) for key in safe_attributes if key in rule.attrib},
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
