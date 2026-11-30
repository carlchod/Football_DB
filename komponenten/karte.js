// Berlin-Karte: Überfahren zeigt einen Bezirk, Klick hält ihn fest, Klick auf einen Verein öffnet seine Seite.
// Stecknadeln zeigen die Spielstätten; Überfahren oder Anklicken öffnet darüber ein Feld mit Verein und Adresse.

function esc(text) {
  return String(text ?? "").replace(/[&<>"']/g, (z) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[z]));
}

function anzahl(n, eins, viele) { return `${n} ${n === 1 ? eins : viele}`; }

function bezirkHtml(name, b, fest) {
  const z = b.zahlen;
  const vereine = b.vereine.map((v) => `
    <li><button class="verein" data-verein="${v.id}" title="Seite von ${esc(v.name)} öffnen">
      <span class="name">${esc(v.name)}</span>
      <span class="zusatz">${esc(v.liga || "keine Mannschaft gemeldet")}${v.mannschaften > 1 ? `, ${v.mannschaften} Mannschaften` : ""}</span>
    </button></li>`).join("");
  const anlagen = b.anlagen.map((a) => `
    <li><span class="name">${esc(a.name)}</span>
      ${a.adresse ? `<span class="zusatz">${esc(a.adresse)}</span>` : ""}
      <span class="zusatz">${esc(a.plaetze || "keine Plätze erfasst")}</span>
      ${a.heim ? `<span class="zusatz">Heimspiele: ${esc(a.heim)}</span>` : ""}</li>`).join("");
  return `
    <div class="kopf"><h3>${esc(name)}</h3>
      ${fest ? '<button class="loesen" data-loesen="1">Alle Bezirke</button>' : ""}</div>
    <p class="zahlen">${anzahl(z.vereine, "Verein", "Vereine")} mit ${anzahl(z.mannschaften, "Mannschaft", "Mannschaften")},
      ${anzahl(z.anlagen, "Sportanlage", "Sportanlagen")} mit ${anzahl(z.plaetze, "Platz", "Plätzen")}</p>
    <h4>Vereine</h4><ul class="vereine">${vereine || '<li class="leer">Keine Vereine</li>'}</ul>
    <h4>Sportanlagen und Plätze</h4><ul class="anlagen">${anlagen || '<li class="leer">Keine Sportanlagen</li>'}</ul>`;
}

function uebersichtHtml(data) {
  const g = data.gesamt;
  const liste = Object.entries(data.bezirke)
    .sort((a, b) => a[0].localeCompare(b[0], "de"))
    .map(([name, b]) => `<li><button class="bezirk" data-waehlen="${esc(name)}">
        <span class="name">${esc(name)}</span><span class="zahl">${anzahl(b.zahlen.vereine, "Verein", "Vereine")}</span>
      </button></li>`).join("");
  return `
    <div class="kopf"><h3>Berlin</h3></div>
    <p class="zahlen">${g.vereine} Vereine und ${g.anlagen} Sportanlagen mit ${g.plaetze} Plätzen in ${g.bezirke} Bezirken.
      Fahre über einen Bezirk oder wähle ihn hier.</p>
    <ul class="bezirke">${liste}</ul>`;
}

const SVG = "http://www.w3.org/2000/svg";
// Stecknadel mit der Spitze im Punkt (0, 0); Kopf mit Loch
const NADEL = "M0,0 C-2.5,-6 -9,-11 -9,-18 A9,9 0 1 1 9,-18 C9,-11 2.5,-6 0,0 Z";

function blaseHtml(n, fest) {
  const vereine = n.vereine.length
    ? n.vereine.map((v) => `<button class="verein" data-verein="${v.id}" title="Profil von ${esc(v.name)} öffnen">${esc(v.name)}</button>`).join("")
    : '<span class="zusatz">Kein Verein trägt hier Heimspiele aus</span>';
  return `
    ${fest ? '<button class="schliessen" data-schliessen="1" aria-label="Schließen">×</button>' : ""}
    <span class="titel">${esc(n.name)}</span>
    <span class="adresse">${esc(n.adresse || "Adresse unbekannt")}</span>
    <span class="etikett">${n.vereine.length > 1 ? "Vereine" : "Verein"}</span>
    <span class="vereinsliste">${vereine}</span>
    ${n.plaetze ? `<span class="zusatz">${esc(n.plaetze)}</span>` : ""}`;
}

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const wurzel = parentElement.querySelector(".zk");
  const info = wurzel.querySelector(".zk-info");
  const z = parentElement.__zk || (parentElement.__zk = { fest: null, hover: null, nadel: null, nadelFest: false });
  const karte = wurzel.querySelector(".zk-karte");
  const blase = wurzel.querySelector(".zk-blase");
  const nadelGruppe = wurzel.querySelector(".zk-nadeln");
  z.data = data;
  z.senden = setTriggerValue;

  const zeigen = () => {
    const name = z.hover || z.fest;
    wurzel.querySelectorAll("path[data-bezirk]").forEach((p) => {
      p.classList.toggle("an", p.dataset.bezirk === name);
      p.classList.toggle("fest", p.dataset.bezirk === z.fest);
      p.setAttribute("aria-pressed", String(p.dataset.bezirk === z.fest));
    });
    wurzel.querySelectorAll("text[data-name]").forEach((t) => t.classList.toggle("an", t.dataset.name === name));
    const b = name && z.data.bezirke[name];
    info.innerHTML = b ? bezirkHtml(name, b, z.fest === name) : uebersichtHtml(z.data);
  };

  // Feld über der Stecknadel: Inhalt setzen, über der Nadel ausrichten und am Kartenrand halten
  const blaseZeigen = () => {
    const n = z.nadel !== null ? z.data.nadeln[z.nadel] : null;
    nadelGruppe.querySelectorAll("g.nadel").forEach((g) => g.classList.toggle("an", Number(g.dataset.i) === z.nadel));
    if (!n) { blase.hidden = true; return; }
    blase.innerHTML = blaseHtml(n, z.nadelFest);
    blase.hidden = false;
    const g = nadelGruppe.querySelector(`g.nadel[data-i="${z.nadel}"]`);
    const r = g.getBoundingClientRect(), k = karte.getBoundingClientRect();
    const breite = blase.offsetWidth, hoehe = blase.offsetHeight;
    const mitte = r.left + r.width / 2 - k.left;
    let links = Math.min(Math.max(mitte - breite / 2, 4), k.width - breite - 4);
    let oben = r.top - k.top - hoehe - 10;
    blase.classList.toggle("unten", oben < 0);
    if (oben < 0) oben = r.bottom - k.top + 10;
    blase.style.left = `${links}px`;
    blase.style.top = `${oben}px`;
    blase.style.setProperty("--spitze", `${Math.min(Math.max(mitte - links, 14), breite - 14)}px`);
  };
  let schliessenNach = null;
  const nadelAn = (i, fest) => {
    clearTimeout(schliessenNach);
    if (z.nadelFest && !fest && z.nadel !== i) return;   // ein festgehaltenes Feld bleibt beim Überfahren
    z.nadel = i; z.nadelFest = fest || (z.nadelFest && z.nadel === i);
    z.hover = z.data.nadeln[i].bezirk;
    zeigen(); blaseZeigen();
  };
  const nadelAus = () => {
    if (z.nadelFest) return;
    schliessenNach = setTimeout(() => { z.nadel = null; z.hover = null; zeigen(); blaseZeigen(); }, 180);
  };

  // Stecknadeln bei jedem Aufruf neu setzen (die Daten können sich ändern)
  nadelGruppe.replaceChildren();
  (z.data.nadeln || []).forEach((n, i) => {
    const g = document.createElementNS(SVG, "g");
    g.setAttribute("class", "nadel");
    g.setAttribute("transform", `translate(${n.x} ${n.y})`);
    g.setAttribute("tabindex", "0");
    g.setAttribute("role", "button");
    g.setAttribute("aria-label", `${n.name}, ${n.adresse || ""}`);
    g.dataset.i = String(i);
    const kopf = document.createElementNS(SVG, "path");
    kopf.setAttribute("d", NADEL);
    const loch = document.createElementNS(SVG, "circle");
    loch.setAttribute("cx", "0"); loch.setAttribute("cy", "-18"); loch.setAttribute("r", "3.6");
    g.append(kopf, loch);
    g.addEventListener("mouseenter", () => nadelAn(i, false));
    g.addEventListener("mouseleave", nadelAus);
    g.addEventListener("click", (e) => { e.stopPropagation(); nadelAn(i, true); });
    g.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); nadelAn(i, true); }
      if (e.key === "Escape") { z.nadel = null; z.nadelFest = false; blaseZeigen(); }
    });
    nadelGruppe.append(g);
  });

  if (!wurzel.__verdrahtet) {
    wurzel.__verdrahtet = true;
    wurzel.querySelectorAll("path[data-bezirk]").forEach((p) => {
      const name = p.dataset.bezirk;
      p.addEventListener("mouseenter", () => { z.hover = name; zeigen(); });
      p.addEventListener("mouseleave", () => { z.hover = null; zeigen(); });
      p.addEventListener("click", () => { z.fest = z.fest === name ? null : name; zeigen(); });
      p.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); z.fest = z.fest === name ? null : name; zeigen(); }
      });
    });
    blase.addEventListener("mouseenter", () => clearTimeout(schliessenNach));
    blase.addEventListener("mouseleave", nadelAus);
    blase.addEventListener("click", (e) => {
      const ziel = e.target.closest("button");
      if (!ziel) return;
      if (ziel.dataset.verein) { z.senden("verein", Number(ziel.dataset.verein)); return; }
      if (ziel.dataset.schliessen) { z.nadel = null; z.nadelFest = false; z.hover = null; zeigen(); blaseZeigen(); }
    });
    // Klick auf die Karte außerhalb der Nadeln schließt ein festgehaltenes Feld
    karte.addEventListener("click", (e) => {
      if (z.nadelFest && !e.target.closest(".zk-blase") && !e.target.closest("g.nadel")) {
        z.nadel = null; z.nadelFest = false; blaseZeigen();
      }
    });
    info.addEventListener("click", (e) => {
      const ziel = e.target.closest("button");
      if (!ziel) return;
      if (ziel.dataset.verein) { z.senden("verein", Number(ziel.dataset.verein)); return; }
      if (ziel.dataset.waehlen) { z.fest = ziel.dataset.waehlen; z.hover = null; }
      if (ziel.dataset.loesen) { z.fest = null; z.hover = null; }
      zeigen();
    });
  }
  zeigen();
  blaseZeigen();
}
