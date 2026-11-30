"""Öffentliche Seiten: Spieltag, Tabelle, Spielbericht, Berlin-Karte.

Tabelle, Torjäger und Fairplay-Tabelle einer Staffel sind eigene Funktionen, weil das Vereinsprofil
(seiten/profil.py) sie für die Wettbewerbe einer Mannschaft ebenfalls zeigt.
"""

from html import escape

import pandas as pd
import streamlit as st

import db
import komponenten
import ui


# ------------------------------------------------------------------ Spieltag (Startseite)

def _spieltage(staffel_id):
    return db.abfrage("""
        SELECT spieltag, min(anstoss_zeit) AS von, max(anstoss_zeit) AS bis,
               count(*) FILTER (WHERE status = 'gespielt') AS gespielt, count(*) AS spiele
        FROM v_spiel WHERE staffel_id = %s GROUP BY spieltag ORDER BY spieltag""", (staffel_id,))


def _bericht_oeffnen(spiel_id):
    st.session_state["bericht_spiel_id"] = int(spiel_id)
    st.switch_page(ui.SEITEN["spielbericht"])


def seite_spieltag():
    staffel_id = ui.staffel_waehler()
    tage = _spieltage(staffel_id)
    gespielte = tage.loc[tage["gespielt"] > 0, "spieltag"]
    standard = int(gespielte.max()) if not gespielte.empty else 1
    schluessel = f"spieltag_{staffel_id}"
    if schluessel not in st.session_state:
        st.session_state[schluessel] = standard
    nummern = [int(n) for n in tage["spieltag"]]
    if st.session_state[schluessel] not in nummern:
        st.session_state[schluessel] = standard

    nr = int(st.session_state[schluessel])
    zeile = tage[tage["spieltag"] == nr].iloc[0]
    st.title(f"{nr}. Spieltag")
    von, bis = zeile["von"], zeile["bis"]
    st.caption(ui.staffel_name(staffel_id) + ", " + (ui.datum_lang(von) if von.date() == bis.date()
               else f"{ui.datum_lang(von)} bis {ui.datum_lang(bis)}"))

    def zeitraum(r):
        a, b = r["von"], r["bis"]
        text = ui.datum_kurz(a) if a.date() == b.date() else f"{ui.datum_kurz(a)} bis {ui.datum_kurz(b)}"
        return text + (", aktueller Spieltag" if int(r["spieltag"]) == standard else "")
    ui.blaettern(nummern, nr, schluessel, hinweise={int(r["spieltag"]): zeitraum(r) for _, r in tage.iterrows()},
                 zurueck="Vorheriger Spieltag", weiter="Nächster Spieltag")

    spiele = db.abfrage("""
        SELECT spiel_id, anstoss_zeit, heim, gast, tore_heim, tore_gast, status, sportanlage, platz
        FROM v_spiel WHERE staffel_id = %s AND spieltag = %s ORDER BY anstoss_zeit, heim""", (staffel_id, nr))

    links, rechts = st.columns([5, 2], gap="large")
    with links:
        for _, spiel in spiele.iterrows():
            with st.container(border=True):
                text, knopf = st.columns([6, 1.3], vertical_alignment="center")
                text.markdown(ui.spielzeile(spiel), unsafe_allow_html=True)
                if spiel["status"] == "gespielt":
                    knopf.button("Spielbericht", key=f"b{spiel['spiel_id']}", width="stretch",
                                 on_click=_bericht_oeffnen, args=(spiel["spiel_id"],))
    with rechts:
        st.subheader("Tabelle")
        tabelle = db.abfrage("SELECT * FROM v_tabelle WHERE staffel_id = %s ORDER BY platz, mannschaft",
                             (staffel_id,))
        auf, ab = ui.zonen(staffel_id)
        st.markdown(ui.tabelle_html(tabelle, kompakt=True, aufsteiger=auf, absteiger=ab), unsafe_allow_html=True)
        if auf or ab:
            st.caption(ui.zonen_text(auf, ab))
        st.page_link(ui.SEITEN["tabelle"], label="Ganze Tabelle und Torjäger", icon=":material/table:")


# ------------------------------------------------------------------ Tabelle, Torjäger, Fairplay

def liga_tabelle(staffel_id: int, markiert: int | None = None):
    """Tabelle einer Staffel mit Auf- und Abstiegszone; `markiert` hebt eine Mannschaft hervor."""
    df = db.abfrage("SELECT * FROM v_tabelle WHERE staffel_id = %s ORDER BY platz, mannschaft", (staffel_id,))
    auf, ab = ui.zonen(staffel_id)
    st.markdown(ui.tabelle_html(df, aufsteiger=auf, absteiger=ab, markiert=markiert), unsafe_allow_html=True)
    abzug = df[df["punkteabzug"] > 0]
    hinweise = [f"* {r['mannschaft']}: {r['punkteabzug']} Punkte Abzug" for _, r in abzug.iterrows()]
    zonen = ui.zonen_text(auf, ab)
    st.caption((zonen + ". " if zonen else "") + "Form: die letzten fünf Spiele, das jüngste zuerst. "
               + " ".join(hinweise))


def liga_torjaeger(staffel_id: int, quelle: str):
    """Torjägerliste; ein Klick öffnet das Spielerprofil. `quelle` unterscheidet die Tabellen der Seiten."""
    df = db.abfrage("""SELECT platz, person_id, spieler, mannschaft, position, tore FROM v_torjaeger
                       WHERE staffel_id = %s AND platz <= 20 ORDER BY platz, spieler""", (staffel_id,))
    name = f"torjaeger_{quelle}"
    st.caption("Klicke einen Spieler an, um sein Profil zu öffnen.")
    auswahl = st.dataframe(
        df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
        key=f"{ui.schluessel(name)}_{staffel_id}",
        column_order=["platz", "spieler", "mannschaft", "position", "tore"], column_config={
            "platz": st.column_config.NumberColumn("Pl.", width="small"),
            "spieler": "Spieler", "mannschaft": "Mannschaft", "position": "Position",
            "tore": st.column_config.ProgressColumn("Tore", format="%d", min_value=0,
                                                    max_value=int(df["tore"].max()) if not df.empty else 1)})
    if auswahl.selection.rows:
        ui.profil_oeffnen("s", df.iloc[auswahl.selection.rows[0]]["person_id"], name)


def liga_fairplay(staffel_id: int, markiert: int | None = None):
    df = db.abfrage("""
        SELECT t.teilnahme_id, t.mannschaft,
               count(*) FILTER (WHERE ka.art = 'Gelb')     AS gelb,
               count(*) FILTER (WHERE ka.art = 'Gelb-Rot') AS gelb_rot,
               count(*) FILTER (WHERE ka.art = 'Rot')      AS rot,
               coalesce(sum(CASE ka.art WHEN 'Gelb' THEN 1 WHEN 'Gelb-Rot' THEN 3 WHEN 'Rot' THEN 5 END), 0) AS punkte
        FROM v_teilnahme t
        LEFT JOIN kader k           ON k.teilnahme_id = t.teilnahme_id
        LEFT JOIN spieltag_kader sk ON sk.kader_id = k.kader_id
        LEFT JOIN karte ka          ON ka.spieltag_kader_id = sk.spieltag_kader_id
        WHERE t.staffel_id = %s
        GROUP BY t.teilnahme_id, t.mannschaft ORDER BY punkte, t.mannschaft""", (staffel_id,))
    df.insert(0, "platz", df["punkte"].rank(method="min").astype(int))
    st.caption("Wenige Punkte bedeuten faires Spiel: Gelbe Karte 1, Gelb-Rote Karte 3, Rote Karte 5 Punkte.")
    ansicht = df.drop(columns="teilnahme_id")
    if markiert is not None:
        eigene = df["teilnahme_id"].astype(int) == markiert
        ansicht = ansicht.style.apply(
            lambda zeile: ["background-color: #FBF3D5; font-weight: 700" if eigene.iat[zeile.name] else ""
                           for _ in zeile], axis=1)
    st.dataframe(ansicht, hide_index=True, width="stretch", column_config={
        "platz": st.column_config.NumberColumn("Pl.", width="small"), "mannschaft": "Mannschaft",
        "gelb": "Gelb", "gelb_rot": "Gelb-Rot", "rot": "Rot", "punkte": "Fairplay-Punkte"})


def seite_tabelle():
    staffel_id = ui.staffel_waehler()
    st.title(ui.staffel_name(staffel_id))
    reiter = st.tabs(["Tabelle", "Torjäger", "Fairplay-Tabelle"])
    with reiter[0]:
        liga_tabelle(staffel_id)
        ui.technik(
            "Die Tabelle wird berechnet, nicht gespeichert",
            "In `spiel` gibt es keine Ergebnisspalten. Die View `v_spiel` zählt die Tore je Mannschaft aus der "
            "Tabelle `tor`, `v_tabelle` rechnet daraus Punkte, Tordifferenz und Form und zieht den "
            "`punkteabzug` aus `staffel_teilnahme` ab. Ein Spiel zählt, sobald der Anstoß vorbei ist und beide "
            "Mannschaften ihre Aufstellung freigegeben haben. Wie viele Plätze oben und unten als Auf- und "
            "Abstiegszone markiert werden, steht je Staffel in `staffel.aufsteiger` und `staffel.absteiger`.",
            "SELECT platz, mannschaft, spiele, siege, unentschieden, niederlagen, tore, gegentore, punkte, form\n"
            "FROM v_tabelle WHERE staffel_id = :staffel ORDER BY platz;\n\n"
            "SELECT aufsteiger, absteiger FROM staffel WHERE staffel_id = :staffel;")
    with reiter[1]:
        liga_torjaeger(staffel_id, "tabelle")
    with reiter[2]:
        liga_fairplay(staffel_id)


# ------------------------------------------------------------------ Spielbericht

def seite_spielbericht():
    # Aufruf aus dem Spieltag: Staffel, Spieltag und Spiel vorbelegen
    if "bericht_spiel_id" in st.session_state:
        sid = st.session_state.pop("bericht_spiel_id")
        info = db.abfrage("SELECT staffel_id, spieltag FROM v_spiel WHERE spiel_id = %s", (sid,))
        if not info.empty:
            st.session_state["staffel"] = int(info.at[0, "staffel_id"])
            st.session_state["bericht_spieltag"] = int(info.at[0, "spieltag"])
            st.session_state["bericht_spiel"] = sid

    staffel_id = ui.staffel_waehler()
    spiele = db.abfrage("""SELECT spiel_id, spieltag, heim, gast, anstoss_zeit, status FROM v_spiel
                           WHERE staffel_id = %s ORDER BY spieltag, anstoss_zeit, heim""", (staffel_id,))
    gespielt = spiele[spiele["status"] == "gespielt"]
    tage = sorted(spiele["spieltag"].unique().tolist())
    if st.session_state.get("bericht_spieltag") not in tage:
        st.session_state["bericht_spieltag"] = int(gespielt["spieltag"].max()) if not gespielt.empty else tage[0]

    a, b = st.columns([1, 3])
    nr = a.selectbox("Spieltag", tage, key="bericht_spieltag", format_func=lambda n: f"{n}. Spieltag")
    auswahl = spiele[spiele["spieltag"] == nr]
    ids = [int(i) for i in auswahl["spiel_id"]]
    namen = {int(r["spiel_id"]): f"{r['heim']} gegen {r['gast']}" for _, r in auswahl.iterrows()}
    if st.session_state.get("bericht_spiel") not in ids:
        st.session_state["bericht_spiel"] = ids[0]
    spiel_id = b.selectbox("Spiel", ids, key="bericht_spiel", format_func=namen.get)

    spiel = db.abfrage("SELECT * FROM v_spiel WHERE spiel_id = %s", (spiel_id,)).iloc[0]
    st.markdown(f'<div class="zl-kopf"><div class="team heim">{escape(spiel["heim"])}</div>'
                f'{ui.tafel(spiel, gross=True)}<div class="team">{escape(spiel["gast"])}</div></div>',
                unsafe_allow_html=True)
    sr = db.abfrage("""SELECT ss.rolle, p.vorname || ' ' || p.nachname AS name FROM spiel_schiedsrichter ss
                       JOIN person p ON p.person_id = ss.person_id WHERE ss.spiel_id = %s
                       ORDER BY CASE ss.rolle WHEN 'Schiedsrichter' THEN 0 ELSE 1 END, ss.rolle""", (spiel_id,))
    zeilen = [f"{ui.datum_lang(spiel['anstoss_zeit'])}, {ui.uhrzeit(spiel['anstoss_zeit'])} Uhr",
              f"{spiel['sportanlage']}, {spiel['platz']} ({spiel['belag']})"]
    if not sr.empty:
        zeilen.append(", ".join(f"{r['rolle']}: {r['name']}" for _, r in sr.iterrows()))
    st.markdown(f'<div class="zl-meta" style="text-align:center">{"<br>".join(escape(z) for z in zeilen)}</div>',
                unsafe_allow_html=True)

    if spiel["status"] in ("angesetzt", "bericht_fehlt"):
        st.info("Für dieses Spiel liegt noch kein Spielbericht vor." if spiel["status"] == "bericht_fehlt"
                else "Dieses Spiel ist noch nicht gespielt.", icon=":material/schedule:")
        return

    bogen, ereignisse = ui.spielbericht_daten(spiel_id)
    st.subheader("Spielverlauf")
    st.markdown(ui.verlauf_html(spiel, bogen, ereignisse), unsafe_allow_html=True)
    st.subheader("Aufstellungen")
    heim, gast = st.columns(2, gap="large")
    with heim:
        st.markdown(f"**{spiel['heim']}**")
        st.markdown(ui.aufstellung_html(bogen, ereignisse, int(spiel["heim_teilnahme_id"])), unsafe_allow_html=True)
    with gast:
        st.markdown(f"**{spiel['gast']}**")
        st.markdown(ui.aufstellung_html(bogen, ereignisse, int(spiel["gast_teilnahme_id"])), unsafe_allow_html=True)
    ui.technik(
        "Ereignisse als Spezialisierung",
        "Jedes Ereignis steht in `spielereignis` (Spiel und Minute) und genau einer der Tabellen `tor`, `karte` "
        "oder `wechsel`. Diese verweisen auf den Eintrag im Spielberichtsbogen (`spieltag_kader`), damit nur "
        "Spieler vorkommen, die für dieses Spiel gemeldet waren. Der Spielstand im Verlauf wird beim Lesen "
        "hochgezählt.")


# ------------------------------------------------------------------ Berlin-Karte

def _adresse(r) -> str:
    return "" if pd.isna(r["strasse"]) else f"{r['strasse']} {int(r['hausnummer'])}, {int(r['plz'])} Berlin"


def seite_karte():
    st.title("Vereine und Plätze in Berlin")
    st.caption("Fahre mit der Maus über einen Bezirk, um seine Vereine und Sportanlagen zu sehen; auf dem Handy "
               "tippst du ihn an. Ein Klick hält den Bezirk fest. Die roten Nadeln sind die Heimstadien der Vereine: Überfahren "
               "oder Antippen zeigt Verein und Adresse. Ein Klick auf einen Verein öffnet sein Profil.")
    vereine = db.abfrage("""
        SELECT v.verein_id, v.name, b.name AS bezirk, count(t.teilnahme_id) AS mannschaften,
               (array_agg(s.name ORDER BY s.ebene, s.nummer, t.nummer))[1] AS liga
        FROM verein v JOIN bezirk b ON b.bezirk_id = v.bezirk_id
        LEFT JOIN v_teilnahme t ON t.verein_id = v.verein_id
        LEFT JOIN v_staffel s   ON s.staffel_id = t.staffel_id
        GROUP BY v.verein_id, v.name, b.name ORDER BY v.name""")
    anlagen = db.abfrage("""
        SELECT sa.sportanlage_id, sa.name, b.name AS bezirk, sa."straße" AS strasse, sa.hausnummer, sa.plz,
               sa.breitengrad, sa.laengengrad, count(p.platz_id) AS plaetze_anzahl,
               string_agg(p.name || ' (' || p.belag || ')', ', ' ORDER BY p.name) AS plaetze,
               (SELECT string_agg(DISTINCT v.name, ', ') FROM mannschaft m JOIN platz hp ON hp.platz_id = m.heimplatz_id
                  JOIN verein v ON v.verein_id = m.verein_id
                 WHERE hp.sportanlage_id = sa.sportanlage_id) AS heim,
               (SELECT json_agg(DISTINCT jsonb_build_object('id', v.verein_id, 'name', v.name))
                  FROM mannschaft m JOIN platz hp ON hp.platz_id = m.heimplatz_id
                  JOIN verein v ON v.verein_id = m.verein_id
                 WHERE hp.sportanlage_id = sa.sportanlage_id) AS heimvereine
        FROM sportanlage sa JOIN bezirk b ON b.bezirk_id = sa.bezirk_id
        LEFT JOIN platz p ON p.sportanlage_id = sa.sportanlage_id
        GROUP BY sa.sportanlage_id, sa.name, b.name ORDER BY sa.name""")
    bezirke = {}
    for name in db.abfrage("SELECT name FROM bezirk ORDER BY name")["name"]:
        v = vereine[vereine["bezirk"] == name]
        a = anlagen[anlagen["bezirk"] == name]
        bezirke[name] = {
            "vereine": [{"id": int(r["verein_id"]), "name": r["name"], "liga": r["liga"],
                         "mannschaften": int(r["mannschaften"])} for _, r in v.iterrows()],
            "anlagen": [{"name": r["name"], "adresse": _adresse(r), "plaetze": r["plaetze"], "heim": r["heim"]}
                        for _, r in a.iterrows()],
            "zahlen": {"vereine": len(v), "mannschaften": int(v["mannschaften"].sum()), "anlagen": len(a),
                       "plaetze": int(a["plaetze_anzahl"].sum())}}
    gesamt = {"vereine": len(vereine), "anlagen": len(anlagen), "plaetze": int(anlagen["plaetze_anzahl"].sum()),
              "bezirke": len(bezirke)}
    # Stecknadeln nur für Heimstadien: Anlagen mit Koordinaten, denen ein Verein zugeordnet ist
    nadeln = []
    for _, r in anlagen[anlagen["breitengrad"].notna() & anlagen["heimvereine"].notna()].iterrows():
        x, y = komponenten.karten_punkt(r["breitengrad"], r["laengengrad"])
        nadeln.append({"x": x, "y": y, "name": r["name"], "adresse": _adresse(r), "plaetze": r["plaetze"],
                       "bezirk": r["bezirk"],
                       "vereine": sorted(r["heimvereine"] or [], key=lambda v: v["name"])})

    verein_id = komponenten.berlin_karte(bezirke, gesamt, nadeln)
    if verein_id:
        ui.profil_oeffnen("v", verein_id)
    st.caption("Bezirksgrenzen: Amt für Statistik Berlin-Brandenburg, aufbereitet von der Berliner Morgenpost, "
               "Lizenz CC BY. Adressen und Lage der Heimstadien sind ausgedacht.")
    ui.technik(
        "Bezirke, Spielstätten und Koordinaten",
        "`verein` und `sportanlage` verweisen beide auf `bezirk`. Die App zählt je Bezirk Vereine, Mannschaften, "
        "Anlagen und Plätze und gibt das Ergebnis an die Karte weiter. Die Grenzen der Bezirke stehen nicht in "
        "der Datenbank, sondern in `daten/berlin_bezirke.json`; verknüpft wird über den Bezirksnamen. Jede "
        "Sportanlage hat Adresse sowie `breitengrad` und `laengengrad`; die App rechnet sie mit derselben "
        "Projektion wie die Bezirksgrenzen in Punkte der Karte um. Welcher Verein auf einer Anlage spielt, "
        "ergibt sich aus dem Heimplatz seiner Mannschaften (`mannschaft.heimplatz_id`). Stecknadeln bekommen "
        "nur diese Heimstadien; die übrigen Anlagen stehen für Verlegungen bereit.",
        "SELECT sa.name, sa.\"straße\", sa.hausnummer, sa.plz, sa.breitengrad, sa.laengengrad,\n"
        "       (SELECT string_agg(DISTINCT v.name, ', ') FROM mannschaft m\n"
        "          JOIN platz hp ON hp.platz_id = m.heimplatz_id\n"
        "          JOIN verein v ON v.verein_id = m.verein_id\n"
        "         WHERE hp.sportanlage_id = sa.sportanlage_id) AS vereine\n"
        "FROM sportanlage sa;")
