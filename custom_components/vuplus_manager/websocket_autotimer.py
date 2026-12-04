"""Authenticated AutoTimer discovery and guarded disabled-rule management."""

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
from .const import CONF_ENABLE_AUTOTIMER_MANAGEMENT, CONF_INCLUDE_RADIO, DOMAIN
from .coordinator import VuPlusCoordinator
from .epg import NamedReference
from .models import InvalidResponse

_MAX_SERVICE_BOUQUETS = 32
_SERVICE_LOOKUP_CONCURRENCY = 4
_SERVICE_LOOKUP_TIMEOUT = 10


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
        version, rules = parse_rules(await coordinator.client.async_autotimer_request())
        settings = parse_xml(await coordinator.client.async_autotimer_request("/autotimer/get"))
        if settings.tag != "e2settings":
            raise InvalidResponse("Invalid AutoTimer settings")
        versions = {
            entry.findtext("e2settingname"): entry.findtext("e2settingvalue")
            for entry in settings.findall("e2setting")
            if entry.findtext("e2settingname") in ("version", "api_version")
        }
    except (OpenWebifError, InvalidResponse):
        coordinator.autotimer_supported = False
        connection.send_error(msg["id"], "autotimer_unavailable", "Could not read the AutoTimer API.")
        return
    coordinator.autotimer_supported = True
    can_manage = (
        coordinator.config_entry.options.get(CONF_ENABLE_AUTOTIMER_MANAGEMENT) is True
        and connection.user is not None and connection.user.is_admin
        and not coordinator.autotimer_uncertain
    )
    result = []
    channel_names, unavailable_channels = await _channel_names(coordinator, rules)
    for rule in rules:
        item = public_rule(rule, channel_names, unavailable_channels)
        if can_manage and rule.get("enabled") == "no":
            item["token"] = _token(coordinator, rule_fingerprint(rule))
        result.append(item)
    connection.send_result(msg["id"], {
        "rules": result, "config_version": version, "api_version": versions.get("api_version"),
        "plugin_version": versions.get("version"), "management_available": can_manage,
        "uncertain": coordinator.autotimer_uncertain, "activation_available": False,
    })


@websocket_api.websocket_command({
    vol.Required("type"): f"{DOMAIN}/autotimer/manage",
    vol.Required("entry_id"): str,
    vol.Required("action"): vol.In(("create", "edit", "delete")),
    vol.Optional("token"): vol.All(str, vol.Match(r"^[0-9a-f]{64}$")),
    vol.Optional("name"): vol.All(str, vol.Strip, vol.Length(min=1, max=200)),
    vol.Optional("match"): vol.All(str, vol.Strip, vol.Length(min=1, max=200)),
    vol.Required("confirm"): vol.All(bool, vol.In((True,))),
})
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_autotimer_manage(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Create, edit or remove a disabled rule and verify all resulting rule state."""
    coordinator: VuPlusCoordinator | None = hass.data.get(DOMAIN, {}).get(msg["entry_id"])
    if coordinator is None:
        connection.send_error(msg["id"], "not_found", "The integration is not loaded.")
        return
    action = msg["action"]
    if action != "delete" and (
        not msg.get("name") or not msg.get("match")
        or any(not msg[field].isascii() or not msg[field].isprintable() or "%" in msg[field] for field in ("name", "match"))
    ):
        connection.send_error(msg["id"], "invalid_rule", "Use printable ASCII name and match text without percent signs.")
        return
    async with coordinator.autotimer_lock:
        if coordinator.config_entry.options.get(CONF_ENABLE_AUTOTIMER_MANAGEMENT) is not True:
            connection.send_error(msg["id"], "autotimer_unavailable", "AutoTimer management is not enabled.")
            return
        if coordinator.autotimer_uncertain:
            connection.send_error(msg["id"], "autotimer_uncertain", "Check AutoTimer rules on the receiver before retrying.")
            return
        try:
            _, rules = parse_rules(await coordinator.client.async_autotimer_request())
        except (OpenWebifError, InvalidResponse):
            connection.send_error(msg["id"], "autotimer_check_failed", "Could not read current AutoTimer rules.")
            return
        before = {rule.get("id"): rule_fingerprint(rule) for rule in rules}
        params = {}
        if action != "create":
            matches = [rule for rule in rules if hmac.compare_digest(
                _token(coordinator, before[rule.get("id")]), msg.get("token", "")
            )]
            if len(matches) != 1 or matches[0].get("enabled") != "no":
                connection.send_error(msg["id"], "autotimer_changed", "The rule changed or is not disabled.")
                return
            rule = matches[0]
            if action == "edit" and public_rule(rule)["has_other_settings"]:
                connection.send_error(msg["id"], "autotimer_changed", "Edit rules with additional settings on the receiver.")
                return
            params["id"] = rule.get("id", "")
            expected = deepcopy(rule)
            if action == "edit":
                expected.set("name", msg["name"])
                expected.set("match", msg["match"])
            expected_map = dict(before)
            if action == "delete":
                del expected_map[params["id"]]
            else:
                expected_map[params["id"]] = rule_fingerprint(expected)
        if action != "delete":
            if action == "create" and any(rule.get("name") == msg["name"] or rule.get("match") == msg["match"] for rule in rules):
                connection.send_error(msg["id"], "autotimer_exists", "A rule with this name or match already exists.")
                return
            params.update(name=msg["name"], match=msg["match"], enabled="0")
        if coordinator.config_entry.options.get(CONF_ENABLE_AUTOTIMER_MANAGEMENT) is not True:
            connection.send_error(msg["id"], "autotimer_unavailable", "AutoTimer management is not enabled.")
            return
        coordinator.autotimer_uncertain = True
        try:
            await coordinator.client.async_write_autotimer("remove" if action == "delete" else "edit", params)
            _, after_rules = parse_rules(await coordinator.client.async_autotimer_request())
        except (OpenWebifError, InvalidResponse):
            connection.send_error(msg["id"], "autotimer_uncertain", "The rule may have changed. Check the receiver before retrying.")
            return
        after = {rule.get("id"): rule_fingerprint(rule) for rule in after_rules}
        if action == "create":
            added = [rule for rule in after_rules if rule.get("id") not in before]
            verified = (
                len(added) == 1 and added[0].get("enabled") == "no"
                and added[0].get("name") == msg["name"] and added[0].get("match") == msg["match"]
                and {ident: fingerprint for ident, fingerprint in after.items() if ident in before} == before
            )
        else:
            verified = after == expected_map
        if not verified:
            connection.send_error(msg["id"], "autotimer_uncertain", "Unexpected rule state. Check the receiver before retrying.")
            return
        coordinator.autotimer_uncertain = False
        connection.send_result(msg["id"], {"outcome": action})
