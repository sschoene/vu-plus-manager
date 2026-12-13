"""Configure the receiver connection."""

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT, CONF_USERNAME
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import AuthenticationError, OpenWebifClient, OpenWebifError
from .const import (
    CONF_ACCEPT_AUTOTIMER_VPS_RISK,
    CONF_ENABLE_AUTOTIMER_ACTIVATION,
    CONF_ENABLE_AUTOTIMER_MANAGEMENT,
    CONF_ENABLE_EPG_TIMER_CREATE,
    CONF_ENABLE_TIMER_EDIT,
    CONF_ENABLE_TIMER_MANAGEMENT,
    CONF_ENABLE_TIMER_RESCHEDULE,
    CONF_ENABLE_RECORDING_DELETE,
    CONF_ENABLE_RECORDING_STOP_DELETE,
    CONF_ENABLE_RECORDING_STOP,
    CONF_ENABLE_INSTANT_RECORDING,
    CONF_ENABLE_RECORDING_PLAYBACK,
    CONF_ENABLE_RECEIVER_CONTROL,
    CONF_ENABLE_RECEIVER_POWER,
    CONF_INCLUDE_RADIO,
    CONF_ENABLE_TMDB,
    CONF_TMDB_TOKEN,
    CONF_SCHEME,
    DEFAULT_PORT,
    DOMAIN,
)

SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_SCHEME, default="http"): vol.In(("http", "https")),
        vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
        vol.Optional(CONF_USERNAME, default=""): str,
        vol.Optional(CONF_PASSWORD, default=""): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        ),
    }
)

AUTH_SCHEMA = vol.Schema(
    {
        vol.Optional(CONF_USERNAME, default=""): str,
        vol.Optional(CONF_PASSWORD, default=""): selector.TextSelector(
            selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
        ),
    }
)


class VuPlusConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Set up a single receiver."""

    VERSION = 1

    @staticmethod
    def async_get_options_flow(config_entry: config_entries.ConfigEntry) -> config_entries.OptionsFlow:
        """Provide per-receiver capability settings."""
        return VuPlusOptionsFlow()

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> config_entries.ConfigFlowResult:
        """Validate a receiver connection before creating a config entry."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            if (
                not host
                or any(char in host for char in "/@?#")
                or "://" in host
                or any(char.isspace() for char in host)
                or (user_input.get(CONF_PASSWORD) and not user_input.get(CONF_USERNAME))
            ):
                errors["base"] = "invalid_config"
            else:
                try:
                    client = OpenWebifClient(
                        async_get_clientsession(self.hass),
                        scheme=user_input[CONF_SCHEME],
                        host=host,
                        port=user_input[CONF_PORT],
                        username=user_input.get(CONF_USERNAME, ""),
                        password=user_input.get(CONF_PASSWORD, ""),
                    )
                    await client.async_get_snapshot()
                except AuthenticationError:
                    errors["base"] = "invalid_auth"
                except OpenWebifError:
                    errors["base"] = "cannot_connect"
                except ValueError:
                    errors["base"] = "invalid_config"
                else:
                    await self.async_set_unique_id(DOMAIN)
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=f"Vu+ ({host})", data={**user_input, CONF_HOST: host}
                    )
        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors)

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> config_entries.ConfigFlowResult:
        """Start reauthentication when the receiver rejects stored credentials."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Validate replacement credentials and reload the existing entry."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            if user_input.get(CONF_PASSWORD) and not user_input.get(CONF_USERNAME):
                errors["base"] = "invalid_config"
            else:
                client = OpenWebifClient(
                    async_get_clientsession(self.hass),
                    scheme=entry.data[CONF_SCHEME],
                    host=entry.data[CONF_HOST],
                    port=entry.data[CONF_PORT],
                    username=user_input.get(CONF_USERNAME, ""),
                    password=user_input.get(CONF_PASSWORD, ""),
                )
                try:
                    await client.async_get_snapshot()
                except AuthenticationError:
                    errors["base"] = "invalid_auth"
                except OpenWebifError:
                    errors["base"] = "cannot_connect"
                else:
                    return self.async_update_reload_and_abort(entry, data_updates=user_input)
        return self.async_show_form(step_id="reauth_confirm", data_schema=AUTH_SCHEMA, errors=errors)


class VuPlusOptionsFlow(config_entries.OptionsFlow):
    """Configure explicitly verified receiver capabilities."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> config_entries.ConfigFlowResult:
        """Enable EPG timer creation only after administrator confirmation."""
        errors: dict[str, str] = {}
        if user_input is not None:
            new_token = user_input.pop(CONF_TMDB_TOKEN, "").strip()
            remove_token = user_input.pop("remove_tmdb_token", False)
            token = "" if remove_token else new_token or self.config_entry.data.get(CONF_TMDB_TOKEN, "")
            if (new_token and (remove_token or len(new_token) > 2048 or any(
                not 33 <= ord(char) <= 126 for char in new_token
            ))) or (
                user_input.get(CONF_ENABLE_TMDB) and not token
            ):
                errors["base"] = "invalid_tmdb_config"
            else:
                data = dict(self.config_entry.data)
                if token:
                    data[CONF_TMDB_TOKEN] = token
                else:
                    data.pop(CONF_TMDB_TOKEN, None)
                if data != dict(self.config_entry.data):
                    self.hass.config_entries.async_update_entry(self.config_entry, data=data)
                return self.async_create_entry(title="", data=user_input)
        return self.async_show_form(
            step_id="init",
            errors=errors,
            data_schema=vol.Schema({
                vol.Required(
                    CONF_INCLUDE_RADIO,
                    default=self.config_entry.options.get(CONF_INCLUDE_RADIO, True),
                ): bool,
                vol.Required(
                    CONF_ENABLE_TMDB,
                    default=self.config_entry.options.get(CONF_ENABLE_TMDB, False),
                ): bool,
                vol.Optional(CONF_TMDB_TOKEN): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
                ),
                vol.Required("remove_tmdb_token", default=False): bool,
                vol.Required(
                    CONF_ENABLE_EPG_TIMER_CREATE,
                    default=self.config_entry.options.get(CONF_ENABLE_EPG_TIMER_CREATE, False),
                ): bool,
                vol.Required(
                    CONF_ENABLE_TIMER_MANAGEMENT,
                    default=self.config_entry.options.get(CONF_ENABLE_TIMER_MANAGEMENT, False),
                ): bool,
                vol.Required(
                    CONF_ENABLE_TIMER_EDIT,
                    default=self.config_entry.options.get(CONF_ENABLE_TIMER_EDIT, False),
                ): bool,
                vol.Required(
                    CONF_ENABLE_TIMER_RESCHEDULE,
                    default=self.config_entry.options.get(CONF_ENABLE_TIMER_RESCHEDULE, False),
                ): bool,
                vol.Required(
                    CONF_ENABLE_AUTOTIMER_MANAGEMENT,
                    default=self.config_entry.options.get(CONF_ENABLE_AUTOTIMER_MANAGEMENT, False),
                ): bool,
                vol.Required(
                    CONF_ENABLE_AUTOTIMER_ACTIVATION,
                    default=self.config_entry.options.get(CONF_ENABLE_AUTOTIMER_ACTIVATION, False),
                ): bool,
                vol.Required(
                    CONF_ACCEPT_AUTOTIMER_VPS_RISK,
                    default=self.config_entry.options.get(CONF_ACCEPT_AUTOTIMER_VPS_RISK, False),
                ): bool,
                vol.Required(
                    CONF_ENABLE_RECORDING_DELETE,
                    default=self.config_entry.options.get(CONF_ENABLE_RECORDING_DELETE, False),
                ): bool,
                vol.Required(
                    CONF_ENABLE_RECORDING_STOP_DELETE,
                    default=self.config_entry.options.get(CONF_ENABLE_RECORDING_STOP_DELETE, False),
                ): bool,
                vol.Required(
                    CONF_ENABLE_RECORDING_STOP,
                    default=self.config_entry.options.get(CONF_ENABLE_RECORDING_STOP, False),
                ): bool,
                vol.Required(
                    CONF_ENABLE_INSTANT_RECORDING,
                    default=self.config_entry.options.get(CONF_ENABLE_INSTANT_RECORDING, False),
                ): bool,
                vol.Required(
                    CONF_ENABLE_RECORDING_PLAYBACK,
                    default=self.config_entry.options.get(CONF_ENABLE_RECORDING_PLAYBACK, False),
                ): bool,
                vol.Required(
                    CONF_ENABLE_RECEIVER_CONTROL,
                    default=self.config_entry.options.get(CONF_ENABLE_RECEIVER_CONTROL, False),
                ): bool,
                vol.Required(
                    CONF_ENABLE_RECEIVER_POWER,
                    default=self.config_entry.options.get(CONF_ENABLE_RECEIVER_POWER, False),
                ): bool,
            }),
        )
