"""Configuration de l'intégration Eau BRIVAL."""
from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import BrivalApi, BrivalAuthError
from .const import CONF_ABONNEMENT, DOMAIN

_LOGGER = logging.getLogger(__name__)


class BrivalConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Saisie des identifiants de l'espace client."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            api = BrivalApi(
                self.hass,
                async_get_clientsession(self.hass),
                user_input["email"].strip(),
                user_input["password"],
            )
            try:
                fact = await api.facturation(user_input[CONF_ABONNEMENT].strip())
            except BrivalAuthError as err:
                _LOGGER.warning("Connexion BRIVAL refusée : %s", err)
                errors["base"] = "invalid_auth"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Erreur pendant la connexion BRIVAL")
                errors["base"] = "cannot_connect"
            else:
                if not fact.get("numero_pds"):
                    errors["base"] = "no_meter"
                else:
                    await self.async_set_unique_id(user_input[CONF_ABONNEMENT].strip())
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=f"Eau BRIVAL – compteur {fact.get('numero_compteur', '')}",
                        data={
                            "email": user_input["email"].strip(),
                            "password": user_input["password"],
                            CONF_ABONNEMENT: user_input[CONF_ABONNEMENT].strip(),
                        },
                    )

        schema = vol.Schema(
            {
                vol.Required("email"): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.EMAIL)
                ),
                vol.Required("password"): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                vol.Required(CONF_ABONNEMENT): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)
