"""ZLMV – Berliner Amateurfußball. Einstieg und Navigation.

Start:  streamlit run app.py
Voraussetzung: sql/views.sql ist einmal in der Datenbank ausgeführt, DB_URI steht in .streamlit/secrets.toml.
Wer welche Seiten sieht, entscheidet die Rolle des angemeldeten Kontos (benutzer.toml, siehe auth.py).
"""

import importlib
from html import escape

import streamlit as st

import auth
import db
import ui

# Über importlib statt "from seiten import ...", damit Streamlit geänderte Seiten beim Speichern neu lädt
oeffentlich, profil, verein, staffelleitung, sportgericht, verband, konto = (
    importlib.import_module(f"seiten.{name}")
    for name in ("oeffentlich", "profil", "verein", "staffelleitung", "sportgericht", "verband", "konto"))

st.set_page_config(page_title="ZLMV Berlin", page_icon=":material/sports_soccer:", layout="wide")
ui.stil()

# Seitenübergreifende Auswahl behalten (Streamlit verwirft sonst Widget-Werte beim Seitenwechsel)
for schluessel in ("staffel", "profil"):
    if schluessel in st.session_state:
        st.session_state[schluessel] = st.session_state[schluessel]

# ------------------------------------------------------------------ Seiten

spieltag = st.Page(oeffentlich.seite_spieltag, title="Spieltag", icon=":material/sports_soccer:",
                   url_path="spieltag", default=True)
tabelle = st.Page(oeffentlich.seite_tabelle, title="Tabelle und Torjäger", icon=":material/table:", url_path="tabelle")
spielbericht = st.Page(oeffentlich.seite_spielbericht, title="Spielbericht", icon=":material/article:",
                       url_path="spielbericht")
verein_spieler = st.Page(profil.seite_profil, title="Verein und Spieler", icon=":material/person_search:",
                         url_path="profil")
karte = st.Page(oeffentlich.seite_karte, title="Berlin-Karte", icon=":material/map:", url_path="karte")
anmelden = st.Page(konto.seite_anmelden, title="Anmelden", icon=":material/login:", url_path="anmelden")

aufstellung = st.Page(verein.seite_aufstellung, title="Aufstellung melden", icon=":material/groups:",
                      url_path="aufstellung")
paesse = st.Page(verein.seite_paesse, title="Spielerpässe", icon=":material/badge:", url_path="spielerpass")
erfassen = st.Page(staffelleitung.seite_bericht_erfassen, title="Spielbericht erfassen", icon=":material/edit_note:",
                   url_path="erfassen")
nachtragen = st.Page(staffelleitung.seite_nachtragen, title="Aufstellung nachtragen", icon=":material/playlist_add:",
                     url_path="nachtragen")
verlegen = st.Page(staffelleitung.seite_verlegen, title="Spiel verlegen", icon=":material/event:", url_path="verlegen")
schiri = st.Page(staffelleitung.seite_schiedsrichter, title="Schiedsrichter einteilen", icon=":material/sports:",
                 url_path="schiedsrichter")
gericht = st.Page(sportgericht.seite_sportgericht, title="Verfahren und Sperren", icon=":material/gavel:",
                  url_path="sportgericht")
ueberblick = st.Page(verband.seite_verband, title="Saison im Überblick", icon=":material/monitoring:",
                     url_path="verband")

# Nur Seiten, die die Rolle sehen darf, kommen in die Navigation. Andere Adressen gibt es dann nicht.
seiten = {"Spielbetrieb": [spieltag, tabelle, spielbericht, verein_spieler, karte]}
if auth.rolle() is None:
    seiten["Zugang"] = [anmelden]
if auth.darf("Verein"):
    eigener = auth.verein()
    seiten[eigener[1] if eigener else "Vereine verwalten"] = [aufstellung, paesse]
if auth.darf("Staffelleitung"):
    seiten["Staffelleitung"] = [erfassen, nachtragen, verlegen, schiri]
if auth.darf("Sportgericht"):
    seiten["Sportgericht"] = [gericht]
if auth.rolle() == "Verband":
    seiten["Verband"] = [ueberblick]

ui.SEITEN.update({"spieltag": spieltag, "tabelle": tabelle, "spielbericht": spielbericht,
                  "profil": verein_spieler, "karte": karte, "nachtragen": nachtragen,
                  "erfassen": erfassen})
# expanded=True: sonst klappt Streamlit ab elf Seiten den Rest hinter „Mehr anzeigen“ weg
navigation = st.navigation(seiten, position="sidebar", expanded=True)

if "DB_URI" not in st.secrets:
    st.error("Es fehlt die Datenbankverbindung. Trage `DB_URI` in `.streamlit/secrets.toml` ein (siehe README).")
    st.stop()
try:
    fehlend = db.fehlende_views()
except Exception as fehler:                       # Verbindung oder Zugangsdaten
    st.error("Die Datenbank ist nicht erreichbar. Prüfe `DB_URI` in den Secrets.")
    st.exception(fehler)
    st.stop()
if fehlend:
    st.error("In der Datenbank fehlen Views, die die App braucht: " + ", ".join(fehlend)
             + ". Führe einmal `sql/views.sql` aus (SQL-Editor in Supabase oder psql).")
    st.stop()
if not db.wert("SELECT to_regclass('public.aufstellung_freigabe') IS NOT NULL"):
    st.error("In der Datenbank fehlt die Tabelle `aufstellung_freigabe`. Führe einmal "
             "`sql/aufstellung_freigabe.sql` aus und danach noch einmal `sql/views.sql`.")
    st.stop()

# Nach dem Anmelden auf die erste Seite der Rolle, nach dem Abmelden zurück zum Spieltag
START = {"Verein": aufstellung, "Staffelleitung": erfassen, "Sportgericht": gericht, "Verband": ueberblick}
if st.session_state.pop("_angemeldet", False):
    st.switch_page(START[auth.rolle()])
if st.session_state.pop("_abgemeldet", False):
    st.switch_page(spieltag)

saison = db.wert("SELECT bezeichnung FROM saison ORDER BY beginn DESC LIMIT 1")
with st.sidebar:
    st.markdown(
        '<div style="font-family:\'Barlow Condensed\',sans-serif;font-weight:700;font-size:1.6rem;line-height:1">ZLMV</div>'
        f'<div style="font-size:.875rem;opacity:.8">Berliner Amateurfußball<br>Saison {saison}</div>',
        unsafe_allow_html=True)
    if (b := auth.benutzer()) is not None:
        st.markdown(f'<div class="zl-konto"><span>Angemeldet als</span><strong>{escape(b["anzeige"])}</strong>'
                    f'<span>Rolle {escape(b["rolle"])}</span></div>', unsafe_allow_html=True)
        st.button("Abmelden", icon=":material/logout:", on_click=auth.abmelden, key="abmelden")

navigation.run()
