"""Authenticated AutoTimer discovery and guarded disabled-rule management."""

from copy import deepcopy
import hashlib
import hmac
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant

from .autotimer import parse_rules, parse_xml, public_rule, rule_fingerprint
from .client import OpenWebifError
from .const import CONF_ENABLE_AUTOTIMER_MANAGEMENT, DOMAIN
from .coordinator import VuPlusCoordinator
from .models import InvalidResponse


def _token(coordinator: VuPlusCoordinator, fingerprint: str) -> str:
    """Bind the full rule state to this integration instance."""
    return hmac.new(coordinator.timer_action_secret, fingerprint.encode(), hashlib.sha256).hexdigest()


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
    for rule in rules:
        item = public_rule(rule)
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
