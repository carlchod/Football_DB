"""Seite „Verein und Spieler“: eine Suche für beide, dazu Vereinsprofil und Spielerprofil.

Vereinsprofil: alle Mannschaften des Vereins; ein Klick auf eine Mannschaft zeigt ihre Spiele, ihre Wettbewerbe
mit Tabelle, Torjägern und Fairplay-Tabelle, die News des Vereins und den Kader.
Die Auswahl steht in st.session_state["profil"] als "v:<verein_id>" oder "s:<person_id>".
"""

from html import escape

import pandas as pd
import streamlit as st

import db
import ui
from seiten import oeffentlich

GELB_HELL = "#FBF3D5"


# ------------------------------------------------------------------ Auswahl

def _optionen() -> dict[str, str]:
    """Alle Vereine, dann alle Spieler, als Einträge für das Suchfeld."""
    df = db.abfrage("""
        SELECT 'v:' || v.verein_id AS id, v.name || ' (Verein, ' || b.name || ')' AS text, 0 AS art, v.name AS sort
        FROM verein v JOIN bezirk b ON b.bezirk_id = v.bezirk_id
        UNION ALL
        SELECT 's:' || p.person_id,
               p.nachname || ', ' || p.vorname || ' (Spieler, Jg. ' || extract(year FROM p.geburtsdatum)::int
               || coalesce(', ' || (SELECT v.name FROM spielerpass sp JOIN verein v ON v.verein_id = sp.verein_id
                                     WHERE sp.person_id = p.person_id
                                       AND %(heute)s BETWEEN sp.gueltig_ab AND sp.gueltig_bis LIMIT 1), '') || ')',
               1, p.nachname || ' ' || p.vorname
        FROM person p JOIN spieler s ON s.person_id = p.person_id
        ORDER BY art, sort""", {"heute": db.jetzt().date()})
    return dict(zip(df["id"], df["text"]))


def _waehlen(wert: str | None, mannschaft: int | None = None):
    """Auswahl für den nächsten Durchlauf setzen (das Suchfeld ist in diesem Durchlauf schon angelegt)."""
    st.session_state["_profil_neu"] = (wert, mannschaft)
    st.rerun()


def seite_profil():
    # Auswahl aus einem Klick (hier oder auf einer anderen Seite) vor dem Anlegen des Suchfelds übernehmen
    if "_profil_neu" in st.session_state:
        wert, mannschaft = st.session_state.pop("_profil_neu")
        st.session_state["profil"] = wert
        st.session_state["profil_mannschaft"] = mannschaft
    optionen = _optionen()
    if st.session_state.get("profil") not in optionen:
        st.session_state.pop("profil", None)
    vorbelegt = {} if "profil" in st.session_state else {"index": None}
    # Neue Auswahl im Suchfeld: Ein Vereinsprofil beginnt bei der Liste der Mannschaften
    wahl = st.selectbox("Verein oder Spieler suchen", list(optionen), format_func=optionen.get, key="profil",
                        placeholder="Namen eingeben, zum Beispiel einen Verein oder einen Nachnamen",
                        on_change=_zurueck_zum_verein, **vorbelegt)
    if wahl is None:
        _einstieg()
    elif wahl.startswith("v:"):
        _verein(int(wahl[2:]))
    else:
        _spieler(int(wahl[2:]))


# ------------------------------------------------------------------ Einstieg

def _einstieg():
    st.title("Verein und Spieler")
    st.caption("Suche oben einen Verein oder einen Spieler, oder wähle unten aus dem Vereinsverzeichnis oder den "
               "besten Torschützen. Auch aus der Torjägerliste, den Kadern und von der Berlin-Karte kommst du per "
               "Klick hierher.")
    vereine_reiter, torschuetzen_reiter = st.tabs(["Vereinsverzeichnis", "Beste Torschützen"])
    with vereine_reiter:
        vereine = db.abfrage("""
            SELECT v.verein_id, v.name, b.name AS bezirk, v.gruendungsjahr, count(t.teilnahme_id) AS mannschaften,
                   (array_agg(s.kurzname ORDER BY s.ebene, s.nummer, t.nummer))[1] AS hoechste
            FROM verein v JOIN bezirk b ON b.bezirk_id = v.bezirk_id
            LEFT JOIN v_teilnahme t ON t.verein_id = v.verein_id
            LEFT JOIN v_staffel s   ON s.staffel_id = t.staffel_id
            GROUP BY v.verein_id, v.name, b.name, v.gruendungsjahr ORDER BY v.name""")
        st.page_link(ui.SEITEN["karte"], label="Vereine und Plätze auf der Berlin-Karte", icon=":material/map:")
        bezirk = st.selectbox("Bezirk", ["Alle Bezirke"] + sorted(vereine["bezirk"].unique()), key="verein_bezirk")
        df = vereine if bezirk == "Alle Bezirke" else vereine[vereine["bezirk"] == bezirk]
        df = df.reset_index(drop=True)
        st.caption(f"{len(df)} Vereine. Klicke einen Verein an, um sein Profil zu öffnen.")
        auswahl = st.dataframe(
            df[["name", "bezirk", "hoechste", "mannschaften", "gruendungsjahr"]], hide_index=True,
            width="stretch", height=min(38 + 35 * len(df), 640), on_select="rerun",
            selection_mode="single-row", key=ui.schluessel("verzeichnis"),
            column_config={"name": st.column_config.TextColumn("Verein", width="large"), "bezirk": "Bezirk",
                           "hoechste": "Erste Mannschaft spielt in", "mannschaften": "Mannschaften",
                           "gruendungsjahr": st.column_config.NumberColumn("Gegründet", format="%d")})
        if auswahl.selection.rows:
            st.session_state["_version_verzeichnis"] = st.session_state.get("_version_verzeichnis", 0) + 1
            _waehlen(f"v:{int(df.iloc[auswahl.selection.rows[0]]['verein_id'])}")
    with torschuetzen_reiter:
        beste = db.abfrage("""SELECT person_id, spieler, mannschaft, s.kurzname AS staffel, tore
                              FROM v_torjaeger t JOIN v_staffel s ON s.staffel_id = t.staffel_id
                              ORDER BY tore DESC, spieler LIMIT 10""")
        st.caption("Die zehn besten Torschützen aller Staffeln. Klicke einen Spieler an, um sein Profil zu öffnen.")
        wahl = st.dataframe(
            beste, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
            key=ui.schluessel("beste_torschuetzen"), column_order=["spieler", "mannschaft", "staffel", "tore"],
            column_config={"spieler": "Spieler", "mannschaft": "Mannschaft", "staffel": "Staffel",
                           "tore": st.column_config.NumberColumn("Tore", width="small")})
        if wahl.selection.rows:
            st.session_state["_version_beste_torschuetzen"] = st.session_state.get("_version_beste_torschuetzen", 0) + 1
            _waehlen(f"s:{int(beste.iloc[wahl.selection.rows[0]]['person_id'])}")


# ------------------------------------------------------------------ Vereinsprofil

def _adresse(r) -> str:
    if pd.isna(r["strasse"]):
        return ""
    return f"{r['strasse']} {int(r['hausnummer'])}, {int(r['plz'])} Berlin"


def _verein(verein_id: int):
    v = db.abfrage("""SELECT v.name, v.gruendungsjahr, v.vereinsfarben, b.name AS bezirk
                      FROM verein v JOIN bezirk b ON b.bezirk_id = v.bezirk_id WHERE v.verein_id = %s""",
                   (verein_id,)).iloc[0]
    teams = db.abfrage("""
        SELECT t.teilnahme_id, t.mannschaft_id, t.mannschaft, s.name AS wettbewerb, s.saison,
               tb.platz, tb.punkte, tb.spiele
        FROM v_teilnahme t
        JOIN v_staffel s  ON s.staffel_id = t.staffel_id
        JOIN v_tabelle tb ON tb.teilnahme_id = t.teilnahme_id
        WHERE t.verein_id = %s ORDER BY t.nummer, s.ebene""", (verein_id,))
    gewaehlt = st.session_state.get("profil_mannschaft")
    if gewaehlt is not None and gewaehlt in set(teams["teilnahme_id"].astype(int)):
        _mannschaft(verein_id, v["name"], teams[teams["teilnahme_id"] == gewaehlt].iloc[0])
        return

    st.title(v["name"])
    gegruendet = f", gegründet {int(v['gruendungsjahr'])}" if pd.notna(v["gruendungsjahr"]) else ""
    farben = f" Vereinsfarben: {v['vereinsfarben']}." if pd.notna(v["vereinsfarben"]) else ""
    st.caption(f"Bezirk {v['bezirk']}{gegruendet}.{farben}")
    anlagen = db.abfrage("""
        SELECT DISTINCT sa.name, sa."straße" AS strasse, sa.hausnummer, sa.plz
        FROM mannschaft m JOIN platz p ON p.platz_id = m.heimplatz_id
        JOIN sportanlage sa ON sa.sportanlage_id = p.sportanlage_id
        WHERE m.verein_id = %s ORDER BY sa.name""", (verein_id,))
    if not anlagen.empty:
        st.markdown("**Heimspielstätte**" if len(anlagen) == 1 else "**Heimspielstätten**")
        st.markdown("\n".join(f"- {r['name']}" + (f", {_adresse(r)}" if _adresse(r) else "")
                              for _, r in anlagen.iterrows()))

    st.subheader("Mannschaften")
    if teams.empty:
        st.info("Der Verein hat in dieser Saison keine Mannschaft gemeldet.")
        return
    st.caption("Klicke eine Mannschaft an, um ihre Spiele, Wettbewerbe, News und den Kader zu sehen.")
    auswahl = st.dataframe(
        teams, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
        key=f"{ui.schluessel('mannschaften')}_{verein_id}",
        column_order=["mannschaft", "wettbewerb", "platz", "punkte", "spiele"],
        column_config={"mannschaft": st.column_config.TextColumn("Mannschaft", width="medium"),
                       "wettbewerb": "Wettbewerb", "platz": st.column_config.NumberColumn("Platz", format="%d."),
                       "punkte": "Punkte", "spiele": "Spiele"})
    if auswahl.selection.rows:
        st.session_state["_version_mannschaften"] = st.session_state.get("_version_mannschaften", 0) + 1
        st.session_state["profil_mannschaft"] = int(teams.iloc[auswahl.selection.rows[0]]["teilnahme_id"])
        st.rerun()

    ui.technik(
        "Verein, Mannschaft, Teilnahme",
        "Ein `verein` stellt mehrere Mannschaften (`mannschaft` mit Nummer: erste, zweite …). Jede Mannschaft "
        "nimmt über `staffel_teilnahme` an einer Staffel einer Saison teil; Platz und Punkte kommen aus "
        "`v_tabelle`. Die Heimspielstätte ergibt sich aus dem Heimplatz der Mannschaften "
        "(`mannschaft.heimplatz_id` → `platz` → `sportanlage`), Name und Adresse stehen in `sportanlage`.",
        "SELECT t.mannschaft, s.name AS wettbewerb, tb.platz, tb.punkte\n"
        "FROM v_teilnahme t\n"
        "JOIN v_staffel s  ON s.staffel_id = t.staffel_id\n"
        "JOIN v_tabelle tb ON tb.teilnahme_id = t.teilnahme_id\n"
        "WHERE t.verein_id = :verein ORDER BY t.nummer;")


def _zurueck_zum_verein():
    st.session_state["profil_mannschaft"] = None


def _mannschaft(verein_id: int, verein: str, team):
    teilnahme_id = int(team["teilnahme_id"])
    st.button(f"Alle Mannschaften von {verein}", icon=":material/arrow_back:", type="tertiary",
              on_click=_zurueck_zum_verein)
    st.title(team["mannschaft"])
    st.caption(f"{team['wettbewerb']}, Saison {team['saison']}.")
    stand = db.abfrage("SELECT * FROM v_tabelle WHERE teilnahme_id = %s", (teilnahme_id,)).iloc[0]
    with st.container(horizontal=True, gap="medium"):
        st.metric("Platz", f"{stand['platz']}.", width="content")
        st.metric("Punkte", int(stand["punkte"]), width="content")
        st.metric("Tore", f"{stand['tore']}:{stand['gegentore']}", width="content")
        st.metric("Bilanz", f"{stand['siege']}-{stand['unentschieden']}-{stand['niederlagen']}",
                  help="Siege, Unentschieden, Niederlagen", width="content")

    spiele_reiter, wettbewerbe_reiter, news_reiter, kader_reiter = st.tabs(
        ["Spiele", "Wettbewerbe", "News", "Kader"])
    with spiele_reiter:
        _spiele(teilnahme_id)
    with wettbewerbe_reiter:
        _wettbewerbe(int(team["mannschaft_id"]), teilnahme_id)
    with news_reiter:
        _news(verein_id, verein)
    with kader_reiter:
        _kader(teilnahme_id)


def _spielliste(spiele: pd.DataFrame, leer: str):
    if spiele.empty:
        st.caption(leer)
    for _, s in spiele.iterrows():
        with st.container(border=True):
            st.markdown(ui.spielzeile(s), unsafe_allow_html=True)
            if s["status"] == "gespielt":
                st.button("Spielbericht", key=f"pb_{s['spiel_id']}", icon=":material/article:",
                          on_click=oeffentlich._bericht_oeffnen, args=(s["spiel_id"],), width="stretch")


def _spiele(teilnahme_id: int):
    naechste = db.abfrage("""SELECT * FROM v_spiel WHERE %(t)s IN (heim_teilnahme_id, gast_teilnahme_id)
                             AND anstoss_zeit > %(jetzt)s ORDER BY anstoss_zeit LIMIT 5""",
                          {"t": teilnahme_id, "jetzt": db.jetzt()})
    letzte = db.abfrage("""SELECT * FROM v_spiel WHERE %(t)s IN (heim_teilnahme_id, gast_teilnahme_id)
                           AND anstoss_zeit <= %(jetzt)s ORDER BY anstoss_zeit DESC LIMIT 5""",
                        {"t": teilnahme_id, "jetzt": db.jetzt()})
    links, rechts = st.columns(2, gap="large")
    with links:
        st.subheader("Nächste Spiele")
        _spielliste(naechste, "Kein Spiel angesetzt.")
    with rechts:
        st.subheader("Letzte Spiele")
        _spielliste(letzte, "Noch kein Spiel.")


def _wettbewerbe(mannschaft_id: int, teilnahme_id: int):
    teilnahmen = db.abfrage("""
        SELECT t.teilnahme_id, t.staffel_id, s.name AS wettbewerb, s.saison, tb.platz, tb.punkte
        FROM v_teilnahme t
        JOIN v_staffel s  ON s.staffel_id = t.staffel_id
        JOIN v_tabelle tb ON tb.teilnahme_id = t.teilnahme_id
        WHERE t.mannschaft_id = %s ORDER BY s.saison DESC, s.ebene""", (mannschaft_id,))
    texte = {int(r["teilnahme_id"]): f"{r['wettbewerb']}, {r['saison']} ({r['platz']}. Platz)"
             for _, r in teilnahmen.iterrows()}
    st.caption("Die Wettbewerbe, an denen die Mannschaft teilnimmt. Klicke einen an, um Tabelle, Torjäger und "
               "Fairplay-Tabelle zu sehen.")
    merk = f"wettbewerb_{mannschaft_id}"
    if st.session_state.get(merk) not in texte:
        st.session_state[merk] = teilnahme_id if teilnahme_id in texte else next(iter(texte))
    gewaehlt = st.pills("Wettbewerb", list(texte), format_func=texte.get, key=merk, label_visibility="collapsed")
    gewaehlt = gewaehlt or teilnahme_id
    staffel_id = int(teilnahmen.loc[teilnahmen["teilnahme_id"] == gewaehlt, "staffel_id"].iat[0])
    tabelle, torjaeger, fairplay = st.tabs(["Tabelle", "Torjäger", "Fairplay-Tabelle"])
    with tabelle:
        oeffentlich.liga_tabelle(staffel_id, markiert=int(gewaehlt))
    with torjaeger:
        oeffentlich.liga_torjaeger(staffel_id, "profil")
    with fairplay:
        oeffentlich.liga_fairplay(staffel_id, markiert=int(gewaehlt))


def _news(verein_id: int, verein: str):
    news = db.abfrage("""SELECT n.titel, n.inhalt, n.veroeffentlicht_am,
                                (SELECT string_agg(v.name, ', ' ORDER BY v.name) FROM news_verein x
                                  JOIN verein v ON v.verein_id = x.verein_id
                                  WHERE x.news_id = n.news_id AND x.verein_id <> %(v)s) AS auch
                         FROM news n JOIN news_verein nv ON nv.news_id = n.news_id
                         WHERE nv.verein_id = %(v)s ORDER BY n.veroeffentlicht_am DESC""", {"v": verein_id})
    if news.empty:
        st.info(f"Von {verein} gibt es noch keine News.", icon=":material/newspaper:")
        return
    for _, n in news.iterrows():
        with st.container(border=True):
            st.markdown(f"**{escape(n['titel'])}**")
            st.markdown(escape(n["inhalt"]))
            auch = f" Auch bei {n['auch']}." if pd.notna(n["auch"]) else ""
            st.caption(f"{ui.datum_lang(n['veroeffentlicht_am'])}, {ui.uhrzeit(n['veroeffentlicht_am'])} Uhr.{auch}")
    ui.technik(
        "News über eine m:n-Beziehung",
        "Eine Meldung steht einmal in `news` und kann über `news_verein` mehrere Vereine betreffen, etwa ein "
        "Derby. Das Vereinsprofil zeigt alle Meldungen, die mit diesem Verein verknüpft sind.",
        "SELECT n.titel, n.inhalt, n.veroeffentlicht_am\n"
        "FROM news n JOIN news_verein nv ON nv.news_id = n.news_id\n"
        "WHERE nv.verein_id = :verein ORDER BY n.veroeffentlicht_am DESC;")


def _kader(teilnahme_id: int):
    df = db.abfrage("""
        SELECT s.person_id, s.rueckennummer AS nr, s.spieler, s.position, extract(year FROM s.geburtsdatum)::int AS jahrgang,
               s.einsaetze, s.tore, s.gelb, s.gelb_rot + s.rot AS platzverweise,
               (SELECT string_agg(a.art || ', noch ' || a.offen
                                  || CASE WHEN a.offen = 1 THEN ' Spiel' ELSE ' Spiele' END, '; ')
                  FROM v_sperren_aktuell a WHERE a.kader_id = s.kader_id) AS gesperrt
        FROM v_spielerstatistik s WHERE s.teilnahme_id = %s
        ORDER BY CASE s.position WHEN 'Tor' THEN 1 WHEN 'Abwehr' THEN 2 WHEN 'Mittelfeld' THEN 3 ELSE 4 END,
                 s.rueckennummer""", (teilnahme_id,))
    st.caption("Klicke einen Spieler an, um sein Profil zu öffnen.")
    auswahl = st.dataframe(
        df, hide_index=True, width="stretch", height=min(38 + 35 * len(df), 820),
        on_select="rerun", selection_mode="single-row", key=f"{ui.schluessel('kader')}_{teilnahme_id}",
        column_order=["nr", "spieler", "position", "jahrgang", "einsaetze", "tore", "gelb", "platzverweise",
                      "gesperrt"],
        column_config={
            "nr": st.column_config.NumberColumn("Nr.", width="small"), "spieler": "Spieler",
            "position": "Position", "jahrgang": st.column_config.NumberColumn("Jg.", format="%d"),
            "einsaetze": "Einsätze", "tore": "Tore", "gelb": "Gelb",
            "platzverweise": "Platzverw.", "gesperrt": "Gesperrt"})
    if auswahl.selection.rows:
        st.session_state["_version_kader"] = st.session_state.get("_version_kader", 0) + 1
        _waehlen(f"s:{int(df.iloc[auswahl.selection.rows[0]]['person_id'])}")


# ------------------------------------------------------------------ Spielerprofil

def _einsatz(r) -> str:
    if r["startelf"]:
        return "Startelf" + (f", ausgewechselt {int(r['raus'])}." if pd.notna(r["raus"]) else "")
    if pd.notna(r["rein"]):
        return f"eingewechselt {int(r['rein'])}."
    return "Bank, ohne Einsatz"


def _spieler(person_id: int):
    heute = db.jetzt().date()
    kopf = db.abfrage("""SELECT p.vorname || ' ' || p.nachname AS name, p.geburtsdatum, s.position
                         FROM person p JOIN spieler s ON s.person_id = p.person_id
                         WHERE p.person_id = %s""", (person_id,)).iloc[0]
    paesse = db.abfrage("""SELECT v.verein_id, v.name AS verein, sp.gueltig_ab, sp.gueltig_bis
                           FROM spielerpass sp JOIN verein v ON v.verein_id = sp.verein_id
                           WHERE sp.person_id = %s ORDER BY sp.gueltig_ab DESC""", (person_id,))
    geb = kopf["geburtsdatum"]
    alter = heute.year - geb.year - ((heute.month, heute.day) < (geb.month, geb.day))
    gueltig = paesse[(paesse["gueltig_ab"] <= heute) & (paesse["gueltig_bis"] >= heute)]
    pass_text = (f"Spielberechtigt für {gueltig.iloc[0]['verein']} seit {gueltig.iloc[0]['gueltig_ab']:%d.%m.%Y}."
                 if not gueltig.empty else "Zurzeit ohne gültigen Spielerpass.")
    st.title(kopf["name"])
    st.caption(f"{kopf['position']}, geboren am {geb:%d.%m.%Y} ({alter} Jahre). {pass_text}")
    if not gueltig.empty:
        st.button(f"Vereinsprofil {gueltig.iloc[0]['verein']}", icon=":material/shield:", type="tertiary",
                  on_click=_waehlen_klick, args=(f"v:{int(gueltig.iloc[0]['verein_id'])}",))

    sperren = db.abfrage("""SELECT art, offen, wieder_spielberechtigt_ab FROM v_sperren_aktuell
                            WHERE person_id = %s ORDER BY karten_zeit""", (person_id,))
    for _, sp in sperren.iterrows():
        ab = (f", wieder spielberechtigt ab {sp['wieder_spielberechtigt_ab']:%d.%m.%Y}"
              if pd.notna(sp["wieder_spielberechtigt_ab"]) else "")
        st.warning(f"Gesperrt: {sp['art']}, noch {ui.spiele_wort(int(sp['offen']))}{ab}.", icon=":material/block:")

    bilanz = db.abfrage("""SELECT coalesce(sum(einsaetze), 0)::int AS einsaetze, coalesce(sum(startelf), 0)::int AS startelf,
                                  coalesce(sum(tore), 0)::int AS tore, coalesce(sum(gelb), 0)::int AS gelb,
                                  coalesce(sum(gelb_rot + rot), 0)::int AS platzverweise
                           FROM v_spielerstatistik WHERE person_id = %s""", (person_id,)).iloc[0]
    # Waagerechter Container: auf dem Handy brechen die Kennzahlen um, statt einzeln untereinander zu stehen
    with st.container(horizontal=True, gap="medium"):
        st.metric("Einsätze", int(bilanz["einsaetze"]), width="content")
        st.metric("Startelf", int(bilanz["startelf"]), width="content")
        st.metric("Tore", int(bilanz["tore"]), width="content")
        st.metric("Gelbe Karten", int(bilanz["gelb"]), width="content")
        st.metric("Platzverweise", int(bilanz["platzverweise"]), help="Gelb-Rote und Rote Karten", width="content")

    stationen, kaderbereich = st.columns(2, gap="large")
    with stationen:
        st.subheader("Stationen")
        zeilen = []
        for _, r in paesse.iterrows():
            status = ("gültig" if r["gueltig_ab"] <= heute <= r["gueltig_bis"]
                      else "gilt erst später" if r["gueltig_ab"] > heute else "abgelaufen")
            zeilen.append(f'<li><strong>{escape(r["verein"])}</strong><span>{r["gueltig_ab"]:%d.%m.%Y} bis '
                          f'{r["gueltig_bis"]:%d.%m.%Y}, {status}</span></li>')
        st.markdown(f'<ul class="zl-paesse">{"".join(zeilen)}</ul>' if zeilen else "Keine Spielerpässe.",
                    unsafe_allow_html=True)
    with kaderbereich:
        kader = db.abfrage("""SELECT t.mannschaft, k.rueckennummer, vs.name AS staffel
                              FROM kader k JOIN v_teilnahme t ON t.teilnahme_id = k.teilnahme_id
                              JOIN v_staffel vs ON vs.staffel_id = t.staffel_id
                              WHERE k.person_id = %s ORDER BY vs.ebene""", (person_id,))
        st.subheader("Kader")
        zeilen = [f'<li><strong>{escape(r["mannschaft"])}</strong><span>Nr. {r["rueckennummer"]}, '
                  f'{escape(r["staffel"])}</span></li>' for _, r in kader.iterrows()]
        st.markdown(f'<ul class="zl-paesse">{"".join(zeilen)}</ul>' if zeilen else "In keinem Kader gemeldet.",
                    unsafe_allow_html=True)

    st.subheader("Spiele in dieser Saison")
    spiele = db.abfrage("""
        SELECT s.spiel_id, s.anstoss_zeit, s.heim || ' – ' || s.gast AS begegnung,
               s.tore_heim || ':' || s.tore_gast AS ergebnis, sk.startelf,
               (SELECT min(e.minute) FROM wechsel w JOIN spielereignis e ON e.spielereignis_id = w.spielereignis_id
                 WHERE w.spieltag_kader_id_rein = sk.spieltag_kader_id) AS rein,
               (SELECT min(e.minute) FROM wechsel w JOIN spielereignis e ON e.spielereignis_id = w.spielereignis_id
                 WHERE w.spieltag_kader_id_raus = sk.spieltag_kader_id) AS raus,
               (SELECT count(*) FROM tor t WHERE t.spieltag_kader_id = sk.spieltag_kader_id
                                            AND t.art <> 'Eigentor')::int AS tore,
               (SELECT string_agg(ka.art, ', ') FROM karte ka
                 WHERE ka.spieltag_kader_id = sk.spieltag_kader_id) AS karten
        FROM spieltag_kader sk
        JOIN kader k   ON k.kader_id = sk.kader_id
        JOIN v_spiel s ON s.spiel_id = sk.spiel_id AND s.status = 'gespielt'
        WHERE k.person_id = %s
        ORDER BY s.anstoss_zeit DESC""", (person_id,))
    if spiele.empty:
        st.info("In dieser Saison stand der Spieler noch auf keinem Spielberichtsbogen.")
    else:
        spiele["einsatz"] = spiele.apply(_einsatz, axis=1)
        st.caption("Klicke ein Spiel an, um den Spielbericht zu öffnen.")
        wahl = st.dataframe(
            spiele, hide_index=True, width="stretch", height=min(38 + 35 * len(spiele), 560),
            on_select="rerun", selection_mode="single-row", key=f"{ui.schluessel('profil_spiele')}_{person_id}",
            column_order=["anstoss_zeit", "begegnung", "ergebnis", "einsatz", "tore", "karten"],
            column_config={
                "anstoss_zeit": st.column_config.DatetimeColumn("Datum", format="DD.MM.YYYY", width=100),
                "begegnung": st.column_config.TextColumn("Spiel", width=380),
                "ergebnis": st.column_config.TextColumn("Erg.", width=60),
                "einsatz": st.column_config.TextColumn("Einsatz", width=200),
                "tore": st.column_config.NumberColumn("Tore", width=60),
                "karten": st.column_config.TextColumn("Karten", width=110)}, placeholder="–")
        if wahl.selection.rows:
            st.session_state["_version_profil_spiele"] = st.session_state.get("_version_profil_spiele", 0) + 1
            oeffentlich._bericht_oeffnen(spiele.iloc[wahl.selection.rows[0]]["spiel_id"])

    ui.technik(
        "Ein Spieler über alle Tabellen",
        "Das Profil verbindet die Spezialisierung `person` → `spieler` mit den Pässen (`spielerpass`), den "
        "Kadereinträgen (`kader`) und den Spielberichtsbögen (`spieltag_kader`). Die Bilanz summiert "
        "`v_spielerstatistik` über alle Kadereinträge der Person. Ob ein Spieler eingewechselt oder ausgewechselt "
        "wurde, steht nicht in `spieltag_kader`, sondern ergibt sich aus der Spezialisierung `wechsel` des "
        "Spielereignisses. Laufende Sperren kommen aus `v_sperren_aktuell`.",
        "SELECT sum(einsaetze), sum(startelf), sum(tore), sum(gelb), sum(gelb_rot + rot)\n"
        "FROM v_spielerstatistik WHERE person_id = :spieler;\n\n"
        "SELECT s.anstoss_zeit, s.heim, s.gast, sk.startelf,\n"
        "       (SELECT min(e.minute) FROM wechsel w JOIN spielereignis e USING (spielereignis_id)\n"
        "         WHERE w.spieltag_kader_id_rein = sk.spieltag_kader_id) AS eingewechselt\n"
        "FROM spieltag_kader sk JOIN kader k USING (kader_id)\n"
        "JOIN v_spiel s ON s.spiel_id = sk.spiel_id AND s.status = 'gespielt'\n"
        "WHERE k.person_id = :spieler ORDER BY s.anstoss_zeit DESC;")


def _waehlen_klick(wert: str):
    """Für on_click: Auswahl ohne st.rerun setzen (Streamlit lädt nach dem Callback ohnehin neu)."""
    st.session_state["_profil_neu"] = (wert, None)
