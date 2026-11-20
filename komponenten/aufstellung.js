// Teambuilder: Formation wählen, Spieler auf Positionen und die Ersatzbank setzen.
// Der Stand lebt hier im Browser und geht nach jeder Änderung per setStateValue an Python.
// Neu aus den Daten übernommen wird er nur, wenn sich data.token ändert (anderes Spiel, nach dem Speichern).

const GRUPPEN = ["Tor", "Abwehr", "Mittelfeld", "Sturm"];
const KURZ = { Tor: "TW", Abwehr: "ABW", Mittelfeld: "MF", Sturm: "ST" };

function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (z) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[z]));
}

function neuerStand(data) {
  const s = data.stand || {};
  const start = (s.start || []).slice(0, 11);
  while (start.length < 11) start.push(null);
  const bank = (s.bank || []).slice(0, data.bankPlaetze);
  while (bank.length < data.bankPlaetze) bank.push(null);
  return { formation: s.formation in data.formationen ? s.formation : Object.keys(data.formationen)[0],
           start, bank, aktiv: null, filter: "Alle", hinweis: "" };
}

// Spieler beim Formationswechsel neu verteilen: zuerst auf Positionen ihrer Gruppe, dann auf den Rest
function umverteilen(z, data, neueFormation) {
  const plaetze = data.formationen[neueFormation];
  const gruppeVon = Object.fromEntries(data.spieler.map((p) => [p.id, p.pos]));
  const rest = z.start.filter((id) => id !== null);
  const start = plaetze.map(() => null);
  plaetze.forEach((p, i) => {
    const j = rest.findIndex((id) => gruppeVon[id] === p.g);
    if (j >= 0) start[i] = rest.splice(j, 1)[0];
  });
  start.forEach((id, i) => { if (id === null && rest.length) start[i] = rest.shift(); });
  z.start = start;
  z.formation = neueFormation;
}

function ort(z, id) {
  let i = z.start.indexOf(id);
  if (i >= 0) return "s" + i;
  i = z.bank.indexOf(id);
  return i >= 0 ? "b" + i : null;
}
function holen(z, platz) { return platz[0] === "s" ? z.start[+platz.slice(1)] : z.bank[+platz.slice(1)]; }
function setzen(z, platz, id) {
  if (platz[0] === "s") z.start[+platz.slice(1)] = id; else z.bank[+platz.slice(1)] = id;
}

// Spieler auf einen Platz setzen. Steht dort schon jemand, wechselt dieser auf den alten Platz des Spielers.
function einsetzen(z, platz, id) {
  const alterPlatz = ort(z, id);
  const bisher = holen(z, platz);
  if (alterPlatz === platz) return;
  if (alterPlatz) setzen(z, alterPlatz, bisher);
  setzen(z, platz, id);
}

function freierPlatz(z, data, id) {
  const spieler = data.spieler.find((p) => p.id === id);
  const plaetze = data.formationen[z.formation];
  let i = plaetze.findIndex((p, k) => z.start[k] === null && p.g === spieler.pos);
  if (i < 0) i = z.start.findIndex((x) => x === null);
  if (i >= 0) return "s" + i;
  const b = z.bank.findIndex((x) => x === null);
  return b >= 0 ? "b" + b : null;
}

function gesperrt(data, p) { return p.sperre && !data.gesperrteErlaubt; }

function automatisch(z, data) {
  const frei = () => data.spieler.filter((p) => !p.sperre && ort(z, p.id) === null);
  data.formationen[z.formation].forEach((pl, i) => {
    if (z.start[i] !== null) return;
    const p = frei().find((q) => q.pos === pl.g);
    if (p) z.start[i] = p.id;
  });
  z.start.forEach((x, i) => { if (x === null) { const p = frei()[0]; if (p) z.start[i] = p.id; } });
  // Auf die Bank zuerst ein zweiter Torhüter, dann die übrigen nach Rückennummer
  const reihenfolge = () => [...frei().filter((p) => p.pos === "Tor"), ...frei().filter((p) => p.pos !== "Tor")];
  z.bank.forEach((x, i) => { if (x === null) { const p = reihenfolge()[0]; if (p) z.bank[i] = p.id; } });
}

function senden(z, setStateValue) {
  setStateValue("aufstellung", { formation: z.formation, start: z.start.slice(), bank: z.bank.filter((x) => x !== null) });
}

// ------------------------------------------------------------------ Darstellung

function karte(data, z, platz, info) {
  const id = holen(z, platz);
  const p = id === null ? null : data.spieler.find((q) => q.id === id);
  const aktiv = z.aktiv === platz ? " aktiv" : "";
  const kuerzel = info ? info.k : p ? KURZ[p.pos] : "Bank";
  const titel = info ? info.t : "Ersatzbank";
  if (!p) {
    return `<button class="karte leer${aktiv}" data-platz="${platz}" title="${esc(titel)}: frei"
              aria-label="${esc(titel)}, frei${aktiv ? ", ausgewählt" : ""}">
              <span class="kuerzel">${esc(kuerzel)}</span><span class="plus" aria-hidden="true">+</span></button>`;
  }
  const fremd = info && p.pos !== info.g;
  const sperre = p.sperre ? " gesperrt" : "";
  const hinweis = [fremd ? `spielt sonst ${p.pos}` : "", p.sperre ? `gesperrt: ${p.sperre}` : ""].filter(Boolean).join("; ");
  return `<div class="karte-rahmen">
      <button class="karte${aktiv}${sperre}${fremd ? " fremd" : ""}" data-platz="${platz}"
              title="${esc(titel)}: ${esc(p.name)}${hinweis ? " (" + esc(hinweis) + ")" : ""}"
              aria-label="${esc(titel)}: ${esc(p.name)}${hinweis ? ", " + esc(hinweis) : ""}${aktiv ? ", ausgewählt" : ""}">
        <span class="kuerzel">${esc(kuerzel)}${fremd ? '<i class="fremd-punkt" aria-hidden="true"></i>' : ""}</span>
        <span class="nr">${esc(p.nr)}</span>
        <span class="name">${esc(p.nachname)}</span>
      </button>
      <button class="weg" data-weg="${platz}" title="${esc(p.name)} herausnehmen" aria-label="${esc(p.name)} herausnehmen">×</button>
    </div>`;
}

function zeichnen(wurzel, data, z) {
  const plaetze = data.formationen[z.formation];
  const startZahl = z.start.filter((x) => x !== null).length;
  const bankZahl = z.bank.filter((x) => x !== null).length;
  const aktivInfo = z.aktiv && z.aktiv[0] === "s" ? plaetze[+z.aktiv.slice(1)] : null;
  let hinweis = z.hinweis;
  if (!hinweis) {
    hinweis = z.aktiv
      ? `Wähle rechts einen Spieler für ${aktivInfo ? aktivInfo.t : "die Ersatzbank"}. Ein Klick auf eine andere Position tauscht.`
      : "Klicke eine Position auf dem Platz oder direkt einen Spieler in der Liste.";
  }

  const formationen = Object.keys(data.formationen).map((f) =>
    `<button class="chip${f === z.formation ? " an" : ""}" data-formation="${f}" aria-pressed="${f === z.formation}">${f}</button>`).join("");

  const feld = plaetze.map((info, i) =>
    `<div class="pos" style="left:${info.x}%;top:${info.y}%">${karte(data, z, "s" + i, info)}</div>`).join("");
  const bank = z.bank.map((_, i) => `<div class="bankplatz">${karte(data, z, "b" + i, null)}</div>`).join("");

  const filter = ["Alle", ...GRUPPEN].map((g) =>
    `<button class="chip klein${z.filter === g ? " an" : ""}" data-filter="${g}" aria-pressed="${z.filter === g}">${g}</button>`).join("");
  const liste = data.spieler
    .filter((p) => z.filter === "Alle" || p.pos === z.filter)
    .map((p) => {
      const wo = ort(z, p.id);
      const status = wo === null ? "" : wo[0] === "s" ? plaetze[+wo.slice(1)].k : "Bank";
      const gesp = gesperrt(data, p);
      const passt = aktivInfo && p.pos === aktivInfo.g ? " passt" : "";
      return `<li><button class="spieler${wo ? " gesetzt" : ""}${p.sperre ? " gesperrt" : ""}${passt}" data-spieler="${p.id}"
                 ${gesp ? "disabled" : ""} title="${esc(p.sperre ? "Gesperrt: " + p.sperre : p.name)}">
          <span class="nr">${esc(p.nr)}</span>
          <span class="wer"><span class="name">${esc(p.name)}</span>
            <span class="zusatz">${esc(p.pos)}${p.sperre ? ", gesperrt" : ""}</span></span>
          <span class="status">${esc(status)}</span>
        </button></li>`;
    }).join("");

  wurzel.innerHTML = `
    <div class="leiste">
      <div class="formationen" role="group" aria-label="Formation">${formationen}</div>
      <div class="aktionen">
        <button class="knopf" data-aktion="auto">Automatisch aufstellen</button>
        <button class="knopf" data-aktion="leeren">Alle herausnehmen</button>
      </div>
    </div>
    <p class="hinweis">${esc(hinweis)}</p>
    <div class="buehne">
      <div class="links">
        <div class="platz">
          <svg class="linien" viewBox="0 0 68 80" aria-hidden="true">
            <rect x="1" y="1" width="66" height="78"/><line x1="1" y1="40" x2="67" y2="40"/>
            <circle cx="34" cy="40" r="7"/><circle cx="34" cy="40" r=".6" class="punkt"/>
            <rect x="14" y="1" width="40" height="12.5"/><rect x="24.5" y="1" width="19" height="4.5"/>
            <rect x="14" y="66.5" width="40" height="12.5"/><rect x="24.5" y="74.5" width="19" height="4.5"/>
            <path d="M28 13.5 A6.5 6.5 0 0 0 40 13.5"/><path d="M28 66.5 A6.5 6.5 0 0 1 40 66.5"/>
          </svg>
          ${feld}
        </div>
        <div class="bank">
          <div class="bankkopf"><span>Ersatzbank</span><span>${bankZahl} von ${data.bankPlaetze}</span></div>
          <div class="bankreihe">${bank}</div>
        </div>
      </div>
      <div class="rechts">
        <div class="kaderkopf"><span>Kader</span><span>Startelf ${startZahl} von 11</span></div>
        <div class="filter" role="group" aria-label="Position filtern">${filter}</div>
        <ul class="liste">${liste || '<li class="leer-liste">Keine Spieler auf dieser Position.</li>'}</ul>
      </div>
    </div>`;
}

export default function (component) {
  const { data, setStateValue, parentElement } = component;
  const wurzel = parentElement.querySelector(".zb");
  let z = parentElement.__zb;
  if (!z || z.token !== data.token) {
    z = parentElement.__zb = neuerStand(data);
    z.token = data.token;
  }
  z.data = data;

  if (!wurzel.__verdrahtet) {
    wurzel.__verdrahtet = true;
    wurzel.addEventListener("click", (e) => {
      const z = parentElement.__zb;
      const data = z.data;
      const ziel = e.target.closest("button");
      if (!ziel || ziel.disabled) return;
      z.hinweis = "";
      let geaendert = false;

      if (ziel.dataset.formation) {
        if (ziel.dataset.formation !== z.formation) { umverteilen(z, data, ziel.dataset.formation); geaendert = true; }
        z.aktiv = null;
      } else if (ziel.dataset.filter) {
        z.filter = ziel.dataset.filter;
      } else if (ziel.dataset.weg) {
        setzen(z, ziel.dataset.weg, null);
        if (z.aktiv === ziel.dataset.weg) z.aktiv = null;
        geaendert = true;
      } else if (ziel.dataset.platz) {
        const platz = ziel.dataset.platz;
        if (z.aktiv === platz) {
          z.aktiv = null;
        } else if (z.aktiv && holen(z, z.aktiv) !== null) {
          // Belegte Position ausgewählt, andere angeklickt: die beiden tauschen
          const a = holen(z, z.aktiv), b = holen(z, platz);
          setzen(z, z.aktiv, b); setzen(z, platz, a);
          z.aktiv = null; geaendert = true;
        } else {
          z.aktiv = platz;
          if (platz[0] === "s") z.filter = data.formationen[z.formation][+platz.slice(1)].g;
        }
      } else if (ziel.dataset.spieler) {
        const id = +ziel.dataset.spieler;
        const platz = z.aktiv || freierPlatz(z, data, id);
        if (!platz) {
          z.hinweis = "Startelf und Ersatzbank sind voll. Nimm erst jemanden heraus oder wähle eine Position zum Tauschen.";
        } else {
          einsetzen(z, platz, id);
          z.aktiv = null; geaendert = true;
        }
      } else if (ziel.dataset.aktion === "auto") {
        automatisch(z, data); z.aktiv = null; geaendert = true;
      } else if (ziel.dataset.aktion === "leeren") {
        z.start = z.start.map(() => null); z.bank = z.bank.map(() => null); z.aktiv = null; geaendert = true;
      }

      // Fokus nach dem Neuzeichnen an dieselbe Stelle setzen (Tastaturbedienung)
      const merkmal = ["platz", "spieler", "formation", "filter", "aktion"].find((m) => ziel.dataset[m] !== undefined);
      const wert = merkmal ? ziel.dataset[merkmal] : null;
      zeichnen(wurzel, data, z);
      if (merkmal) {
        const neu = wurzel.querySelector(`[data-${merkmal}="${CSS.escape(wert)}"]`);
        if (neu) neu.focus({ preventScroll: true });
      }
      if (geaendert) senden(z, setStateValue);
    });
    wurzel.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && parentElement.__zb.aktiv) {
        parentElement.__zb.aktiv = null;
        zeichnen(wurzel, parentElement.__zb.data, parentElement.__zb);
      }
    });
  }
  zeichnen(wurzel, data, z);
}
