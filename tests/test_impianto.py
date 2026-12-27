"""Prove a tavolino dell'impianto e dei sensori, su un Home Assistant finto.

    python tests/test_impianto.py
"""

from __future__ import annotations

import asyncio

import finto_ha
from finto_ha import Banco, Entry, Hass

from nexus_pompa_calore.const import STATI
from nexus_pompa_calore.impianto import Impianto
from nexus_pompa_calore.sensor import MappaSensor, SaltoTermicoSensor, StatoSensor

b = Banco("IMPIANTO")

PDC = "sensor.pompa_di_calore_pdc_"
ENTITA = {
    "mandata": f"{PDC}temp_mandata",
    "ritorno": f"{PDC}temp_ritorno",
    "portata": f"{PDC}portata_acqua",
    "compressore": "binary_sensor.pompa_di_calore_pdc_compressore_in_marcia",
    "sbrinamento": "binary_sensor.pompa_di_calore_pdc_sbrinamento_attivo",
}


def prepara():
    hass = Hass()
    hass.stati.imposta(ENTITA["mandata"], "29.5")
    hass.stati.imposta(ENTITA["ritorno"], "28.5")
    hass.stati.imposta(ENTITA["portata"], "0")
    hass.stati.imposta(ENTITA["compressore"], "off")
    hass.stati.imposta(ENTITA["sbrinamento"], "off")
    hass.stati.imposta("light.salotto", "off")
    # In Home Assistant un'entita' MQTT ha anche una voce nel registro: e' da li'
    # che si capisce se e' stata ritirata davvero o se semplicemente non ha
    # ancora uno stato.
    for entity_id in (*ENTITA.values(), "light.salotto"):
        hass.registro.aggiungi(entity_id, "mqtt")
    entry = Entry({"entita": dict(ENTITA)}, title="Centrale Termica", entry_id="pdc1")
    return hass, entry


async def main():
    b.sezione("1. Avvio")
    hass, entry = prepara()
    impianto = Impianto(hass, entry)
    await impianto.async_start()
    b.v("stato iniziale: fermo", impianto.derivate["stato"] == "fermo")
    b.v("salto termico iniziale: 1,0", impianto.derivate["salto_termico"] == 1.0)
    b.v("ascolta solo le entita' collegate (uno ascoltatore, cinque id)",
        len(hass.stati.ascoltatori) == 1 and hass.stati.ascoltatori[0][0] == set(ENTITA.values()))
    b.v("ascolta le rinomine del registro", any(t == finto_ha.EVENT_ENTITY_REGISTRY_UPDATED for t, _ in hass.bus.ascoltatori))

    b.sezione("2. Sensori")
    mappa, stato, salto = MappaSensor(impianto), StatoSensor(impianto), SaltoTermicoSensor(impianto)
    for sensore in (mappa, stato, salto):
        await sensore.async_added_to_hass()
    attributi = mappa.extra_state_attributes
    b.v("la mappa dice il suo ruolo", attributi["ruolo"] == "mappa_pompa_calore")
    b.v("la mappa porta il nome della voce", attributi["nome"] == "Centrale Termica")
    b.v("la mappa porta le entita' collegate", attributi["entita"] == ENTITA)
    b.v("fondo scala predefinito: 20 L/min", attributi["opzioni"] == {"riferimento": 20.0})
    b.v("la mappa porta i valori calcolati", attributi["derivate"] == {"stato": "fermo", "salto_termico": 1.0})
    b.v("stato della mappa: quante entita' collegate", mappa.native_value == 5)
    b.v("gli attributi sono oggetti nuovi a ogni lettura",
        mappa.extra_state_attributes["entita"] is not attributi["entita"]
        and mappa.extra_state_attributes["derivate"] is not attributi["derivate"])
    b.v("unique_id legati alla voce", {mappa.unique_id, stato.unique_id, salto.unique_id} == {"pdc1_mappa", "pdc1_stato", "pdc1_salto_termico"})
    b.v("lo stato e' un elenco chiuso", stato.device_class == "enum" and stato._attr_options == STATI)
    b.v("il salto termico ha la classe delle differenze di temperatura", salto.device_class == "temperature_delta")
    b.v("il salto termico si legge dal sensore", salto.native_value == 1.0)
    b.v("icona dello stato fermo", stato.icon == "mdi:heat-pump-outline")

    b.sezione("3. La macchina parte")
    scritture = stato.scritture if hasattr(stato, "scritture") else 0
    hass.stati.imposta(ENTITA["compressore"], "on")
    b.v("compressore acceso: in marcia", stato.native_value == "in_marcia")
    b.v("i sensori vengono riscritti", getattr(stato, "scritture", 0) == scritture + 1)
    hass.stati.imposta(ENTITA["mandata"], "52.4")
    hass.stati.imposta(ENTITA["ritorno"], "45.1")
    b.v("il salto termico segue le temperature", salto.native_value == 7.3)
    riscritte = getattr(mappa, "scritture", 0)
    hass.stati.imposta(ENTITA["portata"], "13.6")
    b.v("un cambio che non muove i calcolati non riscrive nulla", getattr(mappa, "scritture", 0) == riscritte)
    hass.stati.imposta("light.salotto", "on")
    b.v("un'entita' estranea non riscrive nulla", getattr(mappa, "scritture", 0) == riscritte)

    b.sezione("4. Sbrinamento e letture perse")
    hass.stati.imposta(ENTITA["sbrinamento"], "on")
    b.v("sbrinamento", stato.native_value == "sbrinamento")
    b.v("icona dello sbrinamento", stato.icon == "mdi:snowflake-melt")
    hass.stati.imposta(ENTITA["sbrinamento"], "off")
    hass.stati.imposta(ENTITA["compressore"], "unavailable")
    b.v("compressore non disponibile: decide la portata", stato.native_value == "in_marcia")
    hass.stati.imposta(ENTITA["ritorno"], "unavailable")
    b.v("ritorno non disponibile: salto termico sconosciuto", salto.native_value is None)

    b.sezione("5. Rinomina di un'entita' collegata")
    hass.bus.spara(finto_ha.EVENT_ENTITY_REGISTRY_UPDATED, {"action": "update", "entity_id": "sensor.ritorno_nuovo", "old_entity_id": ENTITA["ritorno"], "changes": {}})
    b.v("la voce viene aggiornata una volta", len(hass.config_entries.aggiornamenti) == 1)
    b.v("il nuovo id finisce nelle opzioni", entry.options["entita"]["ritorno"] == "sensor.ritorno_nuovo")
    b.v("le altre entita' restano", entry.options["entita"]["mandata"] == ENTITA["mandata"])
    hass.bus.spara(finto_ha.EVENT_ENTITY_REGISTRY_UPDATED, {"action": "update", "entity_id": "light.cucina", "old_entity_id": "light.salotto", "changes": {}})
    b.v("la rinomina di un'entita' estranea non tocca la voce", len(hass.config_entries.aggiornamenti) == 1)
    hass.bus.spara(finto_ha.EVENT_ENTITY_REGISTRY_UPDATED, {"action": "update", "entity_id": ENTITA["mandata"], "changes": {"name": "x"}})
    b.v("un cambio di nome senza nuovo id non tocca la voce", len(hass.config_entries.aggiornamenti) == 1)

    b.sezione("6. Opzioni e arresto")
    entry.options = {**entry.options, "riferimento": 35}
    b.v("il fondo scala delle opzioni arriva alla card", mappa.extra_state_attributes["opzioni"] == {"riferimento": 35.0})
    entry.options = {**entry.options, "riferimento": "rotto"}
    b.v("un fondo scala illeggibile torna al predefinito", mappa.extra_state_attributes["opzioni"] == {"riferimento": 20.0})
    await impianto.async_stop()
    b.v("all'arresto nessun ascoltatore resta attaccato", not hass.stati.ascoltatori and not hass.bus.ascoltatori)
    for sensore in (mappa, stato, salto):
        sensore.rimuovi()
    b.v("e i sensori si staccano dall'impianto", not impianto._ascoltatori)

    b.sezione("7. Impianto con le sole obbligatorie")
    hass2 = Hass()
    hass2.stati.imposta("sensor.m", "40")
    hass2.stati.imposta("sensor.r", "35")
    minimo = Impianto(hass2, Entry({"entita": {"mandata": "sensor.m", "ritorno": "sensor.r"}}))
    await minimo.async_start()
    b.v("salto termico calcolato", minimo.derivate["salto_termico"] == 5.0)
    b.v("stato sconosciuto: niente di cui fidarsi", minimo.derivate["stato"] is None)

    b.sezione("8. Entita' ritirate dal gateway (0.8.62)")
    # Dalla 0.8.62 il gateway pubblica solo le grandezze che l'impianto
    # alimenta e ritira le altre: con un collegamento al cloud restano quattro
    # entita' su dodici. L'elenco pero' sta nella NOSTRA configurazione, e
    # continuerebbe a puntare al vuoto senza dire niente a nessuno.
    hass, entry = prepara()
    impianto = Impianto(hass, entry)
    await impianto.async_start()
    b.v("impianto intero: nessun avviso", not hass.avvisi.aperti)

    hass.registro.async_remove(ENTITA["portata"])
    hass.bus.spara(finto_ha.EVENT_ENTITY_REGISTRY_UPDATED,
                   {"action": "remove", "entity_id": ENTITA["portata"]})
    aperti = list(hass.avvisi.aperti.items())
    b.v("entita' ritirata: si apre un avviso di riparazione", len(aperti) == 1)
    dati = aperti[0][1] if aperti else {}
    b.v("l'avviso dice quale voce, di quale impianto, ed e' un avvertimento",
        dati.get("translation_key") == "entita_sparite"
        and dati.get("translation_placeholders", {}).get("voci") == "portata"
        and dati.get("translation_placeholders", {}).get("nome") == "Centrale Termica"
        and dati.get("severity") == "warning"
        and dati.get("is_fixable") is False)
    b.v("ma la configurazione non si sgancia da sola: decide chi ha installato",
        impianto.entita.get("portata") == ENTITA["portata"])

    hass.registro.aggiungi(ENTITA["portata"], "mqtt")
    hass.bus.spara(finto_ha.EVENT_ENTITY_REGISTRY_UPDATED,
                   {"action": "create", "entity_id": ENTITA["portata"]})
    b.v("entita' tornata: l'avviso si chiude da solo", not hass.avvisi.aperti)

    # Controllo che discrimina: senza STATO ma con la voce nel registro non e'
    # una sparizione. All'avvio di Home Assistant capita di continuo - MQTT che
    # non e' ancora pronto - e un avviso li' insegnerebbe a ignorare gli avvisi.
    hass, entry = prepara()
    hass.stati._stati.pop(ENTITA["portata"], None)
    senza_stato = Impianto(hass, entry)
    await senza_stato.async_start()
    b.v("senza stato ma nel registro: nessun avviso", not hass.avvisi.aperti)

    # Il ritiro puo' essere successo mentre Home Assistant era spento: all'avvio
    # non c'e' nessun evento da aspettare, si guarda e basta.
    hass, entry = prepara()
    hass.registro.async_remove(ENTITA["compressore"])
    spenta = Impianto(hass, entry)
    await spenta.async_start()
    b.v("sparita a Home Assistant spento: l'avviso c'e' lo stesso",
        len(hass.avvisi.aperti) == 1)

    # Controllo di sanita': un rinomino non e' una sparizione.
    hass, entry = prepara()
    rinominata = Impianto(hass, entry)
    await rinominata.async_start()
    hass.registro.entities.pop(ENTITA["ritorno"], None)
    hass.registro.aggiungi("sensor.ritorno_nuovo", "mqtt")
    hass.bus.spara(finto_ha.EVENT_ENTITY_REGISTRY_UPDATED,
                   {"action": "update", "entity_id": "sensor.ritorno_nuovo",
                    "old_entity_id": ENTITA["ritorno"], "changes": {}})
    b.v("rinomino: nessun avviso, e il collegamento segue il nome nuovo",
        not hass.avvisi.aperti
        and entry.options.get("entita", {}).get("ritorno") == "sensor.ritorno_nuovo")

    await pompe_di_zona()


def termostato(hass, entity_id, azione, attuale=None, voluta=None, modo="heat"):
    """Un termostato come lo pubblica l'integrazione Vimar By-me (letto a Sandri)."""
    attributi = {"hvac_action": azione}
    if attuale is not None:
        attributi["current_temperature"] = attuale
    if voluta is not None:
        attributi["temperature"] = voluta
    hass.stati.imposta(entity_id, "off" if azione == "off" else modo, attributi)


async def pompe_di_zona():
    from finto_ha import ConfigSubentry

    from nexus_pompa_calore.binary_sensor import PompaInFunzione, async_setup_entry
    from nexus_pompa_calore.const import RITARDO_AVVISO

    b.sezione("9. Pompe di zona: i gruppi di Sandri")
    hass, entry = prepara()
    giorno = ["climate.salotto", "climate.studio", "climate.bagno_piano_terra"]
    notte = ["climate.camera_matrimoniale", "climate.cameretta_1", "climate.cameretta_2", "climate.bagno_primo_piano"]
    termostato(hass, "climate.salotto", "heating", 17.5, 18)
    termostato(hass, "climate.studio", "off", 14.6, 4)
    termostato(hass, "climate.bagno_piano_terra", "idle", 16.5, 16)
    for entity_id in notte:
        termostato(hass, entity_id, "off", 14.2, 4)
    termostato(hass, "climate.garage", "off", 11.6, 4)
    hass.stati.imposta("switch.rele_notte", "off")
    for entity_id in (*giorno, *notte, "climate.garage", "switch.rele_notte"):
        hass.registro.aggiungi(entity_id, "vimar_byme_plus")
    entry.subentries = {
        "sv_giorno": ConfigSubentry("sv_giorno", "Giorno", {"circuito": "riscaldamento", "termostati": list(giorno)}),
        "sv_notte": ConfigSubentry("sv_notte", "Notte", {"circuito": "riscaldamento", "termostati": list(notte), "interruttore": "switch.rele_notte"}),
        "sv_garage": ConfigSubentry("sv_garage", "Garage", {"circuito": "riscaldamento", "termostati": ["climate.garage"]}),
        "sv_altro": ConfigSubentry("sv_altro", "Non e' una pompa", {}, subentry_type="altro_tipo"),
    }
    tempo = [1000.0]
    impianto = Impianto(hass, entry)
    impianto._orologio = lambda: tempo[0]
    await impianto.async_start()

    b.v("tre pompe, nell'ordine in cui sono state aggiunte; le altre sottovoci si ignorano",
        [nome for _, nome, _ in impianto.pompe] == ["Giorno", "Notte", "Garage"])
    ascoltati = hass.stati.ascoltatori[0][0]
    b.v("ascolta anche i termostati e il rele' delle pompe",
        set(giorno) | set(notte) | {"climate.garage", "switch.rele_notte"} <= ascoltati)
    g = impianto.pompe_stato["sv_giorno"]
    b.v("Giorno stimata in funzione: il Salotto chiama", g["in_funzione"] is True and g["fonte"] == "stima")
    b.v("chi chiama e' proprio il Salotto (l'idle del bagno non conta)", g["chiamano_ids"] == ["climate.salotto"])
    n = impianto.pompe_stato["sv_notte"]
    b.v("Notte segue il suo rele': ferma, nessun avviso", n["in_funzione"] is False and n["fonte"] == "interruttore" and not n["avviso"])
    b.v("Garage spento: ferma", impianto.pompe_stato["sv_garage"]["in_funzione"] is False)

    b.sezione("10. Il rele' che non parte: l'avviso matura col tempo")
    mappa_scritture = []
    impianto.async_add_listener(lambda: mappa_scritture.append(1))
    termostato(hass, "climate.cameretta_1", "heating", 18.1, 20)
    n = impianto.pompe_stato["sv_notte"]
    b.v("la Cameretta 1 chiama e il rele' e' spento: incongruenza, ma ancora nessun avviso",
        n["incongruenza"] is True and n["avviso"] is False)
    b.v("un timer torna a guardare quando il ritardo e' passato",
        len(hass.timer) == 1 and hass.timer[0][0] >= RITARDO_AVVISO)
    tempo[0] += 30
    termostato(hass, "climate.cameretta_1", "heating", 18.2, 20)
    b.v("dopo 30 s ancora niente, e non si accumulano timer", not impianto.pompe_stato["sv_notte"]["avviso"] and len(hass.timer) == 1)
    tempo[0] += RITARDO_AVVISO
    prima = len(mappa_scritture)
    hass.scatta_timer()
    b.v("passato il ritardo il timer fa scattare l'avviso, e la card lo sa",
        impianto.pompe_stato["sv_notte"]["avviso"] is True and len(mappa_scritture) > prima)
    hass.stati.imposta("switch.rele_notte", "on")
    n = impianto.pompe_stato["sv_notte"]
    b.v("il rele' si chiude: in funzione, avviso e incongruenza spariscono",
        n["in_funzione"] is True and not n["avviso"] and not n["incongruenza"])
    hass.stati.imposta("switch.rele_notte", "off")
    b.v("una nuova incongruenza riparte da zero (niente avviso immediato)", not impianto.pompe_stato["sv_notte"]["avviso"])
    hass.stati.imposta("switch.rele_notte", "on")
    b.v("rele' richiuso in tempo: il timer viene annullato", not hass.timer)

    b.sezione("11. Cosa arriva alla card e al sensore")
    hass.registro.aggiungi("binary_sensor.giorno_in_funzione", "nexus_pompa_calore", "pdc1_sv_giorno_in_funzione")
    pompe = impianto.attributi["pompe"]
    b.v("la mappa porta le tre pompe, in ordine", [p["nome"] for p in pompe] == ["Giorno", "Notte", "Garage"])
    p = pompe[0]
    b.v("per ogni pompa: circuito, termostati, chi chiama, stato e fonte",
        p["circuito"] == "riscaldamento" and p["termostati"] == giorno and p["chiamano"] == ["climate.salotto"]
        and p["in_funzione"] is True and p["fonte"] == "stima" and p["avviso"] is False)
    b.v("e l'entita' del suo sensore, presa dal registro", p["entita"] == "binary_sensor.giorno_in_funzione")
    b.v("Notte porta il suo rele'", pompe[1]["interruttore"] == "switch.rele_notte")
    b.v("una lista nuova a ogni lettura (HA confronta in superficie)", impianto.attributi["pompe"] is not pompe)

    aggiunte = []

    def raccogli(entita, config_subentry_id=None):
        aggiunte.append((config_subentry_id, entita))

    hass.data["nexus_pompa_calore"] = {entry.entry_id: impianto}
    await async_setup_entry(hass, entry, raccogli)
    b.v("un sensore per pompa, ognuno attaccato alla sua sottovoce",
        [sv for sv, _ in aggiunte] == ["sv_giorno", "sv_notte", "sv_garage"])
    sensore = aggiunte[0][1][0]
    b.v("id univoco legato alla sottovoce, non al nome", sensore.unique_id == "pdc1_sv_giorno_in_funzione")
    b.v("un dispositivo per pompa, col nome scelto (senza via_device, deprecato da HA 2026.9)",
        sensore._attr_device_info["name"] == "Giorno" and "via_device" not in sensore._attr_device_info)
    b.v("classe «in funzione»", sensore.device_class == "running")
    b.v("acceso quando la pompa gira, con la fonte negli attributi",
        sensore.is_on is True and sensore.extra_state_attributes["fonte"] == "stima")
    garage = aggiunte[2][1][0]
    b.v("Garage spento: is_on falso, icona della pompa ferma", garage.is_on is False and garage.icon == "mdi:pump-off")
    await sensore.async_added_to_hass()
    termostato(hass, "climate.salotto", "idle", 18.1, 18)
    b.v("il Salotto smette di chiamare: Giorno si ferma e il sensore si riscrive",
        sensore.is_on is False and sensore.__dict__.get("scritture", 0) >= 1)

    b.sezione("12. Termostati rinominati o tolti")
    hass.bus.spara(finto_ha.EVENT_ENTITY_REGISTRY_UPDATED,
                   {"action": "update", "entity_id": "climate.soggiorno", "old_entity_id": "climate.salotto", "changes": {}})
    b.v("il termostato rinominato si segue dentro la sua pompa, e solo li'",
        hass.config_entries.sottovoci_aggiornate[-1] == ("sv_giorno", {"circuito": "riscaldamento",
            "termostati": ["climate.soggiorno", "climate.studio", "climate.bagno_piano_terra"]})
        and len(hass.config_entries.sottovoci_aggiornate) == 1)
    hass.registro.async_remove("climate.garage")
    hass.stati._stati.pop("climate.garage")
    hass.bus.spara(finto_ha.EVENT_ENTITY_REGISTRY_UPDATED, {"action": "remove", "entity_id": "climate.garage"})
    avviso = next(iter(hass.avvisi.aperti.values()), {})
    b.v("un termostato tolto davvero si dice, col nome della pompa",
        "Garage: climate.garage" in avviso.get("translation_placeholders", {}).get("voci", ""))
    hass.stati.imposta("switch.yaml_senza_registro", "on")
    entry.subentries["sv_r"] = ConfigSubentry("sv_r", "Ricircolo", {"circuito": "ricircolo", "termostati": [], "interruttore": "switch.yaml_senza_registro"})
    b.v("un interruttore senza registro ma vivo non e' «sparito»",
        not any("yaml_senza_registro" in v for v in impianto._senza_entita()))
    b.v("e la pompa di ricircolo segue il suo interruttore", impianto._calcola_pompa("sv_r", entry.subentries["sv_r"].data)["in_funzione"] is True)

    await impianto.async_stop()
    b.v("all'arresto non resta nessun timer", not hass.timer and not impianto._timer)

    b.sezione("13. Dopo la revisione: ricarica, sensori che nascono, nomi vuoti")
    b.v("l'avviso del Garage e' ancora aperto quando la voce si ricarica", bool(hass.avvisi.aperti))
    hass.registro.aggiungi("climate.box", "vimar_byme_plus")
    # Il rinomino della sezione 12 era solo l'evento: nel registro vero il
    # termostato col nome nuovo c'e'.
    hass.registro.aggiungi("climate.soggiorno", "vimar_byme_plus")
    termostato(hass, "climate.box", "off", 12.0, 4)
    entry.subentries["sv_garage"] = ConfigSubentry("sv_garage", "Garage", {"circuito": "riscaldamento", "termostati": ["climate.box"]})
    nuovo = Impianto(hass, entry)
    await nuovo.async_start()
    b.v("la pompa corretta da «Modifica» ricarica la voce: l'istanza nuova chiude l'avviso rimasto",
        not hass.avvisi.aperti and ("nexus_pompa_calore", "entita_sparite_pdc1") in hass.avvisi.chiusi)

    scritture = []
    nuovo.async_add_listener(lambda: scritture.append(1))
    hass.registro.aggiungi("binary_sensor.notte_in_funzione", "nexus_pompa_calore", "pdc1_sv_notte_in_funzione")
    hass.bus.spara(finto_ha.EVENT_ENTITY_REGISTRY_UPDATED, {"action": "create", "entity_id": "binary_sensor.notte_in_funzione"})
    b.v("il sensore di una pompa nasce dopo la Mappa: la Mappa si riscrive (il clic deve aprirlo)",
        len(scritture) == 1 and nuovo.attributi["pompe"][1]["entita"] == "binary_sensor.notte_in_funzione")
    hass.registro.aggiungi("binary_sensor.qualcos_altro", "altro")
    hass.bus.spara(finto_ha.EVENT_ENTITY_REGISTRY_UPDATED, {"action": "create", "entity_id": "binary_sensor.qualcos_altro"})
    b.v("un binary_sensor che non e' di una pompa non riscrive niente", len(scritture) == 1)
    voce = hass.registro.entities.pop("binary_sensor.notte_in_funzione")
    voce.entity_id = "binary_sensor.pompa_notte"
    hass.registro.entities[voce.entity_id] = voce
    hass.bus.spara(finto_ha.EVENT_ENTITY_REGISTRY_UPDATED,
                   {"action": "update", "entity_id": "binary_sensor.pompa_notte", "old_entity_id": "binary_sensor.notte_in_funzione", "changes": {}})
    b.v("e se gli si cambia l'id la Mappa porta quello nuovo",
        len(scritture) == 2 and nuovo.attributi["pompe"][1]["entita"] == "binary_sensor.pompa_notte")

    entry.subentries["sv_vuota"] = ConfigSubentry("sv_vuota", "  ", {"circuito": "riscaldamento", "termostati": ["climate.box"]})
    nomi = [nome for _, nome, _ in nuovo.pompe]
    b.v("una pompa rinominata col nome vuoto prende un nome di riserva", nomi[-1] == f"Pompa {len(nomi)}")
    await nuovo.async_stop()


asyncio.run(main())
b.fine()
