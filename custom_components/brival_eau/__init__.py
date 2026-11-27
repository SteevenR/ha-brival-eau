"""Eau BRIVAL : consommation d'eau depuis l'espace client BRIVAL / Veolia."""
from __future__ import annotations

from datetime import date, timedelta
import logging

from homeassistant.components.recorder.models import StatisticData, StatisticMetaData
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
import homeassistant.util.dt as dt_util

from .api import BrivalApi, BrivalAuthError
from .const import CONF_ABONNEMENT, DOMAIN, STAT_ID

_LOGGER = logging.getLogger(__name__)
PLATFORMS = ["sensor"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    api = BrivalApi(
        hass, async_get_clientsession(hass), entry.data["email"], entry.data["password"]
    )
    coordinator = BrivalCoordinator(hass, api, entry)
    await coordinator.async_config_entry_first_refresh()

    async def _releve_quotidien(_now) -> None:
        await coordinator.async_refresh()

    # Un seul relevé par jour, en fin de matinée (BRIVAL publie la veille le matin).
    entry.async_on_unload(
        async_track_time_change(hass, _releve_quotidien, hour=11, minute=23, second=0)
    )
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return ok


def _months(start: date, end: date):
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        yield year, month
        month += 1
        if month > 12:
            year, month = year + 1, 1


def _metadata() -> StatisticMetaData:
    meta = {
        "has_mean": False,
        "has_sum": True,
        "name": "Consommation d'eau (BRIVAL)",
        "source": DOMAIN,
        "statistic_id": STAT_ID,
        "unit_of_measurement": UnitOfVolume.LITERS,
    }
    try:  # Home Assistant 2025.x et suivants
        from homeassistant.components.recorder.models import StatisticMeanType

        meta["mean_type"] = StatisticMeanType.NONE
    except ImportError:
        pass
    meta["unit_class"] = "volume"
    return meta


class BrivalCoordinator(DataUpdateCoordinator):
    """Un relevé par jour : récupère, garde en cache, importe ; rattrape les trous."""

    def __init__(self, hass: HomeAssistant, api: BrivalApi, entry: ConfigEntry) -> None:
        super().__init__(
            hass, _LOGGER, name=DOMAIN, update_interval=None
        )
        self.api = api
        self.abonnement = entry.data[CONF_ABONNEMENT]
        self.store = Store(hass, 1, f"{DOMAIN}_{self.abonnement}")
        self._cache: dict | None = None

    async def _async_update_data(self):
        if self._cache is None:
            self._cache = await self.store.async_load() or {"jours": {}}
        cache_jours: dict = self._cache["jours"]
        dernier_essai = self._cache.get("dernier_essai") or self._cache.get("dernier_appel")
        if (
            dernier_essai
            and cache_jours
            and dt_util.utcnow() - dt_util.parse_datetime(dernier_essai) < timedelta(hours=20)
        ):
            # Déjà interrogé BRIVAL aujourd'hui : on sert le cache, sans appel réseau.
            return self._depuis_cache()

        self._cache["dernier_essai"] = dt_util.utcnow().isoformat()
        await self.store.async_save(self._cache)
        try:
            fact = await self.api.facturation(self.abonnement)
            pds = fact["numero_pds"]
            debut = fact["date_debut_abonnement"]
            today = dt_util.now().date()
            if cache_jours:
                # Rattrapage : depuis le mois du dernier jour connu (au moins le mois
                # précédent, pour les relevés corrigés après coup).
                dernier = date.fromisoformat(max(cache_jours))
                mois_prec = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
                start = min(dernier.replace(day=1), mois_prec)
            else:
                start = date.fromisoformat(debut)
            for year, month in _months(start, today):
                for j in await self.api.journalieres(
                    self.abonnement, pds, debut, year, month
                ):
                    if isinstance(j.get("consommation"), dict) and j.get("date_releve"):
                        cache_jours[j["date_releve"]] = j
        except Exception as err:  # noqa: BLE001
            if cache_jours:
                # Échec : on garde les données connues, nouvel essai demain.
                _LOGGER.warning("BRIVAL indisponible (%s), nouvel essai demain", err)
                self._cache["derniere_erreur"] = str(err)[:200]
                await self.store.async_save(self._cache)
                return self._depuis_cache()
            if isinstance(err, BrivalAuthError):
                raise UpdateFailed(f"Connexion BRIVAL refusée : {err}") from err
            raise UpdateFailed(f"Erreur BRIVAL : {err}") from err

        self._cache.pop("derniere_erreur", None)
        self._cache["dernier_appel"] = dt_util.utcnow().isoformat()
        self._cache["facturation"] = {
            k: fact.get(k) for k in ("numero_compteur", "index_horaire_autorise")
        }
        await self.store.async_save(self._cache)

        jours = [cache_jours[d] for d in sorted(cache_jours)]

        # Somme = cumul des consommations journalières (et non l'index, qui
        # peut être estimé ou recalé par BRIVAL et créer des jours négatifs).
        stats = []
        cumul = 0.0
        for j in jours:
            litres = float(j["consommation"].get("litre") or 0)
            if litres < 0:
                _LOGGER.debug("BRIVAL : conso négative ignorée le %s", j["date_releve"])
                litres = 0.0
            cumul += litres
            debut_jour = dt_util.start_of_local_day(date.fromisoformat(j["date_releve"]))
            stats.append(StatisticData(start=debut_jour, state=cumul, sum=cumul))
        if stats:
            async_add_external_statistics(self.hass, _metadata(), stats)

        return {
            "compteur": fact.get("numero_compteur"),
            "releve_horaire": fact.get("index_horaire_autorise"),
            "jours": [j for j in jours if isinstance(j.get("index"), dict)][-90:],
        }

    def _depuis_cache(self) -> dict:
        fact = self._cache.get("facturation") or {}
        cache_jours = self._cache["jours"]
        jours = [cache_jours[d] for d in sorted(cache_jours)]
        return {
            "compteur": fact.get("numero_compteur"),
            "releve_horaire": fact.get("index_horaire_autorise"),
            "jours": [j for j in jours if isinstance(j.get("index"), dict)][-90:],
        }
