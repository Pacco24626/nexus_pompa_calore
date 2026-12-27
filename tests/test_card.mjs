/**
 * Prove a tavolino dei calcoli della card: quelli che sbaglierebbero in
 * silenzio, senza che il disegno lo dia a vedere.
 *
 *     node tests/test_card.mjs
 *
 * La card e' fatta per il browser: qui si mettono al loro posto le poche cose
 * che cerca al caricamento, poi si importa il file vero (non una copia).
 * Il disegno si collauda in tests/card/prova_card.html.
 */

globalThis.HTMLElement = class {
  attachShadow() {
    return { innerHTML: "", querySelector: () => null, querySelectorAll: () => [] };
  }
};
const definite = {};
globalThis.customElements = { get: (n) => definite[n], define: (n, c) => { definite[n] = c; } };
globalThis.window = globalThis;
globalThis.document = { createElement: () => ({}) };
const registro = [];
console.info = (...righe) => registro.push(righe.join(" "));

const carta = await import("../custom_components/nexus_pompa_calore/www/nexus-pompa-calore-card.js");
const { numero, valido, acceso, frazione, durataFlusso, PERIODO_TRATTEGGIO, trovaMappa, RUOLO_MAPPA, VERSIONE_CARD } = carta;

let passate = 0;
const fallite = [];
function v(descrizione, condizione) {
  if (condizione) {
    passate += 1;
    console.log(`  ok   ${descrizione}`);
  } else {
    fallite.push(descrizione);
    console.log(`  NO   ${descrizione}`);
  }
}
const st = (state, attributes = {}) => ({ state: String(state), attributes });

console.log("\n1. Leggere gli stati");
v("un numero e' un numero", numero(st(48.5)) === 48.5);
v("la virgola non rovina il numero", numero("12,5") === 12.5);
v("«unavailable» non e' zero", numero(st("unavailable")) === null);
v("il testo non e' un numero", numero(st("acceso")) === null);
v("lo zero resta zero", numero(st(0)) === 0);
v("valido su un numero, non su «unknown»", valido(st(3)) && !valido(st("unknown")));
v("acceso solo su «on»", acceso(st("on")) && !acceso(st("off")));

console.log("\n2. Velocita' dei flussi");
v("a zero il flusso e' fermo, non lentissimo", durataFlusso(0, 100) === null);
v("senza lettura il flusso e' fermo", durataFlusso(st("unavailable"), 100) === null);
v("a fondo scala il ciclo e' il piu' breve", Math.abs(durataFlusso(100, 100) - PERIODO_TRATTEGGIO / 150) < 0.001);
v("oltre il fondo scala non accelera", durataFlusso(900, 100) === durataFlusso(100, 100));
v("piu' valore, ciclo piu' breve", durataFlusso(80, 100) < durataFlusso(10, 100));
v("il segno non cambia la velocita'", durataFlusso(-40, 100) === durataFlusso(40, 100));
v("la frazione si ferma a 1", frazione(300, 100) === 1);

console.log("\n3. Mappa e registrazione");
const hass = {
  states: {
    "sensor.altro": st(1, { ruolo: "mappa_di_altro" }),
    "sensor.mia_mappa": st(5, { ruolo: RUOLO_MAPPA }),
  },
};
v("trova la mappa di questa integrazione e non quella di un'altra", trovaMappa(hass) === "sensor.mia_mappa");
v("senza mappe: stringa vuota", trovaMappa({ states: {} }) === "");
v("ruolo della mappa", RUOLO_MAPPA === "mappa_pompa_calore");
v("la card si registra col suo nome", Boolean(definite["nexus-pompa-calore-card"]) && Boolean(definite["nexus-pompa-calore-card-editor"]));
v("e si annuncia nel selettore delle card", window.customCards.some((c) => c.type === "nexus-pompa-calore-card" && c.preview === true));
v("versione della card allineata al manifest", VERSIONE_CARD === "1.2.1");
v("proposta di configurazione dal selettore", definite["nexus-pompa-calore-card"].getStubConfig(hass).entity === "sensor.mia_mappa");

console.log("\n4. Pompa di calore");
const { durataVentola, coloreAcs } = carta;
v("compressore fermo, ventola ferma", durataVentola(st(46), false) === null);
v("a 50 Hz poco piu' di mezzo secondo a giro", durataVentola(st(50), true) === 0.56);
v("a frequenza bassa piano, ma non all'infinito", durataVentola(st(3), true) === 4);
v("acceso senza frequenza: giro di cortesia", durataVentola(st(0), true) === 1.2);
v("acqua fredda blu, tiepida azzurra", coloreAcs(st(22)) === "#3C84C6" && coloreAcs(st(35)) === "#5BA8C9");
v("acqua calda ambra, bollente rossa", coloreAcs(st(44)) === "#E39B32" && coloreAcs(st(55)) === "#DE4A51");
v("senza lettura niente colore", coloreAcs(st("unavailable")) === null);
v("la card non ricalcola il salto termico: niente funzione deltaT", carta.deltaT === undefined);

console.log("\n4b. Tessera del salto termico solo con l'acqua che scorre");
{
  // Un contesto come quello che la card passa al disegno, senza disegno: i nodi
  // mancano e muovi() li salta. Restano le tessere, che sono quello che si prova.
  const { aggiornaScena } = carta;
  function tessere({ stati, entita, salto }) {
    const uscite = [];
    const ctx = {
      rif: { flussi: {}, ventole: {}, spie: {}, respiri: {}, acque: {} },
      entita,
      stato: (slot) => (slot in stati ? st(stati[slot]) : undefined),
      num: (slot) => numero(slot in stati ? st(stati[slot]) : undefined),
      acceso: (slot) => acceso(slot in stati ? st(stati[slot]) : undefined),
      derivata: (nome) => (nome === "salto_termico" ? salto : null),
      riferimento: () => 20,
      numeroTesto: (valore, decimali) => Number(valore).toFixed(decimali).replace(".", ","),
      tessera: (testo, classe) => uscite.push({ testo, classe: classe || "" }),
    };
    aggiornaScena(ctx);
    return uscite;
  }
  const salto = (t) => t.find((x) => x.testo.startsWith("Salto termico"));
  const CON_PORTATA = { mandata: "sensor.m", ritorno: "sensor.r", portata: "sensor.p", compressore: "binary_sensor.c" };
  const SENZA_PORTATA = { mandata: "sensor.m", ritorno: "sensor.r", compressore: "binary_sensor.c" };

  // Casi veri di dicembre 2026, campioni di mezz'ora.
  v("macchina ferma, portata 0, -8,5: nessuna tessera del salto (prima «Salto termico -8,5 °C»)",
    !salto(tessere({ stati: { portata: 0, compressore: "off" }, entita: CON_PORTATA, salto: -8.5 })));
  v("tutto fermo subito dopo un boost, +7,0: nessuna tessera arancione",
    !salto(tessere({ stati: { portata: 0, compressore: "off" }, entita: CON_PORTATA, salto: 7.0 })));
  const circolatore = salto(tessere({ stati: { portata: 19, compressore: "off" }, entita: CON_PORTATA, salto: -1.0 }));
  v("circolatore acceso a compressore fermo, -1,0: la tessera c'e', grigia (l'acqua passa sulle sonde)",
    circolatore && circolatore.testo === "Salto termico -1,0 \u00B0C" && circolatore.classe === "");
  const marcia = salto(tessere({ stati: { portata: 34.4, compressore: "on" }, entita: CON_PORTATA, salto: 4.2 }));
  v("in marcia con portata, +4,2: tessera arancione come prima", marcia && marcia.classe === "caldo");
  v("portata non leggibile a compressore acceso: si ripiega sul compressore come il flusso disegnato, la tessera c'e'",
    Boolean(salto(tessere({ stati: { portata: "unavailable", compressore: "on" }, entita: CON_PORTATA, salto: 4.2 }))));
  v("portata non leggibile a compressore spento: nessuna tessera",
    !salto(tessere({ stati: { portata: "unavailable", compressore: "off" }, entita: CON_PORTATA, salto: -7.0 })));
  v("senza sensore di portata decide il compressore: acceso, la tessera c'e'",
    Boolean(salto(tessere({ stati: { compressore: "on" }, entita: SENZA_PORTATA, salto: 3.0 }))));
  v("senza sensore di portata e compressore spento: nessuna tessera",
    !salto(tessere({ stati: { compressore: "off" }, entita: SENZA_PORTATA, salto: -6.0 })));
  v("salto sconosciuto: nessuna tessera anche con l'acqua che scorre",
    !salto(tessere({ stati: { portata: 19, compressore: "on" }, entita: CON_PORTATA, salto: null })));
  const sbrinamento = tessere({ stati: { portata: 30, compressore: "on", sbrinamento: "on" }, entita: CON_PORTATA, salto: -3.0 });
  v("sbrinamento con l'acqua che scorre: restano sia lo sbrinamento sia il salto negativo",
    sbrinamento.some((x) => x.testo === "Sbrinamento in corso") && salto(sbrinamento).testo === "Salto termico -3,0 \u00B0C");
}

console.log("\n5. Voci ritirate dal gateway");
{
  // Il clic su una voce apre la finestra informazioni di Home Assistant. Se
  // l'entita' e' stata ritirata quella finestra viene su vuota, e sembra un
  // guasto della card: meglio non aprirla.
  const Card = definite["nexus-pompa-calore-card"];
  const scheda = Object.create(Card.prototype);
  scheda._hass = { states: { "sensor.viva": { entity_id: "sensor.viva", state: "29.5", attributes: {} } } };
  scheda._entita = () => ({ mandata: "sensor.viva", portata: "sensor.ritirata" });
  const aperte = [];
  scheda.dispatchEvent = (evento) => aperte.push(evento.detail.entityId);

  scheda._apri("mandata");
  v("voce viva: la finestra informazioni si apre", aperte.length === 1 && aperte[0] === "sensor.viva");
  scheda._apri("portata");
  v("voce ritirata: non si apre niente", aperte.length === 1);
  scheda._apri("accumulo");
  v("voce non configurata: non si apre niente", aperte.length === 1);
}

console.log("\n6. Pompe di zona");
{
  const { svgZone, colonneZone, fontePompa, tessereZone } = carta;
  const POMPE = [
    { id: "a", nome: "Giorno", circuito: "riscaldamento", interruttore: null, entita: "binary_sensor.giorno_in_funzione",
      termostati: ["climate.salotto", "climate.studio", "climate.bagno_piano_terra"], chiamano: ["climate.salotto"],
      in_funzione: true, fonte: "stima", avviso: false },
    { id: "b", nome: "Notte", circuito: "riscaldamento", interruttore: "switch.rele_notte", entita: "binary_sensor.notte_in_funzione",
      termostati: ["climate.camera_matrimoniale", "climate.cameretta_1"], chiamano: ["climate.camera_matrimoniale"],
      in_funzione: false, fonte: "interruttore", avviso: true },
    { id: "c", nome: "Ricircolo", circuito: "ricircolo", interruttore: "switch.presa_ricircolo", entita: null,
      termostati: [], chiamano: [], in_funzione: null, fonte: "nessuna", avviso: false },
  ];
  const NOMI = {
    "climate.salotto": { nome: "Salotto", valore: "17,5°", spento: false },
    "climate.studio": { nome: "Studio", valore: "14,6°", spento: true },
    "climate.bagno_piano_terra": { nome: "Bagno Piano Terra", valore: "16,5°", spento: false },
    "climate.camera_matrimoniale": { nome: "Camera Matrimoniale", valore: "18,6°", spento: false },
    "climate.cameretta_1": { nome: "Cameretta 1", valore: "18,9°", spento: false },
  };
  const info = (id) => NOMI[id];

  v("nessuna pompa: nessuna fascia (la card resta com'era)", svgZone([], info, 700) === null && svgZone(undefined, info, 700) === null);
  v("larghezza zero (card non a video): nessun disegno", svgZone(POMPE, info, 0) === null);
  v("colonne: 4 sul PC, 3 sul tablet, 2 sul telefono, 1 se strettissima",
    colonneZone(900, 6) === 4 && colonneZone(650, 6) === 3 && colonneZone(372, 6) === 2 && colonneZone(300, 6) === 1);
  v("mai piu' colonne che pompe", colonneZone(900, 2) === 2);

  const d = svgZone(POMPE, info, 760);
  v("disegno a misura reale: viewBox in pixel", d.svg.includes('viewBox="0 0 760 ') && d.altezza > 0);
  v("una riga per circuito: riscaldamento e ricircolo", d.svg.includes("ZONE RISCALDAMENTO") && d.svg.includes("RICIRCOLO ACS"));
  v("il conto delle pompe in funzione per circuito", d.svg.includes("1 di 2 in funzione") && d.svg.includes("0 di 1 in funzione"));
  v("i nomi scelti per le pompe", d.svg.includes(">Giorno<") && d.svg.includes(">Notte<") && d.svg.includes(">Ricircolo<"));
  v("Giorno gira: girante in moto e «In funzione»", d.svg.includes('class="girante in-moto"') && d.svg.includes("In funzione"));
  v("Notte in avviso: bordo ambra e «Chiama, pompa ferma»", d.svg.includes("Chiama, pompa ferma") && d.svg.includes('stroke="#E07A2F" stroke-width="2.5"'));
  v("Ricircolo senza lettura: «Non disponibile», cerchio tratteggiato", d.svg.includes("Non disponibile") && d.svg.includes('stroke-dasharray="4 4"'));
  v("chi chiama ha il pallino che pulsa (Salotto e Camera Matrimoniale)", (d.svg.match(/class="chiama"/g) || []).length === 2);
  v("un termostato spento e' sbiadito", d.svg.includes('data-apri="climate.studio" opacity="0.5"'));
  v("toccando una pompa si apre il suo sensore; un termostato, il termostato",
    d.svg.includes('data-apri="binary_sensor.giorno_in_funzione"') && d.svg.includes('data-apri="climate.salotto"'));
  v("pompa senza sensore: si apre il suo interruttore", d.svg.includes('data-apri="switch.presa_ricircolo"'));
  v("anche il riquadro della zona apre la pompa (circolatore + riquadro = 2)",
    (d.svg.match(/data-apri="binary_sensor\.giorno_in_funzione"/g) || []).length === 2);
  v("il riquadro in avviso non perde il bordo ambra al passaggio", d.svg.includes('class="fondo allerta"')
    && (d.svg.match(/class="fondo allerta"/g) || []).length === 1);

  const stretto = svgZone(POMPE, info, 372);
  v("al telefono i nomi lunghi si accorciano con i puntini",
    /class="chn">Camera Mat[^<]*…</.test(stretto.svg) && !stretto.svg.includes('class="chn">Camera Matrimoniale<'));
  v("...ma il nome intero resta nel suggerimento al passaggio", stretto.svg.includes("<title>Camera Matrimoniale</title>"));
  v("sul PC lo stesso nome sta intero", d.svg.includes('class="chn">Camera Matrimoniale<'));
  v("al telefono la fascia e' piu' alta (piu' righe)", stretto.altezza >= d.altezza);
  const strettissimo = svgZone(POMPE, info, 300);
  v("strettissima: il conto si accorcia per non accavallarsi", strettissimo.svg.includes(">1/2<"));

  v("fonte: rele' con termostati", fontePompa(POMPE[1]) === "Relè · 1 di 2 chiama");
  v("fonte: stima", fontePompa(POMPE[0]) === "Stimata · 1 di 3 chiama");
  v("fonte: un termostato solo", fontePompa({ fonte: "stima", termostati: ["x"], chiamano: [] }) === "Stimata · non chiama");
  v("fonte: nessuno chiama", fontePompa({ fonte: "stima", termostati: ["x", "y"], chiamano: [] }) === "Stimata · nessuno chiama");
  v("fonte: solo interruttore", fontePompa({ fonte: "interruttore", termostati: [], chiamano: [] }) === "Da interruttore");
  v("fonte: niente letture", fontePompa(POMPE[2]) === "Nessuna lettura");

  const t = tessereZone(POMPE);
  v("una tessera d'avviso solo per la pompa in avviso", t.length === 1 && t[0].testo.startsWith("Notte:") && t[0].classe.includes("allarme"));
  const cattivo = svgZone([{ ...POMPE[0], nome: '<img src=x onerror="x">' }], info, 700);
  v("un nome scritto dall'utente resta testo, non diventa codice", !cattivo.svg.includes("<img") && cattivo.svg.includes("&lt;img"));
  const ignoto = svgZone([{ ...POMPE[0], circuito: "boh" }], info, 700);
  v("circuito sconosciuto finisce nel riscaldamento", ignoto.svg.includes("ZONE RISCALDAMENTO") && !ignoto.svg.includes("RICIRCOLO"));

  // Il tocco su un'entita' della fascia passa dallo stesso controllo delle voci.
  const Card = definite["nexus-pompa-calore-card"];
  const scheda = Object.create(Card.prototype);
  scheda._hass = { states: { "climate.salotto": { state: "heat", attributes: {} } } };
  const aperte = [];
  scheda.dispatchEvent = (evento) => aperte.push(evento.detail.entityId);
  scheda._apriEntita("climate.salotto");
  scheda._apriEntita("climate.sparito");
  scheda._apriEntita(undefined);
  v("tocco su un termostato vivo: si apre; su uno sparito o vuoto: niente", aperte.length === 1 && aperte[0] === "climate.salotto");

  const termo = Object.create(Card.prototype);
  termo._hass = {
    locale: { language: "it" },
    states: {
      "climate.salotto": { state: "heat", attributes: { friendly_name: "Salotto", current_temperature: 17.5 } },
      "climate.studio": { state: "off", attributes: { friendly_name: "Studio", current_temperature: 14.6 } },
      "climate.rotto": { state: "unavailable", attributes: { friendly_name: "Rotto" } },
    },
  };
  const s = termo._termostato("climate.salotto");
  v("termostato acceso: nome dal friendly_name e temperatura con la virgola", s.nome === "Salotto" && s.valore === "17,5°" && !s.spento);
  v("termostato spento: sbiadito", termo._termostato("climate.studio").spento === true);
  v("termostato non disponibile: «n.d.»", termo._termostato("climate.rotto").valore === "n.d.");
  v("termostato sparito: «assente» col suo id", termo._termostato("climate.via").valore === "assente" && termo._termostato("climate.via").nome === "climate.via");

  // --- Dopo la revisione del 05/12 ---
  const { nomiDistinti } = carta;
  v("colonne dalla larghezza minima del riquadro: plancia a sezioni su PC (482 px) -> 2, non 3",
    colonneZone(482, 6) === 2 && colonneZone(534, 6) === 2 && colonneZone(560, 6) === 3);
  v("telefono stretto (356 px) -> 1 colonna, telefono comune (372 px) -> 2", colonneZone(356, 6) === 1 && colonneZone(372, 6) === 2);
  const corti = nomiDistinti(["Cameretta 1", "Cameretta 2", "Camera Matrimoniale", "Studio"], 8);
  v("nomi accorciati che diventerebbero uguali tengono la coda che li distingue",
    corti[0] !== corti[1] && corti[0].endsWith("1") && corti[1].endsWith("2") && corti.every((c) => c.length <= 8));
  v("...e gli altri restano accorciati in coda, o interi se ci stanno", corti[2] === "Camera …" && corti[3] === "Studio");
  const composti = nomiDistinti(["Cameretta Luca Termostato", "Cameretta Anna Termostato"], 8);
  v("stessa testa e stessa coda: si mostra il punto dove cambiano («…a Luca…»)",
    composti[0] !== composti[1] && composti[0].includes("Luca") && composti[1].includes("Anna") && composti.every((c) => Array.from(c).length <= 8));
  const FUOCO = String.fromCodePoint(0x1F525);
  const emoji = nomiDistinti([`${FUOCO} Salotto grande`, `${FUOCO} Salotto piccolo`, `Salotto ${FUOCO.repeat(7)}`], 8);
  const surrogatoSolo = (c) => Array.from(c).some((x) => x.length === 1 && x.charCodeAt(0) >= 0xD800 && x.charCodeAt(0) <= 0xDFFF);
  v("un'emoji non si spezza a meta' (niente surrogati solitari)",
    emoji.every((c) => !surrogatoSolo(c) && Array.from(c).length <= 8) && new Set(emoji).size === 3);
  v("due nomi interi uguali restano uguali (non c'e' niente da distinguere)", new Set(nomiDistinti(["Bagno", "Bagno"], 8)).size === 1);
  const SANDRI = {
    "climate.camera_matrimoniale": { nome: "Camera Matrimoniale", valore: "14,2°", spento: true },
    "climate.cameretta_1": { nome: "Cameretta 1", valore: "18,1°", spento: false },
    "climate.cameretta_2": { nome: "Cameretta 2", valore: "13,9°", spento: true },
    "climate.bagno_primo_piano": { nome: "Bagno Primo Piano", valore: "14,2°", spento: true },
  };
  const notteSandri = [{ ...POMPE[1], termostati: Object.keys(SANDRI), chiamano: ["climate.cameretta_1"] },
    { ...POMPE[0], id: "g" }, { ...POMPE[0], id: "h", nome: "Garage" }];
  for (const W of [340, 360, 372, 400, 482, 500, 536, 700, 900]) {
    const svg = svgZone(notteSandri, (id) => SANDRI[id] || NOMI[id], W).svg;
    const righe = [...svg.matchAll(/class="chn">([^<]*)</g)].map((m) => m[1]).slice(0, 4);
    if (new Set(righe).size !== 4) v(`a ${W} px le stanze della Notte restano distinte (${righe.join(" | ")})`, false);
  }
  v("le stanze di Sandri restano distinte a ogni larghezza provata (340-900 px)", true);

  // La fascia si ridisegna solo quando cambia la forma; le temperature si
  // riscrivono sul posto. Un finto contenitore conta le riscritture.
  const zona = {
    hidden: true, clientWidth: 482, scritture: 0, nodi: [], _h: "",
    set innerHTML(h) { this._h = h; this.scritture += 1; this.nodi = [...h.matchAll(/data-t="([^"]*)">([^<]*)</g)].map((m) => ({ dataset: { t: m[1] }, textContent: m[2] })); },
    get innerHTML() { return this._h; },
    querySelectorAll(selettore) { return selettore === "text[data-t]" ? this.nodi : []; },
  };
  const statiTermo = (t) => ({
    "climate.salotto": { state: "heat", attributes: { friendly_name: "Salotto", current_temperature: t } },
    "climate.studio": { state: "off", attributes: { friendly_name: "Studio", current_temperature: 14.6 } },
  });
  const fascia = Object.create(Card.prototype);
  let mappaPompe = [POMPE[0]];
  fascia._zone = zona;
  fascia._mappa = () => ({ pompe: mappaPompe });
  fascia._hass = { locale: { language: "it" }, states: statiTermo(17.5) };
  fascia._disegnaZone();
  const salotto = () => zona.nodi.find((n) => n.dataset.t === "climate.salotto");
  v("primo disegno: una scrittura, la temperatura al suo posto", zona.scritture === 1 && !zona.hidden && salotto().textContent === "17,5°");
  fascia._hass = { locale: { language: "it" }, states: statiTermo(17.6) };
  fascia._disegnaZone();
  v("cambia solo la temperatura: niente ridisegno, il testo si aggiorna sul posto", zona.scritture === 1 && salotto().textContent === "17,6°");
  fascia._hass = { locale: { language: "it" }, states: statiTermo(17.6) };
  fascia._disegnaZone();
  v("hass nuovo ma niente di cambiato: niente ridisegno", zona.scritture === 1);
  mappaPompe = [{ ...POMPE[0], in_funzione: false, chiamano: [] }];
  fascia._disegnaZone();
  v("cambia lo stato della pompa: si ridisegna", zona.scritture === 2 && salotto().textContent === "17,6°");

  v("altezza dichiarata: con la fascia disegnata la card conta anche quella",
    fascia.getCardSize() === 12 + Math.ceil(fascia._altezzaZone / 50) && fascia.getCardSize() > 12);
  const stimata = Object.create(Card.prototype);
  stimata._hass = fascia._hass;
  stimata._config = {};
  stimata._mappa = () => ({ pompe: POMPE });
  v("prima del disegno l'altezza si stima dalle pompe", stimata.getCardSize() > 12);
  const senza = Object.create(Card.prototype);
  senza._hass = fascia._hass;
  senza._config = {};
  senza._mappa = () => ({});
  v("senza pompe l'altezza resta quella di prima (12)", senza.getCardSize() === 12);
}

const totale = passate + fallite.length;
console.log(fallite.length ? `\nCARD: ${passate}/${totale} superate` : `\nCARD: TUTTI I CONTROLLI SUPERATI (${totale})`);
process.exit(fallite.length ? 1 : 0);
