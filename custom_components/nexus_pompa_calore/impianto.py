"""L'impianto: segue le entita' collegate e tiene i valori calcolati.

Non legge niente dalla pompa di calore: lavora solo sulle entita' che Home
Assistant ha gia'. Quando una di queste cambia ricalcola stato e salto termico,
e lo stato di ogni pompa di zona, e avvisa i sensori solo se il risultato e'
davvero cambiato.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.entity_registry import EVENT_ENTITY_REGISTRY_UPDATED
from homeassistant.helpers.event import async_call_later, async_track_state_change_event

from .const import (
    CONF_CIRCUITO,
    CONF_ENTITA,
    CONF_INTERRUTTORE,
    CONF_RIFERIMENTO,
    CONF_TERMOSTATI,
    DOMAIN,
    RIFERIMENTO_PREDEFINITO,
    RITARDO_AVVISO,
    RUOLO_MAPPA,
    SOTTOVOCE_POMPA,
)
from .logica import (
    CIRCUITI,
    avviso_maturo,
    chiama,
    id_unico_pompa,
    nomi_pompe,
    rinomina,
    rinomina_pompa,
    salto_termico,
    stato_impianto,
    stato_pompa,
)


class Impianto:
    """Una pompa di calore configurata, con le sue pompe di zona."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.derivate: dict[str, Any] = {"stato": None, "salto_termico": None}
        self.pompe_stato: dict[str, dict[str, Any]] = {}
        self._ascoltatori: list[Callable[[], None]] = []
        self._annulla: list[Callable[[], None]] = []
        # None, non []: il primo confronto non deve mai saltare. Dopo una ricarica
        # (opzioni cambiate, pompa modificata o tolta) l'avviso aperto dall'istanza
        # di prima va chiuso anche se adesso non manca niente.
        self._sparite: list[str] | None = None
        # I sensori «in funzione» come li conosce l'ultima Mappa scritta.
        self._sensori_pompe: dict[str, str | None] = {}
        # Da quando, per pompa, un termostato chiama e il rele' resta spento; e il
        # timer che torna a guardare quando quel tempo diventa un avviso.
        self._incongruenze: dict[str, float] = {}
        self._timer: dict[str, Callable[[], None]] = {}
        self._orologio: Callable[[], float] = time.monotonic

    # -------------------------------------------------------------------------
    @property
    def configurazione(self) -> dict[str, Any]:
        return {**self.entry.data, **self.entry.options}

    @property
    def entita(self) -> dict[str, str]:
        return dict(self.configurazione.get(CONF_ENTITA) or {})

    @property
    def pompe(self) -> list[tuple[str, str, dict[str, Any]]]:
        """Le pompe di zona: (sottovoce, nome, dati), nell'ordine in cui sono state aggiunte."""
        sottovoci = getattr(self.entry, "subentries", None) or {}
        pompe = [
            (chiave, voce.title, dict(voce.data))
            for chiave, voce in sottovoci.items()
            if voce.subentry_type == SOTTOVOCE_POMPA
        ]
        # «Rinomina» nel menu della sottovoce accetta anche un nome vuoto: una
        # pompa senza nome non si riconoscerebbe ne' nella card ne' fra i dispositivi.
        nomi = nomi_pompe(nome for _chiave, nome, _dati in pompe)
        return [(chiave, nome, dati) for (chiave, _titolo, dati), nome in zip(pompe, nomi)]

    @property
    def opzioni(self) -> dict[str, Any]:
        riferimento = self.configurazione.get(CONF_RIFERIMENTO, RIFERIMENTO_PREDEFINITO)
        try:
            riferimento = float(riferimento)
        except (TypeError, ValueError):
            riferimento = float(RIFERIMENTO_PREDEFINITO)
        return {CONF_RIFERIMENTO: riferimento if riferimento > 0 else float(RIFERIMENTO_PREDEFINITO)}

    @property
    def attributi(self) -> dict[str, Any]:
        """Quello che serve alla card. Oggetti nuovi a ogni lettura: HA confronta
        gli attributi con una copia superficiale e non vedrebbe le modifiche sul posto."""
        return {
            "ruolo": RUOLO_MAPPA,
            "nome": self.entry.title,
            "entita": self.entita,
            "opzioni": self.opzioni,
            "derivate": dict(self.derivate),
            "pompe": [self._pompa_per_card(chiave, nome, dati) for chiave, nome, dati in self.pompe],
        }

    # -------------------------------------------------------------------------
    async def async_start(self) -> None:
        ids = sorted(set(self.entita.values()) | self._id_pompe())
        if ids:
            self._annulla.append(async_track_state_change_event(self.hass, ids, self._al_cambio))
        self._annulla.append(self.hass.bus.async_listen(EVENT_ENTITY_REGISTRY_UPDATED, self._al_registro))
        self._sensori_pompe = self._sensori_attuali()
        self._ricalcola()
        # Il ritiro puo' essere successo mentre Home Assistant era spento: qui
        # non c'e' nessun evento da aspettare, si guarda e basta.
        self._avvisa()

    async def async_stop(self) -> None:
        while self._annulla:
            self._annulla.pop()()
        for chiave in list(self._timer):
            self._annulla_timer(chiave)

    @callback
    def async_add_listener(self, azione: Callable[[], None]) -> Callable[[], None]:
        self._ascoltatori.append(azione)

        def rimuovi() -> None:
            if azione in self._ascoltatori:
                self._ascoltatori.remove(azione)

        return rimuovi

    # -------------------------------------------------------------------------
    def _grezzo(self, entity_id: str) -> str | None:
        stato = self.hass.states.get(entity_id)
        return None if stato is None else stato.state

    def _id_pompe(self) -> set[str]:
        """Le entita' lette dalle pompe di zona: termostati e interruttori."""
        ids: set[str] = set()
        for _chiave, _nome, dati in self.pompe:
            ids.update(dati.get(CONF_TERMOSTATI) or [])
            if dati.get(CONF_INTERRUTTORE):
                ids.add(dati[CONF_INTERRUTTORE])
        return ids

    def _ricalcola(self) -> bool:
        letture = {slot: self._grezzo(entity_id) for slot, entity_id in self.entita.items()}
        nuove = {
            "stato": stato_impianto(letture),
            "salto_termico": salto_termico(letture.get("mandata"), letture.get("ritorno")),
        }
        pompe = {chiave: self._calcola_pompa(chiave, dati) for chiave, _nome, dati in self.pompe}
        if nuove == self.derivate and pompe == self.pompe_stato:
            return False
        self.derivate = nuove
        self.pompe_stato = pompe
        return True

    def _calcola_pompa(self, chiave: str, dati: dict[str, Any]) -> dict[str, Any]:
        """Lo stato di una pompa, con l'avviso che matura solo dopo RITARDO_AVVISO.

        Il rele' che si chiude un attimo dopo la chiamata del termostato e' il
        funzionamento normale: diventa un avviso solo se la pompa resta ferma.
        """
        termostati = list(dati.get(CONF_TERMOSTATI) or [])
        interruttore = dati.get(CONF_INTERRUTTORE)
        chiamate = []
        for entity_id in termostati:
            stato_t = self.hass.states.get(entity_id)
            chiamate.append(None if stato_t is None else chiama(stato_t.state, stato_t.attributes))
        stato = stato_pompa(bool(interruttore), self._grezzo(interruttore) if interruttore else None, chiamate)

        avviso = False
        if stato["incongruenza"]:
            adesso = self._orologio()
            inizio = self._incongruenze.setdefault(chiave, adesso)
            avviso = avviso_maturo(inizio, adesso, RITARDO_AVVISO)
            if not avviso:
                self._programma(chiave, inizio + RITARDO_AVVISO - adesso)
        else:
            self._incongruenze.pop(chiave, None)
            self._annulla_timer(chiave)
        return {
            **stato,
            "chiamano_ids": [eid for eid, c in zip(termostati, chiamate) if c],
            "avviso": avviso,
        }

    def _programma(self, chiave: str, ritardo: float) -> None:
        """Torna a guardare la pompa quando l'incongruenza diventa un avviso."""
        if chiave in self._timer:
            return

        @callback
        def scatta(_ora: Any) -> None:
            self._timer.pop(chiave, None)
            self._notifica_se_cambia()

        self._timer[chiave] = async_call_later(self.hass, max(ritardo, 0) + 1, scatta)

    def _annulla_timer(self, chiave: str) -> None:
        annulla = self._timer.pop(chiave, None)
        if annulla is not None:
            annulla()

    def _entita_pompa(self, chiave: str) -> str | None:
        return er.async_get(self.hass).async_get_entity_id(
            "binary_sensor", DOMAIN, id_unico_pompa(self.entry.entry_id, chiave)
        )

    def _sensori_attuali(self) -> dict[str, str | None]:
        return {chiave: self._entita_pompa(chiave) for chiave, _nome, _dati in self.pompe}

    def _pompa_per_card(self, chiave: str, nome: str, dati: dict[str, Any]) -> dict[str, Any]:
        stato = self.pompe_stato.get(chiave) or {}
        return {
            "id": chiave,
            "nome": nome,
            "circuito": dati.get(CONF_CIRCUITO) or CIRCUITI[0],
            "interruttore": dati.get(CONF_INTERRUTTORE),
            "termostati": list(dati.get(CONF_TERMOSTATI) or []),
            "entita": self._entita_pompa(chiave),
            "in_funzione": stato.get("in_funzione"),
            "fonte": stato.get("fonte", "nessuna"),
            "chiamano": list(stato.get("chiamano_ids") or []),
            "avviso": bool(stato.get("avviso")),
        }

    def _senza_entita(self) -> list[str]:
        """Le voci la cui entita' non e' piu' nel registro di Home Assistant.

        Si guarda il REGISTRO, non gli stati. All'avvio un'entita' puo' non
        avere ancora uno stato - MQTT che non e' pronto, l'integrazione che
        arriva dopo - e un avviso li' sarebbe un falso allarme che insegna a
        ignorare gli avvisi. Dal registro una voce sparisce solo quando viene
        tolta davvero: dalla 0.8.62 e' il gateway che ritira cio' che
        l'impianto non alimenta.

        Per le pompe di zona vale anche lo stato: un interruttore scritto in YAML
        senza id univoco nel registro non c'e' mai, ma il suo stato si', ed e'
        vivo. Manca solo cio' che non ha ne' l'uno ne' l'altro.
        """
        registro = er.async_get(self.hass)
        voci = [
            chiave for chiave, entity_id in self.entita.items()
            if registro.async_get(entity_id) is None
        ]
        for _chiave, nome, dati in self.pompe:
            lette = [*(dati.get(CONF_TERMOSTATI) or [])]
            if dati.get(CONF_INTERRUTTORE):
                lette.append(dati[CONF_INTERRUTTORE])
            voci.extend(
                f"{nome}: {entity_id}" for entity_id in lette
                if registro.async_get(entity_id) is None and self.hass.states.get(entity_id) is None
            )
        return sorted(voci)

    @callback
    def _avvisa(self) -> None:
        """Apre o chiude l'avviso di riparazione sulle voci rimaste senza entita'.

        Non si sgancia niente da solo: una voce di configurazione e' roba di
        chi ha installato, e toglierla di nascosto gli leverebbe anche il modo
        di accorgersi che l'impianto e' cambiato. Si dice, e decide lui.
        """
        sparite = self._senza_entita()
        if sparite == self._sparite:
            return
        self._sparite = sparite
        chiave = f"entita_sparite_{self.entry.entry_id}"
        if not sparite:
            ir.async_delete_issue(self.hass, DOMAIN, chiave)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            chiave,
            is_fixable=False,
            severity=ir.IssueSeverity.WARNING,
            translation_key="entita_sparite",
            translation_placeholders={
                "nome": self.entry.title,
                "voci": ", ".join(sparite),
            },
        )

    @callback
    def _notifica_se_cambia(self) -> None:
        if self._ricalcola():
            for azione in list(self._ascoltatori):
                azione()

    @callback
    def _al_cambio(self, evento: Event) -> None:
        dati = getattr(evento, "data", None) or {}
        # Un'entita' di una pompa che compare o sparisce come stato: per quelle
        # senza registro e' l'unico modo di saperlo.
        if dati.get("entity_id") in self._id_pompe() and (
            dati.get("old_state") is None or dati.get("new_state") is None
        ):
            self._avvisa()
        self._notifica_se_cambia()

    @callback
    def _al_registro(self, evento: Event) -> None:
        """Il registro si muove: un rinomino si segue, una sparizione si dice.

        Sono due cose diverse e vanno tenute diverse: chi rinomina un'entita'
        vuole che il collegamento la segua, chi se la vede togliere vuole
        saperlo. Il secondo caso arriva dal gateway 0.8.62, che ritira le
        entita' che l'impianto non alimenta.
        """
        dati = evento.data
        azione = dati.get("action")
        # Il sensore di una pompa nasce dopo la prima Mappa (la piattaforma sensor
        # parte prima di binary_sensor) o cambia id: la card lo apre col clic,
        # quindi la Mappa va riscritta anche se nessun valore e' cambiato.
        if str(dati.get("entity_id") or "").startswith("binary_sensor.") and self.pompe:
            attuali = self._sensori_attuali()
            if attuali != self._sensori_pompe:
                self._sensori_pompe = attuali
                for ascoltatore in list(self._ascoltatori):
                    ascoltatore()
        if azione in ("remove", "create") and dati.get("entity_id") in (
            set(self.entita.values()) | self._id_pompe()
        ):
            self._avvisa()
            return
        if azione != "update" or "old_entity_id" not in dati:
            return
        vecchio, nuovo = dati["old_entity_id"], dati["entity_id"]
        nuove = rinomina(self.entita, vecchio, nuovo)
        if nuove is not None:
            # Le opzioni vincono sui dati: basta scriverle, il ricaricamento lo fa
            # l'ascoltatore degli aggiornamenti registrato in __init__.
            self.hass.config_entries.async_update_entry(
                self.entry, options={**self.entry.options, CONF_ENTITA: nuove}
            )
        for chiave, _nome, dati_pompa in self.pompe:
            rinominati = rinomina_pompa(dati_pompa, vecchio, nuovo)
            if rinominati is not None:
                # Anche aggiornare una sottovoce chiama l'ascoltatore: si ricarica.
                self.hass.config_entries.async_update_subentry(
                    self.entry, self.entry.subentries[chiave], data=rinominati
                )
