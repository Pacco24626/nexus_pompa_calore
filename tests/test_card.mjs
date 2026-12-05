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
v("versione della card allineata al manifest", VERSIONE_CARD === "1.2.0");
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
}

const totale = passate + fallite.length;
console.log(fallite.length ? `\nCARD: ${passate}/${totale} superate` : `\nCARD: TUTTI I CONTROLLI SUPERATI (${totale})`);
process.exit(fallite.length ? 1 : 0);
