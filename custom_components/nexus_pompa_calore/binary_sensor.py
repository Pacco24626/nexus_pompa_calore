"""Pompe di zona: per ognuna un sensore «in funzione».

Ogni pompa e' una sottovoce dell'integrazione e diventa un dispositivo col nome
scelto da chi installa, nella stessa voce della centrale termica. Niente
`via_device`: da Home Assistant 2026.9 e' deprecato (avviso nel log a ogni
avvio, smette di funzionare nella 2027.8) e il suo sostituto non c'e' nelle
versioni piu' vecchie che l'integrazione supporta. Il sensore dice se la
pompa gira: dal suo interruttore quando c'e', altrimenti stimato dai termostati
del gruppo (e lo dichiara nell'attributo «fonte»).
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .impianto import Impianto
from .logica import id_unico_pompa


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    impianto: Impianto = hass.data[DOMAIN][entry.entry_id]
    for chiave, nome, _dati in impianto.pompe:
        async_add_entities([PompaInFunzione(impianto, chiave, nome)], config_subentry_id=chiave)


class PompaInFunzione(BinarySensorEntity):
    """In funzione / ferma; sconosciuto se nessuna fonte si legge."""

    _attr_should_poll = False
    _attr_has_entity_name = True
    _attr_translation_key = "in_funzione"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, impianto: Impianto, chiave: str, nome: str) -> None:
        self._impianto = impianto
        self._chiave = chiave
        voce = impianto.entry.entry_id
        self._attr_unique_id = id_unico_pompa(voce, chiave)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{voce}_{chiave}")},
            name=nome,
            manufacturer="Automatic Systems",
            model="Pompa di zona",
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._impianto.async_add_listener(self.async_write_ha_state))

    @property
    def _stato(self) -> dict[str, Any]:
        return self._impianto.pompe_stato.get(self._chiave) or {}

    @property
    def is_on(self) -> bool | None:
        return self._stato.get("in_funzione")

    @property
    def icon(self) -> str:
        return "mdi:pump" if self.is_on else "mdi:pump-off"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        stato = self._stato
        return {
            "fonte": stato.get("fonte", "nessuna"),
            "termostati_che_chiamano": list(stato.get("chiamano_ids") or []),
            "avviso": bool(stato.get("avviso")),
        }
