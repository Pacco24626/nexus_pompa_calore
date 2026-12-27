"""Prove a tavolino della logica: proposte, stato della macchina, salto termico.

    python tests/test_logica.py
"""

from __future__ import annotations

import finto_ha  # noqa: F401  (prepara i moduli e il percorso)
from finto_ha import Banco

from nexus_pompa_calore.logica import (
    nomi_pompe,
    CIRCUITI,
    OBBLIGATORI,
    SLOT,
    acceso,
    avviso_maturo,
    chiama,
    dati_pompa,
    entita_da_modulo,
    errori_entita,
    errori_pompa,
    numero,
    pompa_da_modulo,
    proposte,
    rinomina,
    rinomina_pompa,
    salto_termico,
    stato_impianto,
    stato_pompa,
)

b = Banco("LOGICA")

# Le entita' come le pubblica oggi il gateway Nexus-T, piu' qualche intruso plausibile.
IMPIANTO = [
    "binary_sensor.centrale_tecnoalarm_guasto_pdc",
    "binary_sensor.pompa_di_calore_pdc_compressore_in_marcia",
    "binary_sensor.pompa_di_calore_pdc_sbrinamento_attivo",
    "sensor.pompa_di_calore_pdc_cop_riscaldamento",
    "sensor.pompa_di_calore_pdc_cop_sanitario",
    "sensor.pompa_di_calore_pdc_frequenza_compressore",
    "sensor.pompa_di_calore_pdc_portata_acqua",
    "sensor.pompa_di_calore_pdc_temp_accumulo_acs",
    "sensor.pompa_di_calore_pdc_temp_esterna",
    "sensor.pompa_di_calore_pdc_temp_mandata",
    "sensor.pompa_di_calore_pdc_temp_ritorno",
    "switch.pompa_di_calore_pdc_forzatura_acs_boost",
    "switch.pompa_di_calore_pdc_modalita_vacanza_2",
    "light.salotto",
    "sensor.giardino_portata_irrigazione",
    "sensor.caldaia_vecchia_temp_mandata",
    "sensor.caldaia_vecchia_temp_ritorno",
    "sensor.centrale_termica_stato",
]

b.sezione("1. Proposte dal nome")
p = proposte(IMPIANTO)
b.v("con due macchine la mandata e' la prima in ordine alfabetico: e' solo una proposta",
    p["mandata"] == "sensor.caldaia_vecchia_temp_mandata")
p_vera = proposte([e for e in IMPIANTO if "caldaia" not in e])
b.v("senza caldaia: tutte le tredici voci trovate", len(p_vera) == 13)
b.v("il compressore e' il binario giusto", p_vera["compressore"] == "binary_sensor.pompa_di_calore_pdc_compressore_in_marcia")
b.v("il guasto viene dalla centrale d'allarme", p_vera["guasto"] == "binary_sensor.centrale_tecnoalarm_guasto_pdc")
b.v("la portata e' quella della pompa di calore anche se l'irrigazione viene prima in ordine alfabetico",
    p_vera["portata"] == "sensor.pompa_di_calore_pdc_portata_acqua")
con_caldaia = proposte(IMPIANTO)
b.v("con due macchine le voci seguono il prefisso della mandata scelta",
    con_caldaia["ritorno"].startswith(con_caldaia["mandata"].rsplit("temp_mandata", 1)[0]))
b.v("un'entita' esclusa non viene proposta",
    "mandata" not in proposte(["sensor.x_temp_mandata"], escludi=["sensor.x_temp_mandata"]))
b.v("il dominio conta: uno switch non e' una temperatura", "mandata" not in proposte(["switch.pompa_temp_mandata"]))
b.v("nessuna entita', nessuna proposta", proposte([]) == {})
b.v("il boost col nome del gateway («forzatura_acs_boost») viene proposto",
    p_vera["boost"] == "switch.pompa_di_calore_pdc_forzatura_acs_boost")
b.v("i nomi vecchi restano riconosciuti: «compressore_attivo» e «boost_acs»",
    proposte(["binary_sensor.pdc_compressore_attivo", "switch.pdc_boost_acs"])
    == {"compressore": "binary_sensor.pdc_compressore_attivo", "boost": "switch.pdc_boost_acs"})
b.v("un'altra entita' che finisce in «_in_marcia» non e' il compressore",
    "compressore" not in proposte(["binary_sensor.pompa_ricircolo_in_marcia"]))
b.v("la proposta non cambia con l'ordine di arrivo", proposte(IMPIANTO) == proposte(list(reversed(IMPIANTO))))

b.sezione("2. Modulo")
modulo = {
    "nome": "Centrale Termica",
    "temperature": {"mandata": "sensor.m", "ritorno": "sensor.r", "esterna": ""},
    "funzionamento": {"portata": " sensor.p "},
    "altro": {},
}
e = entita_da_modulo(modulo)
b.v("le sezioni diventano una mappa piatta", e == {"mandata": "sensor.m", "ritorno": "sensor.r", "portata": "sensor.p"})
b.v("i campi vuoti non entrano", "esterna" not in e)
b.v("una chiave sconosciuta non entra", "intrusa" not in entita_da_modulo({"temperature": {"intrusa": "sensor.x"}}))
b.v("mandata e ritorno sono le obbligatorie", set(OBBLIGATORI) == {"mandata", "ritorno"})
b.v("senza ritorno: errore", errori_entita({"mandata": "sensor.m"}) == {"base": "mancano_obbligatorie"})
b.v("la stessa entita' su due voci: errore",
    errori_entita({"mandata": "sensor.m", "ritorno": "sensor.m"}) == {"base": "entita_ripetuta"})
b.v("modulo giusto: nessun errore", errori_entita(e) == {})
b.v("ogni voce ha una sezione valida", all(s.sezione in ("temperature", "funzionamento", "altro") for s in SLOT))

b.sezione("3. Rinomina")
mappa = {"mandata": "sensor.m", "ritorno": "sensor.r"}
b.v("l'entita' rinominata cambia nella mappa", rinomina(mappa, "sensor.r", "sensor.ritorno") == {"mandata": "sensor.m", "ritorno": "sensor.ritorno"})
b.v("un'entita' non nostra non tocca niente", rinomina(mappa, "sensor.altro", "sensor.nuovo") is None)
b.v("rinomina su se stessa: niente da fare", rinomina(mappa, "sensor.m", "sensor.m") is None)
b.v("la mappa originale resta com'era", mappa == {"mandata": "sensor.m", "ritorno": "sensor.r"})

b.sezione("4. Letture")
b.v("numero con la virgola", numero("12,5") == 12.5)
b.v("«unavailable» non e' zero", numero("unavailable") is None)
b.v("testo non numerico", numero("acceso") is None)
b.v("«nan» non passa", numero("nan") is None)
b.v("acceso su «on»", acceso("on") is True)
b.v("spento su «off»", acceso("off") is False)
b.v("non si sa su «unavailable»", acceso("unavailable") is None)

b.sezione("5. Salto termico")
b.v("mandata meno ritorno", salto_termico("52.4", "45.1") == 7.3)
b.v("negativo quando il ritorno e' piu' caldo (sbrinamento)", salto_termico("24.1", "26.8") == -2.7)
b.v("un capo non disponibile: niente salto", salto_termico("52.4", "unavailable") is None)
b.v("caso vero di notte", salto_termico("29.5", "28.5") == 1.0)

b.sezione("6. Stato della macchina")
b.v("compressore acceso: in marcia", stato_impianto({"compressore": "on"}) == "in_marcia")
b.v("compressore spento: fermo", stato_impianto({"compressore": "off", "portata": "0"}) == "fermo")
b.v("il guasto vince su tutto", stato_impianto({"compressore": "on", "guasto": "on", "sbrinamento": "on"}) == "guasto")
b.v("lo sbrinamento vince sulla marcia", stato_impianto({"compressore": "on", "sbrinamento": "on"}) == "sbrinamento")
b.v("guasto spento non conta", stato_impianto({"compressore": "on", "guasto": "off"}) == "in_marcia")
b.v("compressore non disponibile: decide la frequenza",
    stato_impianto({"compressore": "unavailable", "frequenza": "46"}) == "in_marcia")
b.v("senza compressore: frequenza a zero e' fermo", stato_impianto({"frequenza": "0"}) == "fermo")
b.v("solo portata, sopra la soglia: in marcia", stato_impianto({"portata": "9.2"}) == "in_marcia")
b.v("solo portata, rumore del flussimetro: fermo", stato_impianto({"portata": "0.3"}) == "fermo")
b.v("nessuna fonte leggibile: non si sa", stato_impianto({"compressore": "unknown", "portata": "unavailable"}) is None)
b.v("nessuna fonte configurata: non si sa", stato_impianto({"mandata": "30"}) is None)
b.v("guasto non disponibile non inventa un guasto", stato_impianto({"guasto": "unavailable", "compressore": "off"}) == "fermo")

b.sezione("7. Termostati: chi chiama caldo")
# I tre casi letti dai Vimar By-me di Sandri il 05/12/2026.
b.v("Salotto, heating: chiama", chiama("heat", {"hvac_action": "heating", "current_temperature": 17.5, "temperature": 18}) is True)
b.v("Bagno Piano Terra, idle: acceso ma non chiama", chiama("heat", {"hvac_action": "idle", "current_temperature": 16.5, "temperature": 16}) is False)
b.v("Studio, off: spento non chiama", chiama("off", {"hvac_action": "off", "current_temperature": 14.6, "temperature": 4}) is False)
b.v("preheating conta come chiamata", chiama("heat", {"hvac_action": "preheating"}) is True)
b.v("hvac_action vince sulle temperature (idle anche se sotto)", chiama("heat", {"hvac_action": "idle", "current_temperature": 15, "temperature": 20}) is False)
b.v("senza hvac_action: in heat e sotto la voluta chiama", chiama("heat", {"current_temperature": 18.2, "temperature": 20}) is True)
b.v("senza hvac_action: in heat e gia' arrivato non chiama", chiama("heat", {"current_temperature": 20.5, "temperature": 20}) is False)
b.v("senza hvac_action: spento non chiama anche se freddo", chiama("off", {"current_temperature": 10, "temperature": 20}) is False)
b.v("senza hvac_action ne' temperature: non si sa", chiama("heat", {}) is None)
b.v("termostato non disponibile: non si sa, non «no»", chiama("unavailable", {"hvac_action": "heating"}) is None)
b.v("termostato assente: non si sa", chiama(None, None) is None)

b.sezione("8. Stato di una pompa")
s = stato_pompa(True, "on", [True, False, False])
b.v("rele' acceso: in funzione, fonte interruttore", s["in_funzione"] is True and s["fonte"] == "interruttore")
b.v("conta chi chiama: 1 di 3", s["chiamano"] == 1 and s["termostati"] == 3)
b.v("rele' acceso e nessuno chiama: nessuna incongruenza (post-circolazione, antigelo)",
    stato_pompa(True, "on", [False, False])["incongruenza"] is False)
s = stato_pompa(True, "off", [True, True, False, False])
b.v("rele' spento e due chiamano: ferma CON incongruenza", s["in_funzione"] is False and s["incongruenza"] is True)
b.v("rele' spento e nessuno chiama: ferma e tutto regolare", stato_pompa(True, "off", [False])["incongruenza"] is False)
s = stato_pompa(False, None, [False, True])
b.v("senza rele': stimata in funzione se uno chiama", s["in_funzione"] is True and s["fonte"] == "stima")
b.v("senza rele' nessuno chiama: stimata ferma", stato_pompa(False, None, [False, False])["in_funzione"] is False)
b.v("una stima non ha mai incongruenze", stato_pompa(False, None, [True])["incongruenza"] is False)
s = stato_pompa(True, "unavailable", [True, None])
b.v("rele' non disponibile: si ripiega sulla stima", s["fonte"] == "stima" and s["in_funzione"] is True)
b.v("un termostato illeggibile non conta come «non chiama»", s["letti"] == 1 and s["termostati"] == 2)
s = stato_pompa(False, None, [None, None])
b.v("nessuna lettura: stato sconosciuto, non «ferma»", s["in_funzione"] is None and s["fonte"] == "nessuna")
b.v("solo rele' (ricircolo): segue il rele'", stato_pompa(True, "on", [])["in_funzione"] is True)
b.v("solo rele' non disponibile: sconosciuto", stato_pompa(True, "unknown", [])["in_funzione"] is None)
b.v("avviso solo dopo il ritardo", not avviso_maturo(100.0, 219.0, 120) and avviso_maturo(100.0, 220.0, 120))
b.v("senza inizio niente avviso", not avviso_maturo(None, 9999.0, 120))

b.sezione("9. Modulo di una pompa")
p = pompa_da_modulo({"nome": "  Giorno ", "circuito": "riscaldamento",
                     "termostati": ["climate.salotto", "climate.studio", "climate.salotto", ""], "interruttore": ""})
b.v("nome ripulito dagli spazi", p["nome"] == "Giorno")
b.v("termostati senza doppioni e senza vuoti, nell'ordine scelto", p["termostati"] == ["climate.salotto", "climate.studio"])
b.v("interruttore vuoto diventa None", p["interruttore"] is None)
b.v("circuito sconosciuto torna al riscaldamento", pompa_da_modulo({"nome": "x", "circuito": "boh"})["circuito"] == CIRCUITI[0])
b.v("un termostato solo in stringa diventa lista", pompa_da_modulo({"nome": "x", "termostati": "climate.garage"})["termostati"] == ["climate.garage"])
b.v("modulo valido: nessun errore", errori_pompa(p, ["Notte", "Garage"]) == {})
b.v("nome vuoto: errore sul nome", errori_pompa({"nome": "  ", "termostati": ["climate.a"]}) == {"nome": "nome_vuoto"})
b.v("nome ripetuto (maiuscole e spazi non contano)", errori_pompa(p, [" giorno"]) == {"nome": "nome_ripetuto"})
b.v("nessun termostato e nessun interruttore: errore", errori_pompa({"nome": "x", "termostati": [], "interruttore": None}) == {"base": "nessuna_fonte"})
b.v("solo interruttore va bene (ricircolo)", errori_pompa({"nome": "Ricircolo", "termostati": [], "interruttore": "switch.r"}) == {})
d = dati_pompa(p)
b.v("nei dati non c'e' il nome (sta nel titolo)", "nome" not in d)
b.v("nei dati non c'e' un interruttore vuoto", "interruttore" not in d and d["termostati"] == ["climate.salotto", "climate.studio"])
b.v("l'interruttore c'e' quando e' scelto", dati_pompa({**p, "interruttore": "switch.r"})["interruttore"] == "switch.r")

b.sezione("10. Rinomina dentro una pompa")
dati = {"circuito": "riscaldamento", "termostati": ["climate.a", "climate.b"], "interruttore": "switch.p"}
b.v("un termostato rinominato si segue, al suo posto", rinomina_pompa(dati, "climate.b", "climate.bb")["termostati"] == ["climate.a", "climate.bb"])
b.v("l'interruttore rinominato si segue", rinomina_pompa(dati, "switch.p", "switch.q")["interruttore"] == "switch.q")
b.v("un id che non c'entra: None", rinomina_pompa(dati, "climate.z", "climate.y") is None)
b.v("i dati originali non si toccano", dati["termostati"] == ["climate.a", "climate.b"])

b.sezione("11. Nomi mostrati (titolo vuoto da «Rinomina»)")
b.v("i titoli si mostrano ripuliti", nomi_pompe([" Giorno ", "Notte"]) == ["Giorno", "Notte"])
b.v("titolo vuoto: «Pompa N» dalla sua posizione", nomi_pompe(["Giorno", "  ", None]) == ["Giorno", "Pompa 2", "Pompa 3"])
b.v("il nome di riserva non prende il nome vero di un'altra", nomi_pompe(["", "pompa 1"]) == ["Pompa 2", "pompa 1"])
b.v("ne' quello di riserva di un'altra", nomi_pompe(["", "", "Pompa 2"]) == ["Pompa 1", "Pompa 3", "Pompa 2"])
b.v("nessuna pompa: nessun nome", nomi_pompe([]) == [])

b.fine()
