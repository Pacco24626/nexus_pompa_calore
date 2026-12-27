"""Prove a tavolino del config flow e del flusso delle opzioni.

    python tests/test_config_flow.py
"""

from __future__ import annotations

import asyncio

import finto_ha  # noqa: F401
from finto_ha import Banco, Entry, Hass, section

from finto_ha import ConfigSubentry

from nexus_pompa_calore.config_flow import NexusPompaCaloreConfigFlow, NexusPompaCaloreOptionsFlow, PompaZonaFlow

b = Banco("CONFIG FLOW")

PDC = "sensor.pompa_di_calore_pdc_"
VERE = {
    "mandata": f"{PDC}temp_mandata",
    "ritorno": f"{PDC}temp_ritorno",
    "esterna": f"{PDC}temp_esterna",
    "accumulo": f"{PDC}temp_accumulo_acs",
    "portata": f"{PDC}portata_acqua",
    "frequenza": f"{PDC}frequenza_compressore",
    "compressore": "binary_sensor.pompa_di_calore_pdc_compressore_in_marcia",
    "sbrinamento": "binary_sensor.pompa_di_calore_pdc_sbrinamento_attivo",
    "cop_riscaldamento": f"{PDC}cop_riscaldamento",
    "cop_sanitario": f"{PDC}cop_sanitario",
    "boost": "switch.pompa_di_calore_pdc_forzatura_acs_boost",
    "vacanza": "switch.pompa_di_calore_pdc_modalita_vacanza_2",
    "guasto": "binary_sensor.centrale_tecnoalarm_guasto_pdc",
}


def hass_vero():
    hass = Hass()
    for entity_id in VERE.values():
        hass.stati.imposta(entity_id, "0")
    hass.stati.imposta("light.salotto", "off")
    # Un'entita' della stessa integrazione, gia' configurata: non va proposta.
    hass.stati.imposta("sensor.vecchia_temp_mandata", "30")
    hass.registro.aggiungi("sensor.vecchia_temp_mandata", "nexus_pompa_calore")
    return hass


def campi(schema):
    """Le chiavi di primo livello per nome, e le sezioni col loro contenuto."""
    return {str(k): (k, v) for k, v in schema.items()}


def suggerito(risultato, sezione, voce):
    _, sez = campi(risultato["schema"])[sezione]
    for chiave in sez.schema:
        if str(chiave) == voce:
            return (chiave.description or {}).get("suggested_value")
    raise KeyError(voce)


def marcatore(risultato, sezione, voce):
    _, sez = campi(risultato["schema"])[sezione]
    return next(k for k in sez.schema if str(k) == voce)


async def main():
    b.sezione("1. Apertura del modulo")
    flusso = NexusPompaCaloreConfigFlow()
    flusso.hass = hass_vero()
    r = await flusso.async_step_user()
    c = campi(r["schema"])
    b.v("modulo utente", r["type"] == "form" and r["step_id"] == "user")
    b.v("nome proposto «Centrale Termica»", c["nome"][0].default == "Centrale Termica")
    b.v("tre sezioni", all(isinstance(c[s][1], section) for s in ("temperature", "funzionamento", "altro")))
    b.v("la sezione «altro» parte chiusa, le altre aperte",
        c["altro"][1].options["collapsed"] and not c["temperature"][1].options["collapsed"])
    b.v("mandata proposta dal nome", suggerito(r, "temperature", "mandata") == VERE["mandata"])
    b.v("un'entita' creata da questa integrazione non viene proposta",
        suggerito(r, "temperature", "mandata") != "sensor.vecchia_temp_mandata")
    b.v("guasto proposto dalla centrale d'allarme", suggerito(r, "altro", "guasto") == VERE["guasto"])
    b.v("mandata obbligatoria, esterna facoltativa",
        type(marcatore(r, "temperature", "mandata")).__name__ == "Required"
        and type(marcatore(r, "temperature", "esterna")).__name__ == "Optional")
    selettore = c["temperature"][1].schema[marcatore(r, "temperature", "mandata")]
    b.v("il selettore della mandata cerca solo sensori", selettore.config["domain"] == ["sensor"])
    selettore = c["altro"][1].schema[marcatore(r, "altro", "boost")]
    b.v("il boost accetta switch e input_boolean", {"switch", "input_boolean"} <= set(selettore.config["domain"]))

    b.sezione("2. Invio")
    modulo = {
        "nome": "  PdC Hisense ",
        "temperature": {"mandata": VERE["mandata"], "ritorno": VERE["ritorno"], "esterna": ""},
        "funzionamento": {"portata": VERE["portata"], "compressore": VERE["compressore"]},
        "altro": {},
    }
    r = await flusso.async_step_user(modulo)
    b.v("voce creata", r["type"] == "create_entry")
    b.v("titolo ripulito dagli spazi", r["title"] == "PdC Hisense")
    b.v("nei dati le entita' in piano, senza vuoti", r["data"] == {"entita": {
        "mandata": VERE["mandata"], "ritorno": VERE["ritorno"], "portata": VERE["portata"], "compressore": VERE["compressore"]}})
    flusso = NexusPompaCaloreConfigFlow()
    flusso.hass = hass_vero()
    r = await flusso.async_step_user({"nome": "", "temperature": {"mandata": VERE["mandata"], "ritorno": VERE["ritorno"]}})
    b.v("nome vuoto: quello predefinito", r["title"] == "Centrale Termica")

    b.sezione("3. Errori")
    flusso = NexusPompaCaloreConfigFlow()
    flusso.hass = hass_vero()
    r = await flusso.async_step_user({"nome": "Doppia", "temperature": {"mandata": VERE["mandata"], "ritorno": VERE["mandata"]}})
    b.v("stessa entita' su due voci: il modulo torna con l'errore", r["type"] == "form" and r["errors"] == {"base": "entita_ripetuta"})
    b.v("il nome scritto resta", campi(r["schema"])["nome"][0].default == "Doppia")
    b.v("le scelte fatte restano, non le proposte", suggerito(r, "funzionamento", "portata") is None)
    r = await flusso.async_step_user({"nome": "X", "temperature": {"mandata": VERE["mandata"]}})
    b.v("manca il ritorno: errore", r["errors"] == {"base": "mancano_obbligatorie"})

    b.sezione("4. Opzioni")
    voce = Entry({"entita": {"mandata": VERE["mandata"], "ritorno": VERE["ritorno"], "portata": VERE["portata"]}})
    opzioni = NexusPompaCaloreOptionsFlow()
    opzioni.config_entry = voce
    r = await opzioni.async_step_init()
    c = campi(r["schema"])
    b.v("le entita' attuali sono precompilate", suggerito(r, "funzionamento", "portata") == VERE["portata"])
    b.v("una voce non collegata resta vuota (niente proposte a sorpresa)", suggerito(r, "altro", "guasto") is None)
    b.v("nelle opzioni tutte le sezioni sono aperte", not c["altro"][1].options["collapsed"])
    b.v("c'e' la sezione dell'animazione, chiusa", c["animazione"][1].options["collapsed"])
    riferimento = next(iter(c["animazione"][1].schema))
    b.v("fondo scala predefinito 20 L/min", riferimento.default == 20.0)
    r = await opzioni.async_step_init({
        "temperature": {"mandata": VERE["mandata"], "ritorno": VERE["ritorno"]},
        "funzionamento": {},
        "altro": {"guasto": VERE["guasto"]},
        "animazione": {"riferimento": 30},
    })
    b.v("opzioni salvate: entita' cambiate e fondo scala", r["type"] == "create_entry" and r["data"] == {
        "entita": {"mandata": VERE["mandata"], "ritorno": VERE["ritorno"], "guasto": VERE["guasto"]},
        "riferimento": 30.0})
    voce.options = r["data"]
    opzioni = NexusPompaCaloreOptionsFlow()
    opzioni.config_entry = voce
    r = await opzioni.async_step_init()
    b.v("riaprendo, valgono le opzioni e non i dati iniziali",
        suggerito(r, "funzionamento", "portata") is None and suggerito(r, "altro", "guasto") == VERE["guasto"])
    b.v("e il fondo scala salvato", next(iter(campi(r["schema"])["animazione"][1].schema)).default == 30.0)
    r = await opzioni.async_step_init({"temperature": {"mandata": VERE["mandata"]}, "animazione": {"riferimento": 25}})
    b.v("anche nelle opzioni mandata e ritorno sono obbligatorie", r["type"] == "form" and r["errors"] == {"base": "mancano_obbligatorie"})

    b.sezione("5. Pompe di zona: le sottovoci")
    tipi = NexusPompaCaloreConfigFlow.async_get_supported_subentry_types(None)
    b.v("la centrale offre un solo tipo di sottovoce, la pompa di zona",
        list(tipi) == ["pompa_zona"] and tipi["pompa_zona"] is PompaZonaFlow)

    giorno = ConfigSubentry("sv_giorno", "Giorno", {"circuito": "riscaldamento", "termostati": ["climate.salotto"], "interruttore": "switch.rele_giorno"})
    centrale = Entry({"entita": {}}, subentries={"sv_giorno": giorno})

    flusso = PompaZonaFlow(centrale)
    r = await flusso.async_step_user()
    c = campi(r["schema"])
    b.v("modulo nuova pompa", r["type"] == "form" and r["step_id"] == "user")
    b.v("campi: nome, circuito, termostati, interruttore", list(c) == ["nome", "circuito", "termostati", "interruttore"])
    b.v("il nome e' obbligatorio e parte vuoto (nessun nome fisso)",
        type(c["nome"][0]).__name__ == "Required" and c["nome"][0].description is None)
    b.v("circuito predefinito: riscaldamento", c["circuito"][0].default == "riscaldamento")
    b.v("termostati: solo climate, quanti se ne vogliono",
        c["termostati"][1].config["domain"] == "climate" and c["termostati"][1].config["multiple"] is True)
    b.v("termostati e interruttore sono facoltativi",
        type(c["termostati"][0]).__name__ == "Optional" and type(c["interruttore"][0]).__name__ == "Optional")
    b.v("l'interruttore accetta anche luci e sensori binari (i rele' si presentano cosi')",
        {"switch", "light", "binary_sensor", "input_boolean"} == set(c["interruttore"][1].config["domain"]))

    r = await flusso.async_step_user({"nome": " Notte ", "circuito": "riscaldamento",
                                      "termostati": ["climate.camera", "climate.cameretta_1", "climate.cameretta_2", "climate.bagno_primo_piano"]})
    b.v("pompa creata col nome scelto, ripulito", r["type"] == "create_entry" and r["title"] == "Notte")
    b.v("quattro termostati, nessun interruttore nei dati",
        r["data"] == {"circuito": "riscaldamento", "termostati": ["climate.camera", "climate.cameretta_1", "climate.cameretta_2", "climate.bagno_primo_piano"]})
    r = await flusso.async_step_user({"nome": "Ricircolo", "circuito": "ricircolo", "interruttore": "switch.presa_ricircolo"})
    b.v("solo interruttore va bene: ricircolo senza termostati",
        r["type"] == "create_entry" and r["data"] == {"circuito": "ricircolo", "termostati": [], "interruttore": "switch.presa_ricircolo"})

    r = await flusso.async_step_user({"nome": "giorno", "termostati": ["climate.studio"]})
    b.v("nome gia' usato da un'altra pompa: errore sul nome", r["type"] == "form" and r["errors"] == {"nome": "nome_ripetuto"})
    b.v("e il modulo torna con quello che si era scritto", campi(r["schema"])["termostati"][0].description == {"suggested_value": ["climate.studio"]})
    r = await flusso.async_step_user({"nome": "Garage"})
    b.v("senza termostati ne' interruttore: errore", r["errors"] == {"base": "nessuna_fonte"})

    b.sezione("6. Pompe di zona: modificare")
    flusso = PompaZonaFlow(centrale, "sv_giorno")
    r = await flusso.async_step_reconfigure()
    c = campi(r["schema"])
    b.v("modulo di modifica precompilato col nome attuale", r["step_id"] == "reconfigure" and c["nome"][0].description == {"suggested_value": "Giorno"})
    b.v("e coi termostati e l'interruttore attuali",
        c["termostati"][0].description == {"suggested_value": ["climate.salotto"]}
        and c["interruttore"][0].description == {"suggested_value": "switch.rele_giorno"})
    r = await flusso.async_step_reconfigure({"nome": "Giorno", "circuito": "riscaldamento",
                                             "termostati": ["climate.salotto", "climate.studio", "climate.bagno_piano_terra"]})
    b.v("salvare col proprio nome non e' un nome ripetuto", r["type"] == "abort" and r["reason"] == "reconfigure_successful")
    b.v("la modifica porta i tre termostati e toglie l'interruttore svuotato",
        r["data"] == {"circuito": "riscaldamento", "termostati": ["climate.salotto", "climate.studio", "climate.bagno_piano_terra"]}
        and r["subentry"] is giorno)
    r = await flusso.async_step_reconfigure({"nome": "Zona giorno", "termostati": ["climate.salotto"]})
    b.v("il nome si puo' cambiare: va nel titolo", r["title"] == "Zona giorno")

    b.sezione("7. Doppioni nati da «Rinomina» (che non passa dal modulo)")
    doppia = ConfigSubentry("sv_doppia", "giorno ", {"circuito": "riscaldamento", "termostati": ["climate.studio"]})
    centrale_doppia = Entry({"entita": {}}, subentries={"sv_giorno": giorno, "sv_doppia": doppia})
    flusso = PompaZonaFlow(centrale_doppia, "sv_doppia")
    r = await flusso.async_step_reconfigure({"nome": "giorno", "termostati": ["climate.studio", "climate.garage"]})
    b.v("chi tiene il proprio nome si puo' sempre modificare, anche se un'altra si chiama uguale",
        r["type"] == "abort" and r["data"]["termostati"] == ["climate.studio", "climate.garage"])
    r = await flusso.async_step_reconfigure({"nome": "Notte vecchia", "termostati": ["climate.studio"]})
    b.v("e un nome nuovo resta controllato come prima", r["type"] == "abort" and r["title"] == "Notte vecchia")
    flusso = PompaZonaFlow(centrale_doppia, "sv_giorno")
    r = await flusso.async_step_reconfigure({"nome": "Giorno", "termostati": ["climate.salotto"]})
    b.v("vale per tutte e due le omonime", r["type"] == "abort")
    flusso = PompaZonaFlow(centrale_doppia)
    r = await flusso.async_step_user({"nome": "GIORNO", "termostati": ["climate.salotto"]})
    b.v("una pompa NUOVA col nome di un'altra resta rifiutata", r["errors"] == {"nome": "nome_ripetuto"})
    notte = ConfigSubentry("sv_notte", "Notte", {"circuito": "riscaldamento", "termostati": ["climate.camera"]})
    centrale_tre = Entry({"entita": {}}, subentries={"sv_giorno": giorno, "sv_notte": notte})
    flusso = PompaZonaFlow(centrale_tre, "sv_notte")
    r = await flusso.async_step_reconfigure({"nome": "giorno", "termostati": ["climate.camera"]})
    b.v("in «Modifica» dare a una pompa il nome di un'altra resta rifiutato", r["errors"] == {"nome": "nome_ripetuto"})
    vuota = ConfigSubentry("sv_vuota", "", {"circuito": "riscaldamento", "termostati": ["climate.box"]})
    centrale_vuota = Entry({"entita": {}}, subentries={"sv_giorno": giorno, "sv_vuota": vuota})
    flusso = PompaZonaFlow(centrale_vuota)
    r = await flusso.async_step_user({"nome": "Pompa 2", "termostati": ["climate.studio"]})
    b.v("una pompa senza nome si mostra «Pompa 2»: una nuova non puo' chiamarsi cosi'", r["errors"] == {"nome": "nome_ripetuto"})


asyncio.run(main())
b.fine()
