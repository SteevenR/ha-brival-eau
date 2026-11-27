"""Capteurs Eau BRIVAL."""
from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfVolume
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN


async def async_setup_entry(hass, entry, async_add_entities):
    coordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            DernierJour(coordinator, entry),
            IndexCompteur(coordinator, entry),
            Moyenne7Jours(coordinator, entry),
        ]
    )


class _Base(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True

    def __init__(self, coordinator, entry, key: str, name: str) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_name = name
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.unique_id)},
            "name": "Compteur d'eau",
            "manufacturer": "BRIVAL / Veolia",
            "model": "Compteur télérelevé",
            "serial_number": coordinator.data.get("compteur"),
        }

    @property
    def _jours(self) -> list:
        return (self.coordinator.data or {}).get("jours") or []


class DernierJour(_Base):
    _attr_native_unit_of_measurement = UnitOfVolume.LITERS
    _attr_device_class = SensorDeviceClass.WATER
    _attr_icon = "mdi:water"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "dernier_jour", "Consommation dernier jour relevé")

    @property
    def native_value(self):
        return self._jours[-1]["consommation"]["litre"] if self._jours else None

    @property
    def extra_state_attributes(self):
        if not self._jours:
            return {}
        return {
            "date": self._jours[-1]["date_releve"],
            "historique": {
                j["date_releve"]: j["consommation"]["litre"] for j in self._jours[-70:]
            },
        }


class Moyenne7Jours(_Base):
    _attr_native_unit_of_measurement = UnitOfVolume.LITERS
    _attr_device_class = SensorDeviceClass.WATER
    _attr_icon = "mdi:water-outline"

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "moyenne_7j", "Moyenne par jour (7 jours)")

    @property
    def native_value(self):
        jours = self._jours[-7:]
        if not jours:
            return None
        return round(sum(j["consommation"]["litre"] for j in jours) / len(jours))


class IndexCompteur(_Base):
    _attr_native_unit_of_measurement = UnitOfVolume.CUBIC_METERS
    _attr_device_class = SensorDeviceClass.WATER
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_suggested_display_precision = 3

    def __init__(self, coordinator, entry) -> None:
        super().__init__(coordinator, entry, "index", "Index du compteur")

    @property
    def native_value(self):
        if not self._jours:
            return None
        j = self._jours[-1]
        return round((j["index"]["litre"] + j["consommation"]["litre"]) / 1000, 3)
