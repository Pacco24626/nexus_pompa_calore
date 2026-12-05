"""Config flow: come si chiama l'impianto e quali entita' lo descrivono.

Le entita' si scelgono in tre sezioni (temperature, funzionamento, altro) e il
modulo arriva gia' compilato con quelle riconosciute dal nome. Le stesse sezioni
tornano in «Configura», con in piu' il fondo scala delle animazioni.

Le pompe di zona sono sottovoci: nella pagina dell'integrazione c'e' «Aggiungi
pompa di zona», e ogni pompa si modifica o si toglie per conto suo. Il nome lo
sceglie chi installa; i termostati del suo gruppo sono quanti si vuole.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentry,
    ConfigSubentryFlow,
    OptionsFlow,
    SubentryFlowResult,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import section
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector

from .const import (
    CONF_CIRCUITO,
    CONF_ENTITA,
    CONF_INTERRUTTORE,
    CONF_NOME,
    CONF_RIFERIMENTO,
    CONF_TERMOSTATI,
    DOMAIN,
    NOME_PREDEFINITO,
    RIFERIMENTO_PREDEFINITO,
    SOTTOVOCE_POMPA,
)
from .logica import (
    CIRCUITI,
    DOMINI_INTERRUTTORE,
    SEZIONI,
    SLOT,
    dati_pompa,
    entita_da_modulo,
    errori_entita,
    errori_pompa,
    nomi_pompe,
    pompa_da_modulo,
    proposte,
)

SEZIONE_ANIMAZIONE = "animazione"


def _proposte_da_hass(hass: HomeAssistant) -> dict[str, str]:
    """Le entita' proposte, escluse quelle create da questa stessa integrazione."""
    nostre = {
        voce.entity_id for voce in er.async_get(hass).entities.values() if voce.platform == DOMAIN
    }
    return proposte(hass.states.async_entity_ids(), escludi=nostre)


def _campi_entita(valori: Mapping[str, str], chiuse: tuple[str, ...]) -> dict[Any, Any]:
    """Le tre sezioni di entita', con i valori proposti (o gia' scelti) precompilati.

    Si usa il valore suggerito e non quello predefinito: cosi' una voce facoltativa
    si puo' anche svuotare.
    """
    campi: dict[Any, Any] = {}
    for nome_sezione in SEZIONI:
        interno: dict[Any, Any] = {}
        for slot in (s for s in SLOT if s.sezione == nome_sezione):
            descrizione = {"suggested_value": valori[slot.chiave]} if valori.get(slot.chiave) else None
            marcatore = vol.Required if slot.obbligatorio else vol.Optional
            interno[marcatore(slot.chiave, description=descrizione)] = selector.EntitySelector(
                selector.EntitySelectorConfig(domain=list(slot.domini))
            )
        campi[vol.Required(nome_sezione)] = section(
            vol.Schema(interno), {"collapsed": nome_sezione in chiuse}
        )
    return campi


class NexusPompaCaloreConfigFlow(ConfigFlow, domain=DOMAIN):
    """Una voce per pompa di calore: se ne possono configurare piu' d'una."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errori: dict[str, str] = {}
        nome = NOME_PREDEFINITO
        if user_input is not None:
            entita = entita_da_modulo(user_input)
            nome = (user_input.get(CONF_NOME) or "").strip() or NOME_PREDEFINITO
            errori = errori_entita(entita)
            if not errori:
                return self.async_create_entry(title=nome, data={CONF_ENTITA: entita})
            valori = entita
        else:
            valori = _proposte_da_hass(self.hass)

        schema = vol.Schema(
            {
                vol.Required(CONF_NOME, default=nome): str,
                **_campi_entita(valori, chiuse=("altro",)),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errori)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return NexusPompaCaloreOptionsFlow()

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        return {SOTTOVOCE_POMPA: PompaZonaFlow}


def _schema_pompa(valori: Mapping[str, Any]) -> vol.Schema:
    """Il modulo di una pompa. Valori suggeriti e non predefiniti: cosi' i
    termostati e l'interruttore si possono anche svuotare."""

    def suggerito(chiave: str) -> dict[str, Any] | None:
        valore = valori.get(chiave)
        return {"suggested_value": valore} if valore else None

    return vol.Schema(
        {
            vol.Required(CONF_NOME, description=suggerito(CONF_NOME)): selector.TextSelector(),
            vol.Required(
                CONF_CIRCUITO, default=valori.get(CONF_CIRCUITO) or CIRCUITI[0]
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=list(CIRCUITI),
                    translation_key=CONF_CIRCUITO,
                    mode=selector.SelectSelectorMode.LIST,
                )
            ),
            vol.Optional(CONF_TERMOSTATI, description=suggerito(CONF_TERMOSTATI)): selector.EntitySelector(
                selector.EntitySelectorConfig(domain="climate", multiple=True)
            ),
            vol.Optional(CONF_INTERRUTTORE, description=suggerito(CONF_INTERRUTTORE)): selector.EntitySelector(
                selector.EntitySelectorConfig(domain=list(DOMINI_INTERRUTTORE))
            ),
        }
    )


class PompaZonaFlow(ConfigSubentryFlow):
    """Aggiunge o modifica una pompa di zona."""

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        return self._modulo("user", user_input, None)

    async def async_step_reconfigure(self, user_input: dict[str, Any] | None = None) -> SubentryFlowResult:
        return self._modulo("reconfigure", user_input, self._get_reconfigure_subentry())

    def _altri_nomi(self, escluso: str | None) -> list[str]:
        """I nomi delle altre pompe come li vede l'utente (anche quelli di riserva)."""
        pompe = [
            (chiave, sottovoce.title)
            for chiave, sottovoce in self._get_entry().subentries.items()
            if sottovoce.subentry_type == SOTTOVOCE_POMPA
        ]
        nomi = nomi_pompe(titolo for _chiave, titolo in pompe)
        return [nome for (chiave, _titolo), nome in zip(pompe, nomi) if chiave != escluso]

    def _modulo(
        self, passo: str, user_input: dict[str, Any] | None, esistente: ConfigSubentry | None
    ) -> SubentryFlowResult:
        errori: dict[str, str] = {}
        if user_input is not None:
            pompa = pompa_da_modulo(user_input)
            altri = self._altri_nomi(esistente.subentry_id if esistente else None)
            if esistente is not None and pompa[CONF_NOME].casefold() == esistente.title.strip().casefold():
                # Tenersi il proprio nome e' sempre lecito. Il doppione puo' nascere
                # solo da «Rinomina» nel menu della sottovoce, che non passa di qui:
                # senza questa eccezione nessuna delle due si potrebbe piu' modificare.
                altri = []
            errori = errori_pompa(pompa, altri)
            if not errori:
                if esistente is None:
                    return self.async_create_entry(title=pompa[CONF_NOME], data=dati_pompa(pompa))
                return self.async_update_and_abort(
                    self._get_entry(), esistente, title=pompa[CONF_NOME], data=dati_pompa(pompa)
                )
            valori: Mapping[str, Any] = pompa
        elif esistente is not None:
            valori = {CONF_NOME: esistente.title, **dict(esistente.data)}
        else:
            valori = {CONF_CIRCUITO: CIRCUITI[0]}
        return self.async_show_form(step_id=passo, data_schema=_schema_pompa(valori), errors=errori)


class NexusPompaCaloreOptionsFlow(OptionsFlow):
    """Entita' e fondo scala si cambiano senza reinstallare; il nome rinominando la voce."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        attuali = {**self.config_entry.data, **self.config_entry.options}
        errori: dict[str, str] = {}
        riferimento = attuali.get(CONF_RIFERIMENTO, RIFERIMENTO_PREDEFINITO)

        if user_input is not None:
            entita = entita_da_modulo(user_input)
            riferimento = (user_input.get(SEZIONE_ANIMAZIONE) or {}).get(CONF_RIFERIMENTO, riferimento)
            errori = errori_entita(entita)
            if not errori:
                return self.async_create_entry(
                    data={CONF_ENTITA: entita, CONF_RIFERIMENTO: float(riferimento)}
                )
            valori = entita
        else:
            valori = dict(attuali.get(CONF_ENTITA) or {})

        schema = vol.Schema(
            {
                **_campi_entita(valori, chiuse=()),
                vol.Required(SEZIONE_ANIMAZIONE): section(
                    vol.Schema(
                        {
                            vol.Required(CONF_RIFERIMENTO, default=float(riferimento)): selector.NumberSelector(
                                selector.NumberSelectorConfig(
                                    min=1,
                                    max=200,
                                    step=0.5,
                                    mode=selector.NumberSelectorMode.BOX,
                                    unit_of_measurement="L/min",
                                )
                            )
                        }
                    ),
                    {"collapsed": True},
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errori)
