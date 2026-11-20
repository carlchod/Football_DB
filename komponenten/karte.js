// Berlin-Karte: Überfahren zeigt einen Bezirk, Klick hält ihn fest, Klick auf einen Verein öffnet seine Seite.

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

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  const wurzel = parentElement.querySelector(".zk");
  const info = wurzel.querySelector(".zk-info");
  const z = parentElement.__zk || (parentElement.__zk = { fest: null, hover: null });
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
}
