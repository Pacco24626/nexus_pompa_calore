"""Logica della pompa di calore senza Home Assistant: si prova a tavolino.

Qui stanno le regole che si possono sbagliare in silenzio: quali entita' proporre
per ogni voce, quando la macchina e' «in marcia», come si calcola il salto
termico e cosa fare quando un'entita' collegata viene rinominata.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Slot:
    """Una voce del sinottico: che entita' ci va e dove sta nel modulo."""

    chiave: str
    domini: tuple[str, ...]
    cerca: str  # espressione sull'object_id, per la proposta automatica
    obbligatorio: bool
    sezione: str


SEZIONI = ("temperature", "funzionamento", "altro")

SLOT: tuple[Slot, ...] = (
    Slot("mandata", ("sensor",), r"temp(eratura)?_mandata$", True, "temperature"),
    Slot("ritorno", ("sensor",), r"temp(eratura)?_ritorno$", True, "temperature"),
    Slot("esterna", ("sensor",), r"temp(eratura)?_esterna$", False, "temperature"),
    Slot("accumulo", ("sensor",), r"temp(eratura)?_accumulo", False, "temperature"),
    # Il gateway Nexus-T pubblica «compressore_in_marcia» e «forzatura_acs_boost»:
    # con i soli nomi vecchi la proposta non li trovava e si sceglievano a mano.
    Slot("compressore", ("binary_sensor",), r"compressore_(attivo|in_marcia)$", False, "funzionamento"),
    Slot("frequenza", ("sensor",), r"frequenza_compressore$", False, "funzionamento"),
    Slot("portata", ("sensor",), r"portata", False, "funzionamento"),
    Slot("sbrinamento", ("binary_sensor",), r"sbrinamento", False, "funzionamento"),
    Slot("cop_riscaldamento", ("sensor",), r"cop_riscaldamento$", False, "altro"),
    Slot("cop_sanitario", ("sensor",), r"cop_sanitario$", False, "altro"),
    Slot("boost", ("switch", "input_boolean", "binary_sensor"), r"(boost_acs|acs_boost)$", False, "altro"),
    Slot("vacanza", ("switch", "input_boolean", "binary_sensor"), r"vacanza", False, "altro"),
    Slot("guasto", ("binary_sensor",), r"guasto_pdc$", False, "altro"),
)
CHIAVI = tuple(slot.chiave for slot in SLOT)
OBBLIGATORI = tuple(slot.chiave for slot in SLOT if slot.obbligatorio)

# Sotto mezzo litro al minuto l'acqua e' ferma: e' il rumore del flussimetro.
SOGLIA_PORTATA = 0.5

_NON_VALIDI = {"unknown", "unavailable", "none", ""}


# -----------------------------------------------------------------------------
# Configurazione
# -----------------------------------------------------------------------------
def _dividi(entity_id: str) -> tuple[str, str]:
    dominio, _, oggetto = entity_id.partition(".")
    return dominio, oggetto


def proposte(entity_ids: Iterable[str], escludi: Iterable[str] = ()) -> dict[str, str]:
    """Le entita' che sembrano quelle giuste per ogni voce, riconosciute dal nome.

    E' solo una proposta per il modulo. Fra piu' candidati vince quello con lo
    stesso prefisso della mandata (quasi certamente la stessa macchina), poi
    l'ordine alfabetico: la proposta non cambia da un'apertura all'altra.
    """
    esclusi = set(escludi)
    tutte = sorted(e for e in entity_ids if "." in e and e not in esclusi)
    scelte: dict[str, str] = {}
    prefisso = ""
    for slot in SLOT:
        candidati = [
            e
            for e in tutte
            if _dividi(e)[0] in slot.domini and re.search(slot.cerca, _dividi(e)[1])
        ]
        if not candidati:
            continue
        if prefisso:
            candidati.sort(key=lambda e: (not _dividi(e)[1].startswith(prefisso), e))
        scelta = candidati[0]
        scelte[slot.chiave] = scelta
        if slot.chiave == "mandata":
            oggetto = _dividi(scelta)[1]
            trovato = re.search(slot.cerca, oggetto)
            prefisso = oggetto[: trovato.start()] if trovato else ""
    return scelte


def entita_da_modulo(dati: Mapping[str, Any]) -> dict[str, str]:
    """Le entita' scelte nel modulo, tolte dalle sezioni e senza i campi vuoti."""
    entita: dict[str, str] = {}
    for sezione in SEZIONI:
        for chiave, valore in (dati.get(sezione) or {}).items():
            if chiave in CHIAVI and isinstance(valore, str) and valore.strip():
                entita[chiave] = valore.strip()
    return entita


def errori_entita(entita: Mapping[str, str]) -> dict[str, str]:
    """Gli errori del modulo, nel formato di Home Assistant (vuoto se va bene)."""
    if any(chiave not in entita for chiave in OBBLIGATORI):
        return {"base": "mancano_obbligatorie"}
    valori = list(entita.values())
    if len(valori) != len(set(valori)):
        return {"base": "entita_ripetuta"}
    return {}


def rinomina(entita: Mapping[str, str], vecchio: str, nuovo: str) -> dict[str, str] | None:
    """Le entita' con un id rinominato, o None se il rinominato non e' fra le nostre."""
    if not vecchio or not nuovo or vecchio == nuovo or vecchio not in entita.values():
        return None
    return {chiave: (nuovo if valore == vecchio else valore) for chiave, valore in entita.items()}


# -----------------------------------------------------------------------------
# Valori
# -----------------------------------------------------------------------------
def numero(stato: str | None) -> float | None:
    """Il numero di uno stato grezzo, o None se non c'e' o non e' un numero."""
    if stato is None:
        return None
    testo = str(stato).strip()
    if testo.lower() in _NON_VALIDI:
        return None
    try:
        valore = float(testo.replace(",", "."))
    except ValueError:
        return None
    return valore if valore == valore and abs(valore) != float("inf") else None


def acceso(stato: str | None) -> bool | None:
    """True se «on», False se «off», None se non si puo' dire."""
    if stato is None:
        return None
    testo = str(stato).strip().lower()
    if testo == "on":
        return True
    if testo == "off":
        return False
    return None


def salto_termico(mandata: str | None, ritorno: str | None) -> float | None:
    """Mandata meno ritorno, al decimo. Negativo se il ritorno e' piu' caldo."""
    m = numero(mandata)
    r = numero(ritorno)
    if m is None or r is None:
        return None
    return round(m - r, 1)


def stato_impianto(letture: Mapping[str, str | None]) -> str | None:
    """Lo stato della macchina dalle letture grezze delle voci configurate.

    Guasto e sbrinamento vincono su tutto. Poi decide la prima fonte leggibile
    fra compressore, frequenza e portata: una fonte non disponibile non dice
    «fermo», passa la parola alla successiva. Se nessuna si legge: None.
    """
    if acceso(letture.get("guasto")) is True:
        return "guasto"
    if acceso(letture.get("sbrinamento")) is True:
        return "sbrinamento"

    if "compressore" in letture:
        valore = acceso(letture["compressore"])
        if valore is not None:
            return "in_marcia" if valore else "fermo"
    if "frequenza" in letture:
        valore = numero(letture["frequenza"])
        if valore is not None:
            return "in_marcia" if valore > 0 else "fermo"
    if "portata" in letture:
        valore = numero(letture["portata"])
        if valore is not None:
            return "in_marcia" if valore > SOGLIA_PORTATA else "fermo"
    return None


# -----------------------------------------------------------------------------
# Pompe di zona
# -----------------------------------------------------------------------------
CIRCUITI = ("riscaldamento", "ricircolo")
# Cosa puo' dire se una pompa gira: un rele' si presenta come interruttore, come
# luce (molti attuatori), come aiutante o come sensore binario che ne legge lo stato.
DOMINI_INTERRUTTORE = ("switch", "light", "input_boolean", "binary_sensor")

# hvac_action di un termostato che chiede calore. «preheating» e' il caldo che
# arriva prima dell'orario: per la pompa e' una chiamata come le altre.
_AZIONI_CHIAMA = {"heating", "preheating"}
_MODI_CALDO = {"heat", "heat_cool", "auto"}


def chiama(stato: str | None, attributi: Mapping[str, Any] | None) -> bool | None:
    """Il termostato sta chiamando caldo? None se non si puo' dire.

    Vale quello che il termostato dichiara in `hvac_action` (i Vimar By-me dicono
    `heating`, `idle` o `off`). Solo se non lo dichiara si ricava dal modo e dalla
    temperatura: in riscaldamento e sotto il valore voluto.
    """
    if stato is None:
        return None
    testo = str(stato).strip().lower()
    if testo in _NON_VALIDI:
        return None
    attributi = attributi or {}
    azione = attributi.get("hvac_action")
    if azione is not None:
        return str(azione).strip().lower() in _AZIONI_CHIAMA
    if testo not in _MODI_CALDO:
        return False
    attuale = numero(attributi.get("current_temperature"))
    voluta = numero(attributi.get("temperature"))
    if attuale is None or voluta is None:
        return None
    return attuale < voluta


def stato_pompa(
    ha_interruttore: bool, interruttore: str | None, chiamate: Iterable[bool | None]
) -> dict[str, Any]:
    """Lo stato di una pompa dalle sue fonti.

    L'interruttore, quando c'e' e si legge, e' il dato vero: e' il rele' che la
    comanda. Senza, o se non si legge, la pompa e' «stimata» dai termostati: in
    funzione se almeno uno chiama. Se non si legge niente lo stato e' None,
    che non e' «ferma».

    `incongruenza` e' il caso da sorvegliare: un termostato chiama e il rele' e'
    spento. Quando diventa un avviso lo decide chi conosce il tempo.
    """
    elenco = list(chiamate)
    letti = [c for c in elenco if c is not None]
    chiamano = sum(1 for c in letti if c)
    base: dict[str, Any] = {"chiamano": chiamano, "termostati": len(elenco), "letti": len(letti)}
    if ha_interruttore:
        valore = acceso(interruttore)
        if valore is not None:
            return {**base, "in_funzione": valore, "fonte": "interruttore", "incongruenza": (not valore) and chiamano > 0}
    if letti:
        return {**base, "in_funzione": chiamano > 0, "fonte": "stima", "incongruenza": False}
    return {**base, "in_funzione": None, "fonte": "nessuna", "incongruenza": False}


def id_unico_pompa(entry_id: str, sottovoce: str) -> str:
    """L'id univoco del sensore «in funzione» di una pompa: legato alla sottovoce,
    non al nome, cosi' rinominare la pompa non crea un'entita' nuova."""
    return f"{entry_id}_{sottovoce}_in_funzione"


def avviso_maturo(inizio: float | None, adesso: float, ritardo: float) -> bool:
    """Un'incongruenza cominciata a `inizio` e' gia' durata abbastanza da dirla?"""
    return inizio is not None and adesso - inizio >= ritardo


def pompa_da_modulo(dati: Mapping[str, Any]) -> dict[str, Any]:
    """La pompa come la descrive il modulo, ripulita: nome senza spazi in testa e
    in coda, termostati senza doppioni e nell'ordine scelto, interruttore o None."""
    nome = str(dati.get("nome") or "").strip()
    circuito = dati.get("circuito") if dati.get("circuito") in CIRCUITI else CIRCUITI[0]
    interruttore = str(dati.get("interruttore") or "").strip() or None
    grezzi = dati.get("termostati") or []
    if isinstance(grezzi, str):
        grezzi = [grezzi]
    termostati: list[str] = []
    for voce in grezzi:
        voce = str(voce or "").strip()
        if voce and voce not in termostati:
            termostati.append(voce)
    return {"nome": nome, "circuito": circuito, "interruttore": interruttore, "termostati": termostati}


def nomi_pompe(titoli: Iterable[str | None]) -> list[str]:
    """I nomi delle pompe come si mostrano: il titolo, o «Pompa N» se e' vuoto.

    «Rinomina» nel menu della sottovoce non passa dal modulo e accetta anche un
    nome vuoto. Il nome di riserva prende il primo numero, dalla posizione della
    pompa in poi, che non sia gia' il nome di un'altra: niente doppioni.
    """
    puliti = [str(t or "").strip() for t in titoli]
    usati = {nome.casefold() for nome in puliti if nome}
    nomi: list[str] = []
    for posizione, nome in enumerate(puliti, start=1):
        if not nome:
            numero_riserva = posizione
            while f"pompa {numero_riserva}" in usati:
                numero_riserva += 1
            nome = f"Pompa {numero_riserva}"
            usati.add(nome.casefold())
        nomi.append(nome)
    return nomi


def errori_pompa(pompa: Mapping[str, Any], altri_nomi: Iterable[str] = ()) -> dict[str, str]:
    """Gli errori del modulo di una pompa (vuoto se va bene).

    Il nome e' libero ma non ripetuto nella stessa centrale: due «Giorno» darebbero
    due entita' indistinguibili. Serve almeno una fonte, termostati o interruttore,
    altrimenti la pompa non saprebbe mai dire niente.
    """
    nome = str(pompa.get("nome") or "").strip()
    if not nome:
        return {"nome": "nome_vuoto"}
    if nome.casefold() in {str(n).strip().casefold() for n in altri_nomi}:
        return {"nome": "nome_ripetuto"}
    if not pompa.get("termostati") and not pompa.get("interruttore"):
        return {"base": "nessuna_fonte"}
    return {}


def dati_pompa(pompa: Mapping[str, Any]) -> dict[str, Any]:
    """Cio' che si salva nella sottovoce: il nome va nel titolo, non nei dati."""
    dati: dict[str, Any] = {"circuito": pompa["circuito"], "termostati": list(pompa["termostati"])}
    if pompa.get("interruttore"):
        dati["interruttore"] = pompa["interruttore"]
    return dati


def rinomina_pompa(dati: Mapping[str, Any], vecchio: str, nuovo: str) -> dict[str, Any] | None:
    """I dati di una pompa con un id rinominato, o None se non la riguarda."""
    if not vecchio or not nuovo or vecchio == nuovo:
        return None
    termostati = list(dati.get("termostati") or [])
    interruttore = dati.get("interruttore")
    if vecchio not in termostati and interruttore != vecchio:
        return None
    nuovi = dict(dati)
    nuovi["termostati"] = [nuovo if voce == vecchio else voce for voce in termostati]
    if interruttore == vecchio:
        nuovi["interruttore"] = nuovo
    return nuovi
