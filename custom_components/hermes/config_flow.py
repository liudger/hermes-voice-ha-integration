"""Configuration flow for the minimal Hermes Assist bridge."""

from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.const import CONF_TOKEN, CONF_URL
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

from .const import DOMAIN


class HermesConfigFlow(ConfigFlow, domain=DOMAIN):
    """Collect only the Hermes bridge URL and its dedicated shared secret."""

    VERSION = 1

    async def async_step_user(self, user_input: dict | None = None) -> FlowResult:
        """Validate basic URL and token presence before saving the entry."""
        errors: dict[str, str] = {}
        if user_input is not None:
            url = str(user_input.get(CONF_URL, "")).strip().rstrip("/")
            token = str(user_input.get(CONF_TOKEN, "")).strip()
            if not url.startswith(("http://", "https://")):
                errors[CONF_URL] = "url_invalid"
            if not token:
                errors[CONF_TOKEN] = "token_required"
            if not errors:
                await self.async_set_unique_id(url)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=f"Hermes Assist ({url})", data={CONF_URL: url, CONF_TOKEN: token})
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema({
                vol.Required(CONF_URL, default="http://hermes.local:7860"): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.URL)),
                vol.Required(CONF_TOKEN): selector.TextSelector(selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)),
            }),
            errors=errors,
        )

    @staticmethod
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Expose only TLS verification as a non-secret option."""
        return HermesOptionsFlow(config_entry)


class HermesOptionsFlow(OptionsFlow):
    """Configure TLS verification without exposing any local audio settings."""

    async def async_step_init(self, user_input: dict | None = None) -> FlowResult:
        """Save the TLS option."""
        if user_input is not None:
            return self.async_create_entry(title="", data={"verify_ssl": bool(user_input["verify_ssl"])})
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema({vol.Required("verify_ssl", default=self.config_entry.options.get("verify_ssl", True)): bool}),
        )
