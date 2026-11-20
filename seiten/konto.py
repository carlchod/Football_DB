"""Anmeldung."""

import streamlit as st

import auth

ROLLEN_TEXT = [
    ("Verein", "Aufstellungen melden und Spielerpässe verwalten, nur für den eigenen Verein."),
    ("Staffelleitung", "Spielberichte erfassen, Spiele verlegen und Schiedsrichter einteilen, "
                       "in den Staffeln, für die das Konto zuständig ist."),
    ("Sportgericht", "Verfahren nach Roten Karten entscheiden und laufende Sperren einsehen."),
    ("Verband", "Alles oben, für jeden Verein und jede Staffel, dazu die Saison im Überblick."),
]


def seite_anmelden():
    st.title("Anmelden")
    st.caption("Spieltage, Tabellen, Spielberichte und Vereine sind ohne Anmeldung sichtbar. "
               "Vereine, Staffelleitung, Sportgericht und Verband melden sich hier an.")

    links, rechts = st.columns([2, 3], gap="large")
    with links:
        with st.form("anmelden"):
            name = st.text_input("Benutzername", autocomplete="username")
            passwort = st.text_input("Passwort", type="password", autocomplete="current-password")
            absenden = st.form_submit_button("Anmelden", type="primary", width="stretch")
        if absenden:
            fehler = auth.anmelden(name, passwort)
            if fehler:
                st.error(fehler, icon=":material/lock:")
            else:
                st.rerun()
    with rechts:
        st.subheader("Was die Rollen dürfen")
        for rolle, text in ROLLEN_TEXT:
            st.markdown(f"**{rolle}.** {text}")
