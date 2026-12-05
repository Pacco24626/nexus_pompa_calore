"""Costanti dell'integrazione Nexus Pompa di Calore."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "nexus_pompa_calore"
PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR]

CONF_NOME = "nome"
CONF_ENTITA = "entita"
CONF_RIFERIMENTO = "riferimento"

NOME_PREDEFINITO = "Centrale Termica"
# Portata (L/min) oltre la quale il flusso disegnato non corre piu' veloce.
RIFERIMENTO_PREDEFINITO = 20

RUOLO_MAPPA = "mappa_pompa_calore"

# Stati del sensore «Stato»: in ordine di precedenza, il guasto vince su tutto.
STATI = ["guasto", "sbrinamento", "in_marcia", "fermo"]

# Pompe di zona: una sottovoce per pompa, da zero a quante servono, ognuna col
# nome che le da' chi installa e il suo gruppo di termostati.
SOTTOVOCE_POMPA = "pompa_zona"
CONF_CIRCUITO = "circuito"
CONF_INTERRUTTORE = "interruttore"
CONF_TERMOSTATI = "termostati"
# Secondi in cui «un termostato chiama e il rele' resta spento» puo' durare prima
# di diventare un avviso: il rele' ha diritto a qualche istante per chiudersi.
RITARDO_AVVISO = 120

CARD_URL_BASE = "/nexus_pompa_calore"
CARD_FILE = "nexus-pompa-calore-card.js"
