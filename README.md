<img src="icons/logo.png" alt="Nexus Pompa di Calore" width="420">

# Nexus Pompa di Calore

Il sinottico animato della centrale termica in Home Assistant: colleghi una volta le
entità della pompa di calore e ottieni un dispositivo con i sensori calcolati e una card
che disegna l'impianto e lo muove con i valori veri.

L'integrazione non parla con la pompa di calore: usa entità che Home Assistant ha già
(eBUS, Modbus, MQTT, cloud del produttore, quello che hai). Funziona con qualunque marca.

## Cosa nasce

Un dispositivo col nome che scegli (predefinito «Centrale Termica») e tre sensori:

| Sensore | Cosa dice |
|---|---|
| **Stato** | `guasto`, `sbrinamento`, `in_marcia` o `fermo`. Guasto e sbrinamento hanno la precedenza; poi decide il compressore, se manca la frequenza, se manca la portata. Se nessuna fonte si legge lo stato è sconosciuto, non «fermo». |
| **Salto termico** | mandata meno ritorno, al decimo. Ha senso con l'acqua che scorre: ad acqua ferma confronta due tubi immobili che si raffreddano ognuno a modo suo, e il numero (spesso negativo) non dice niente della macchina. Il sensore lo riporta comunque, la card no. Da Home Assistant 2025.12 usa la classe «differenza di temperatura», che non si converte in Fahrenheit sbagliando lo zero. |
| **Mappa impianto** | diagnostico: le entità collegate, le opzioni e i valori calcolati. È il sensore da indicare nella card. |

Per ogni [pompa di zona](#pompe-di-zona) aggiunta nasce in più un dispositivo col suo nome e un
sensore **In funzione**.

## La card

Unità esterna, riscaldamento e accumulo ACS, con le tubazioni di mandata e ritorno.

- l'acqua scorre nelle tubazioni alla velocità della **portata**;
- la ventola gira alla **frequenza del compressore** (un giro in 28/Hz secondi, fra mezzo
  secondo e quattro);
- il bollitore cambia colore con la **temperatura dell'accumulo**;
- il pavimento radiante pulsa quando c'è flusso e il salto termico è positivo;
- sotto il disegno, le tessere: sbrinamento, guasto, boost ACS, vacanza, e il salto termico
  solo quando l'acqua scorre (come il flusso disegnato: la portata se c'è, altrimenti il
  compressore).

Segue il tema chiaro o scuro, ingrandisce i numeri quando la card è stretta (telefono) e li
rimpicciolisce se non ci stanno. Un tocco su un riquadro apre l'entità. I riquadri delle
voci non collegate non compaiono.

```yaml
type: custom:nexus-pompa-calore-card
entity: sensor.centrale_termica_mappa_impianto
title: Centrale Termica   # facoltativo: senza, il nome dato all'integrazione; "" per nasconderlo
animazioni: true          # facoltativo: false ferma il disegno
```

Si aggiunge anche dall'editor delle plance cercando **Nexus Pompa di Calore**. La card la
serve e la registra l'integrazione: nessuna risorsa da aggiungere a mano.

## Pompe di zona

Da zero a quante ne servono, ognuna col **nome che scegli** («Giorno», «Notte», «Garage»,
«Ricircolo»...). Si aggiungono da **Impostazioni → Dispositivi e servizi → Nexus Pompa di
Calore → Aggiungi pompa di zona**; ognuna poi si modifica o si toglie per conto suo.

| Campo | Cosa serve |
|---|---|
| **Nome** | libero; diventa il nome del dispositivo. Il modulo non accetta il nome di un'altra pompa. |
| **Circuito** | *Riscaldamento* per le zone, *Ricircolo ACS* per la pompa dell'acqua calda sanitaria. |
| **Termostati** | uno o più termostati serviti da quella pompa, liberamente: lo stesso termostato può stare anche in più pompe. |
| **Interruttore** | facoltativo: il relè, la presa o l'ingresso che dice se la pompa gira (`switch`, `light`, `input_boolean`, `binary_sensor`). |

Serve almeno uno fra termostati e interruttore. Il sensore **In funzione** si decide così:

- con l'**interruttore**, è il suo stato: è la verità;
- con i soli **termostati**, è **stimato**: in funzione se almeno uno chiama. Un termostato
  chiama quando dice di stare scaldando (`hvac_action` = `heating`); se non lo dice, quando
  è acceso e la temperatura è sotto quella voluta;
- con **entrambi**, se un termostato chiama e la pompa resta ferma per più di **due minuti**
  compare un avviso: bordo ambra sulla zona e una tessera sotto il disegno.

Gli attributi del sensore dicono la fonte (`interruttore`, `stima`, `nessuna`), quali
termostati chiamano e se l'avviso è acceso.

Nella card le pompe compaiono in una fascia **sotto il disegno della centrale**, raggruppate
per circuito: il collettore di mandata e ritorno, per ogni pompa il circolatore (gira quando
la pompa è in funzione) e il riquadro della zona coi suoi termostati e le temperature. Le
colonne si adattano alla larghezza senza stringere i riquadri sotto i nomi delle stanze: una
o due sul telefono, fino a quattro sullo schermo grande. Se due nomi accorciati diventerebbero
uguali («Cameretta 1» e «Cameretta 2») si tiene la parte che li distingue; il nome intero
compare passandoci sopra e nella finestra del termostato.
Un tocco su una zona apre il sensore della pompa, un tocco su un termostato apre il termostato.
Senza pompe la card resta com'era.

## Installazione

1. In **HACS** — da Home Assistant 2026.11 si chiama **Marketplace**, in *Impostazioni* — cerca **Nexus Pompa di Calore** e installala
2. **Riavvia Home Assistant**
3. **Impostazioni → Dispositivi e servizi → Aggiungi integrazione → Nexus Pompa di Calore**

> Per provare una versione non ancora pubblicata si può aggiungere questo repository a mano, come *repository personalizzato* di categoria **Integration**: `https://github.com/Pacco24626/nexus_pompa_calore`

## Configurazione

Il modulo arriva già compilato con le entità riconosciute dal nome. Tre sezioni:

| Sezione | Voci |
|---|---|
| Temperature | **mandata**, **ritorno** (obbligatorie), esterna, accumulo ACS |
| Funzionamento | compressore attivo, frequenza del compressore, portata dell'acqua, sbrinamento |
| Rendimento e segnalazioni | COP riscaldamento, COP sanitario, boost ACS, vacanza, guasto |

Da **Configura** si cambiano le entità e il **fondo scala** delle animazioni (predefinito
20 L/min: oltre, l'acqua disegnata non corre più veloce). Il nome si cambia rinominando la voce.

Se rinomini un'entità collegata, il collegamento si aggiorna da solo.

Se invece un'entità **sparisce** — dalla V0.8.62 il gateway Nexus-T pubblica solo le
grandezze che l'impianto alimenta davvero e ritira le altre, e con una pompa di calore
collegata al cloud restano quattro entità su dodici — Home Assistant apre un avviso in
**Impostazioni → Sistema → Riparazioni** che dice quali voci sono rimaste senza entità.
Non viene sganciato niente da solo: la configurazione è di chi ha installato, e la
modifica la fa lui da *Configura*. Finché non lo fa, la card scrive «assente» su quelle
voci invece di disegnare un valore vecchio.

## Cosa non fa

- **Non inventa la modalità.** La card mostra il flusso e le temperature, non un'etichetta
  «sanitario» o «riscaldamento» indovinata.
- **Senza sensore di portata** il flusso si muove a velocità fissa quando il compressore
  gira, e una tessera lo dichiara.

## Prove

```bash
python tests/test_logica.py
python tests/test_impianto.py
python tests/test_config_flow.py
node tests/test_card.mjs
```

La card si collauda in un browser vero servendo la cartella (`python -m http.server`) e
aprendo `tests/card/prova_card.html`: in fondo alla pagina c'è l'esito dei controlli.

## Licenza

Apache 2.0
