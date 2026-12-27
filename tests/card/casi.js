/**
 * I casi di prova della card: un finto Home Assistant con i valori veri
 * dell'impianto e il sensore «Mappa impianto» come lo scrive l'integrazione.
 * I valori calcolati (stato, salto termico) sono quelli che danno le prove
 * Python sugli stessi numeri.
 */

export const MAPPA = "sensor.centrale_termica_mappa_impianto";

const PDC = "sensor.pompa_di_calore_pdc_";
export const ENTITA = {
  mandata: `${PDC}temp_mandata`,
  ritorno: `${PDC}temp_ritorno`,
  esterna: `${PDC}temp_esterna`,
  accumulo: `${PDC}temp_accumulo_acs`,
  portata: `${PDC}portata_acqua`,
  frequenza: `${PDC}frequenza_compressore`,
  cop_riscaldamento: `${PDC}cop_riscaldamento`,
  cop_sanitario: `${PDC}cop_sanitario`,
  compressore: "binary_sensor.pompa_di_calore_pdc_compressore_in_marcia",
  sbrinamento: "binary_sensor.pompa_di_calore_pdc_sbrinamento_attivo",
  boost: "switch.pompa_di_calore_pdc_forzatura_acs_boost",
  vacanza: "switch.pompa_di_calore_pdc_modalita_vacanza_2",
  guasto: "binary_sensor.centrale_tecnoalarm_guasto_pdc",
};

const UNITA = {
  mandata: "°C", ritorno: "°C", esterna: "°C", accumulo: "°C", portata: "L/min", frequenza: "Hz",
};

function stato(entity_id, state, attributes = {}) {
  return { entity_id, state: String(state), attributes };
}

function stati(valori, derivate, { entita = ENTITA, nome = "Centrale Termica", riferimento = 20, pompe, extra = {} } = {}) {
  const tutti = { ...extra };
  Object.entries(entita).forEach(([slot, id]) => {
    if (valori[slot] === undefined) return;
    tutti[id] = stato(id, valori[slot], UNITA[slot] ? { unit_of_measurement: UNITA[slot] } : {});
  });
  tutti[MAPPA] = stato(MAPPA, Object.keys(entita).length, {
    ruolo: "mappa_pompa_calore",
    nome,
    entita: { ...entita },
    opzioni: { riferimento },
    derivate,
    ...(pompe ? { pompe } : {}),
  });
  return tutti;
}

// I termostati di Sandri (nomi veri, letti il 05/12/2026) e le pompe come le
// pubblica l'integrazione: Giorno stimata, Notte col rele' bloccato (avviso),
// Garage spenta, Ricircolo dal suo interruttore.
function clima(id, nome, azione, attuale, voluta) {
  return stato(id, azione === "off" ? "off" : "heat", { friendly_name: nome, hvac_action: azione, current_temperature: attuale, temperature: voluta });
}
const TERMOSTATI_SANDRI = Object.fromEntries([
  clima("climate.salotto", "Salotto", "heating", 17.5, 18),
  clima("climate.studio", "Studio", "off", 14.6, 4),
  clima("climate.bagno_piano_terra", "Bagno Piano Terra", "idle", 16.5, 16),
  clima("climate.camera_matrimoniale", "Camera Matrimoniale", "off", 14.2, 4),
  clima("climate.cameretta_1", "Cameretta 1", "heating", 18.1, 20),
  clima("climate.cameretta_2", "Cameretta 2", "off", 13.9, 4),
  clima("climate.bagno_primo_piano", "Bagno Primo Piano", "off", 14.2, 4),
  clima("climate.garage", "Garage", "off", 11.6, 4),
  stato("switch.rele_notte", "off", { friendly_name: "Rele' pompa notte" }),
  stato("switch.presa_ricircolo", "on", { friendly_name: "Presa ricircolo" }),
].map((s) => [s.entity_id, s]));

const POMPE_SANDRI = [
  { id: "sv1", nome: "Giorno", circuito: "riscaldamento", interruttore: null, entita: null,
    termostati: ["climate.salotto", "climate.studio", "climate.bagno_piano_terra"], chiamano: ["climate.salotto"],
    in_funzione: true, fonte: "stima", avviso: false },
  { id: "sv2", nome: "Notte", circuito: "riscaldamento", interruttore: "switch.rele_notte", entita: null,
    termostati: ["climate.camera_matrimoniale", "climate.cameretta_1", "climate.cameretta_2", "climate.bagno_primo_piano"],
    chiamano: ["climate.cameretta_1"], in_funzione: false, fonte: "interruttore", avviso: true },
  { id: "sv3", nome: "Garage", circuito: "riscaldamento", interruttore: null, entita: null,
    termostati: ["climate.garage"], chiamano: [], in_funzione: false, fonte: "stima", avviso: false },
  { id: "sv4", nome: "Ricircolo", circuito: "ricircolo", interruttore: "switch.presa_ricircolo", entita: null,
    termostati: [], chiamano: [], in_funzione: true, fonte: "interruttore", avviso: false },
];

export const CASI = {
  fermo: {
    titolo: "Di notte, tutto fermo (valori veri del 16/09)",
    stati: stati(
      { mandata: 29.5, ritorno: 28.5, esterna: 19, accumulo: 48.5, portata: 0, frequenza: 0, cop_riscaldamento: 0, cop_sanitario: 2.92,
        compressore: "off", sbrinamento: "off", boost: "off", vacanza: "off", guasto: "off" },
      { stato: "fermo", salto_termico: 1.0 }
    ),
  },
  marcia: {
    titolo: "In marcia sull'ACS",
    stati: stati(
      { mandata: 52.4, ritorno: 45.1, esterna: 7.5, accumulo: 51.2, portata: 13.6, frequenza: 46, cop_riscaldamento: 3.4, cop_sanitario: 2.91,
        compressore: "on", sbrinamento: "off", boost: "on", vacanza: "off", guasto: "off" },
      { stato: "in_marcia", salto_termico: 7.3 }
    ),
  },
  sbrinamento: {
    titolo: "Sbrinamento con guasto, accumulo non disponibile",
    stati: stati(
      { mandata: 24.1, ritorno: 26.8, esterna: -1.5, accumulo: "unavailable", portata: 9.2, frequenza: 30, cop_riscaldamento: 1.8, cop_sanitario: 2.4,
        compressore: "on", sbrinamento: "on", boost: "off", vacanza: "on", guasto: "on" },
      { stato: "guasto", salto_termico: -2.7 }
    ),
  },
  zone: {
    titolo: "Con le pompe di zona di Sandri (Notte col rele' bloccato)",
    stati: stati(
      { mandata: 35.2, ritorno: 30.4, esterna: 3.8, accumulo: 48.5, portata: 17.8, frequenza: 52, cop_riscaldamento: 3.4, cop_sanitario: 2.8,
        compressore: "on", sbrinamento: "off", boost: "off", vacanza: "off", guasto: "off" },
      { stato: "in_marcia", salto_termico: 4.8 },
      { pompe: POMPE_SANDRI, extra: TERMOSTATI_SANDRI }
    ),
  },
  senza_portata: {
    titolo: "Solo mandata, ritorno e compressore (niente portata)",
    stati: stati(
      { mandata: 40, ritorno: 35, compressore: "on" },
      { stato: "in_marcia", salto_termico: 5.0 },
      { entita: { mandata: ENTITA.mandata, ritorno: ENTITA.ritorno, compressore: ENTITA.compressore }, nome: "PdC piccola" }
    ),
  },
};

/** Un finto hass: gli stati del caso, piu' cio' che la card usa davvero. */
export function fintoHass(stati, scuro = false) {
  return {
    states: stati,
    locale: { language: "it" },
    themes: { darkMode: scuro },
    formatEntityState: (st) => {
      const unita = st.attributes.unit_of_measurement;
      if (st.state === "on") return "Attivo";
      if (st.state === "off") return "Inattivo";
      if (st.state === "unavailable") return "Non disponibile";
      const numero = Number(st.state);
      const testo = Number.isFinite(numero) ? numero.toLocaleString("it-IT") : st.state;
      return unita ? `${testo} ${unita}` : testo;
    },
  };
}
