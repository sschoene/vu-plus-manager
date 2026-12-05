"""Authenticated AutoTimer discovery and guarded rule management."""

import asyncio
from copy import deepcopy
import hashlib
import hmac
from typing import Any
from xml.etree.ElementTree import Element

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant

from .autotimer import parse_rules, parse_xml, public_rule, rule_channel_references, rule_fingerprint
from .client import OpenWebifError
from .const import (
    CONF_ACCEPT_AUTOTIMER_VPS_RISK,
    CONF_ENABLE_AUTOTIMER_ACTIVATION,
    CONF_ENABLE_AUTOTIMER_MANAGEMENT,
    CONF_INCLUDE_RADIO,
    DOMAIN,
)
from .coordinator import VuPlusCoordinator
from .epg import NamedReference
from .models import InvalidResponse
from .websocket_auth import can_control_receiver, require_receiver_control

_MAX_SERVICE_BOUQUETS = 32
_SERVICE_LOOKUP_CONCURRENCY = 4
_SERVICE_LOOKUP_TIMEOUT = 10
_RULE_ATTRIBUTES = {
    "id", "name", "match", "enabled", "from", "to", "after", "before",
    "maxduration", "location", "offset", "lastBegin", "counter", "left",
    "lastActivation", "counterFormat", "avoidDuplicateDescription",
    "searchForDuplicateDescription", "justplay", "setEndtime", "justremind",
    "zapbeforerecord", "allow_duplicate", "autoadjust", "avoidDuplicateMovies",
    "searchType", "searchCase", "overrideAlternatives", "vps_enabled",
    "vps_overwrite", "series_labeling",
}
_CHILD_ATTRIBUTES = {
    "e2service": set(), "e2servicereference": set(), "e2servicename": set(),
    "bouquet": set(), "serviceref": set(), "afterevent": {"from", "to"},
    "include": {"where"}, "exclude": {"where"}, "e2tags": set(), "tag": set(),
}


def _supported_profile(rule: Element) -> bool:
    """Reject fields outside the inspected API's known XML representation."""
    if set(rule.attrib) - _RULE_ATTRIBUTES:
        return False
    for child in rule:
        if child.tag not in _CHILD_ATTRIBUTES or set(child.attrib) - _CHILD_ATTRIBUTES[child.tag]:
            return False
        if child.tag in ("include", "exclude") and child.get("where") not in (
            "title", "shortdescription", "description", "dayofweek",
        ):
            return False
        if child.tag == "afterevent" and child.text not in ("none", "standby", "shutdown", "auto"):
            return False
        if child.tag == "e2service":
            if any(
                nested.tag not in ("e2servicereference", "e2servicename")
                or nested.attrib or len(nested)
                for nested in child
            ):
                return False
        elif len(child):
            return False
    return True


def _supported_document(root: Element) -> bool:
    """Writes serialize the whole configuration, not just the selected rule."""
    return (
        not (set(root.attrib) - {"version"})
        and len(root.findall("defaults")) == 1
        and all(child.tag in ("timer", "defaults") and _supported_profile(child) for child in root)
    )


async def _api_versions(coordinator: VuPlusCoordinator) -> dict[str, str | None]:
    settings = parse_xml(await coordinator.client.async_autotimer_request("/autotimer/get"))
    if settings.tag != "e2settings":
        raise InvalidResponse("Invalid AutoTimer settings")
    return {
        entry.findtext("e2settingname"): entry.findtext("e2settingvalue")
        for entry in settings.findall("e2setting")
        if entry.findtext("e2settingname") in ("version", "api_version")
    }


def _options_allow(coordinator: VuPlusCoordinator, option: str) -> bool:
    options = coordinator.config_entry.options
    return options.get(CONF_ACCEPT_AUTOTIMER_VPS_RISK) is True and options.get(option) is True


def _token(coordinator: VuPlusCoordinator, fingerprint: str) -> str:
    """Bind the full rule state to this integration instance."""
    return hmac.new(coordinator.timer_action_secret, fingerprint.encode(), hashlib.sha256).hexdigest()


async def _channel_names(
    coordinator: VuPlusCoordinator, rules: list[Element]
) -> tuple[dict[tuple[str, str], str], set[tuple[str, str]]]:
    """Resolve only exact receiver references and keep lookup failures non-fatal."""
    references = [
        (kind, reference)
        for rule in rules
        for kind, reference, name in rule_channel_references(rule)
        if reference and not name
    ]
    if not references:
        return {}, set()

    async def get_bouquets(kind: str) -> tuple[list[NamedReference], bool]:
        try:
            return await coordinator.client.async_get_bouquets(kind), True
        except OpenWebifError:
            return [], False

    include_radio = coordinator.config_entry.options.get(CONF_INCLUDE_RADIO, True) is True
    kinds = ("tv", "radio") if include_radio else ("tv",)
    bouquets_by_kind = await asyncio.gather(*(get_bouquets(kind) for kind in kinds))
    names: dict[tuple[str, str], set[str]] = {}
    bouquet_lists = [bouquets for bouquets, _ in bouquets_by_kind]
    bouquet_lookup_incomplete = not all(available for _, available in bouquets_by_kind)
    for bouquets in bouquet_lists:
        for bouquet in bouquets:
            if ("bouquet", bouquet["ref"]) in references:
                names.setdefault(("bouquet", bouquet["ref"]), set()).add(bouquet["name"])

    unavailable = {
        reference
        for reference in references
        if reference[0] == "bouquet" and bouquet_lookup_incomplete and reference not in names
    }

    if any(kind == "service" for kind, _ in references):
        bouquets = {
            bouquet["ref"]: bouquet
            for bouquet_list in bouquet_lists
            for bouquet in bouquet_list
        }
        service_references = {reference for kind, reference in references if kind == "service"}
        service_lists: list[tuple[dict[str, Any], ...] | None] = []
        if bouquets and len(bouquets) <= _MAX_SERVICE_BOUQUETS:
            semaphore = asyncio.Semaphore(_SERVICE_LOOKUP_CONCURRENCY)

            async def get_services(reference: str) -> tuple[dict[str, Any], ...] | None:
                async with semaphore:
                    try:
                        return await coordinator.client.async_get_services(reference)
                    except OpenWebifError:
                        return None

            try:
                service_lists = await asyncio.wait_for(
                    asyncio.gather(*(get_services(reference) for reference in bouquets)),
                    timeout=_SERVICE_LOOKUP_TIMEOUT,
                )
            except asyncio.TimeoutError:
                service_lists = []
            for services in service_lists:
                if services is None:
                    continue
                for service in services:
                    reference = service.get("servicereference")
                    name = service.get("servicename")
                    if isinstance(reference, str) and reference in service_references and isinstance(name, str) and name.strip():
                        names.setdefault(("service", reference), set()).add(name.strip())
        lookup_incomplete = (
            not bouquets
            or len(bouquets) > _MAX_SERVICE_BOUQUETS
            or bouquet_lookup_incomplete
            or len(service_lists) != len(bouquets)
            or any(services is None for services in service_lists)
        )
        if lookup_incomplete:
            unavailable.update(
                ("service", reference)
                for reference in service_references
                if ("service", reference) not in names
            )

    return (
        {
            reference: next(iter(candidates))
            for reference, candidates in names.items()
            if len(candidates) == 1
        },
        unavailable,
    )


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/autotimer/list",
    vol.Required("entry_id"): str,
})
@websocket_api.async_response
async def websocket_autotimer_list(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Discover the installed API and expose rules without private destinations."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    try:
        raw = await coordinator.client.async_autotimer_request()
        version, rules = parse_rules(raw)
        root = parse_xml(raw)
        defaults = root.find("defaults")
        versions = await _api_versions(coordinator)
    except (OpenWebifError, InvalidResponse):
        coordinator.autotimer_supported = False
        connection.send_error(msg["id"], "autotimer_unavailable", "Could not read the AutoTimer API.")
        return
    coordinator.autotimer_supported = True
    can_control = can_control_receiver(connection)
    compatible = version == "7" and versions.get("api_version") == "1.3" and _supported_document(root)
    ready = can_control and compatible and not coordinator.autotimer_uncertain
    can_manage = ready and _options_allow(coordinator, CONF_ENABLE_AUTOTIMER_MANAGEMENT)
    can_activate = ready and _options_allow(coordinator, CONF_ENABLE_AUTOTIMER_ACTIVATION)
    result = []
    channel_names, unavailable_channels = await _channel_names(coordinator, rules)
    for rule in rules:
        item = public_rule(rule, channel_names, unavailable_channels)
        enabled = rule.get("enabled") == "yes"
        supported = _supported_profile(rule)
        item["edit_available"] = supported and (can_activate if enabled else can_manage)
        item["toggle_available"] = supported and can_activate and not any(
            "%" in (rule.get(field) or "") for field in ("name", "match")
        )
        item["delete_available"] = can_manage and not enabled
        if item["edit_available"] or item["toggle_available"] or item["delete_available"]:
            item["token"] = _token(coordinator, rule_fingerprint(rule))
        result.append(item)
    connection.send_result(msg["id"], {
        "rules": result, "config_version": version, "api_version": versions.get("api_version"),
        "plugin_version": versions.get("version"), "management_available": can_manage,
        "uncertain": coordinator.autotimer_uncertain, "activation_available": can_activate,
        "active_create_available": can_activate and defaults is not None and _supported_profile(defaults),
        "risk_acknowledged": coordinator.config_entry.options.get(CONF_ACCEPT_AUTOTIMER_VPS_RISK) is True,
        "compatible": compatible,
    })


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/autotimer/manage",
    vol.Required("entry_id"): str,
    vol.Required("action"): vol.In(("create", "edit", "delete", "toggle")),
    vol.Optional("token"): vol.All(str, vol.Match(r"^[0-9a-f]{64}$")),
    vol.Optional("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=200)),
    vol.Optional("match"): vol.All(str, vol.Strip, vol.Length(min=1, max=200)),
    vol.Optional("enabled"): bool,
    vol.Required("confirm"): vol.All(bool, vol.In((True,))),
})
@require_receiver_control
@websocket_api.async_response
async def websocket_autotimer_manage(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Apply one explicitly authorized change and verify all visible rule state."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    action = msg["action"]
    if action != "create" and "enabled" in msg:
        connection.send_error(msg["id"], "invalid_rule", "Enabled is only accepted for rule creation.")
        return
    if action in ("create", "edit") and (
        not msg.get("name") or not msg.get("match")
        or any(not msg[field].isascii() or not msg[field].isprintable() or "%" in msg[field] for field in ("name", "match"))
    ):
        connection.send_error(msg["id"], "invalid_rule", "Use printable ASCII name and match text without percent signs.")
        return
    async with coordinator.autotimer_lock:
        if coordinator.config_entry.options.get(CONF_ACCEPT_AUTOTIMER_VPS_RISK) is not True:
            connection.send_error(msg["id"], "autotimer_unavailable", "AutoTimer VPS risk has not been accepted.")
            return
        if coordinator.autotimer_uncertain:
            connection.send_error(msg["id"], "autotimer_uncertain", "Check AutoTimer rules on the receiver before retrying.")
            return
        try:
            raw = await coordinator.client.async_autotimer_request()
            version, rules = parse_rules(raw)
            versions = await _api_versions(coordinator)
            root = parse_xml(raw)
            defaults = root.find("defaults")
        except (OpenWebifError, InvalidResponse):
            connection.send_error(msg["id"], "autotimer_check_failed", "Could not read current AutoTimer rules.")
            return
        if version != "7" or versions.get("api_version") != "1.3" or defaults is None or not _supported_document(root):
            connection.send_error(msg["id"], "autotimer_unavailable", "This AutoTimer API profile is not supported.")
            return
        before = {rule.get("id"): rule_fingerprint(rule) for rule in rules}
        before_defaults = rule_fingerprint(defaults)
        params = {}
        if action != "create":
            matches = [rule for rule in rules if hmac.compare_digest(
                _token(coordinator, before[rule.get("id")]), msg.get("token", "")
            )]
            if len(matches) != 1:
                connection.send_error(msg["id"], "autotimer_changed", "The rule changed or no longer exists.")
                return
            rule = matches[0]
            if action == "delete" and rule.get("enabled") != "no":
                connection.send_error(msg["id"], "autotimer_changed", "Only disabled rules can be deleted.")
                return
            if action in ("edit", "toggle") and (
                not _supported_profile(rule)
                or (action == "toggle" and any("%" in (rule.get(field) or "") for field in ("name", "match")))
            ):
                connection.send_error(msg["id"], "autotimer_changed", "This rule cannot be safely changed through the API.")
                return
            params["id"] = rule.get("id", "")
            expected = deepcopy(rule)
            if action == "edit":
                expected.set("name", msg["name"])
                expected.set("match", msg["match"])
            elif action == "toggle":
                expected.set("enabled", "no" if rule.get("enabled") == "yes" else "yes")
                params["enabled"] = "0" if rule.get("enabled") == "yes" else "1"
            expected_map = dict(before)
            if action == "delete":
                del expected_map[params["id"]]
            else:
                expected_map[params["id"]] = rule_fingerprint(expected)
        required_option = (
            CONF_ENABLE_AUTOTIMER_ACTIVATION
            if action == "toggle" or (action == "create" and msg.get("enabled", False))
            or (action == "edit" and rule.get("enabled") == "yes")
            else CONF_ENABLE_AUTOTIMER_MANAGEMENT
        )
        if not _options_allow(coordinator, required_option):
            connection.send_error(msg["id"], "autotimer_unavailable", "The required AutoTimer option is not enabled.")
            return
        if action == "create":
            if any(rule.get("name") == msg["name"] or rule.get("match") == msg["match"] for rule in rules):
                connection.send_error(msg["id"], "autotimer_exists", "A rule with this name or match already exists.")
                return
            params.update(name=msg["name"], match=msg["match"], enabled="1" if msg.get("enabled", False) else "0")
        elif action == "edit":
            params.update(name=msg["name"], match=msg["match"])
        if not _options_allow(coordinator, required_option):
            connection.send_error(msg["id"], "autotimer_unavailable", "The required AutoTimer option is not enabled.")
            return
        coordinator.autotimer_uncertain = True
        try:
            await coordinator.client.async_write_autotimer("remove" if action == "delete" else "edit", params)
            after_raw = await coordinator.client.async_autotimer_request()
            after_version, after_rules = parse_rules(after_raw)
            after_root = parse_xml(after_raw)
        except (OpenWebifError, InvalidResponse):
            connection.send_error(msg["id"], "autotimer_uncertain", "The rule may have changed. Check the receiver before retrying.")
            return
        after = {rule.get("id"): rule_fingerprint(rule) for rule in after_rules}
        after_defaults = after_root.find("defaults")
        defaults_verified = (
            after_version == version and _supported_document(after_root)
            and after_defaults is not None and rule_fingerprint(after_defaults) == before_defaults
        )
        if action == "create":
            added = [rule for rule in after_rules if rule.get("id") not in before]
            verified = (
                len(added) == 1 and added[0].get("enabled") == ("yes" if msg.get("enabled", False) else "no")
                and added[0].get("name") == msg["name"] and added[0].get("match") == msg["match"]
                and {ident: fingerprint for ident, fingerprint in after.items() if ident in before} == before
            )
        else:
            verified = after == expected_map
        if not verified or not defaults_verified:
            connection.send_error(msg["id"], "autotimer_uncertain", "Unexpected rule state. Check the receiver before retrying.")
            return
        coordinator.autotimer_uncertain = False
        connection.send_result(msg["id"], {"outcome": action})
