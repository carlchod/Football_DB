"""Anmeldung und Rollen.

Die Konten stehen in benutzer.toml, die Passwörter im Klartext. Das reicht für die Vorführung im Projekt.
Im Betrieb gehörten sie gehasht in eine Tabelle der Datenbank (Vorschlag `benutzer` in DB_ERWEITERUNG.md).
Die Anmeldung gilt für die laufende Sitzung; nach einem Neuladen der Seite meldet man sich neu an.
"""

import hmac
import tomllib
from pathlib import Path

import streamlit as st

import db

DATEI = Path(__file__).with_name("benutzer.toml")
ROLLEN = ("Verein", "Staffelleitung", "Sportgericht", "Verband")


@st.cache_data(show_spinner=False)
def _konten(stand: float) -> dict:
    """Konten nach kleingeschriebenem Namen. `stand` ist die Änderungszeit der Datei (leert den Cache)."""
    with DATEI.open("rb") as f:
        daten = tomllib.load(f)
    return {str(k["name"]).strip().lower(): k for k in daten.get("benutzer", [])}


def _alle_konten() -> dict:
    return _konten(DATEI.stat().st_mtime) if DATEI.exists() else {}


def anmelden(name: str, passwort: str) -> str | None:
    """Prüft Name und Passwort und legt das Konto in der Sitzung ab. Rückgabe: Fehlertext oder None."""
    konto = _alle_konten().get(name.strip().lower())
    # Gleiche Meldung für unbekannten Namen und falsches Passwort: verrät nicht, welche Konten es gibt
    if konto is None or not hmac.compare_digest(str(konto.get("passwort", "")).encode(), passwort.encode()):
        return "Benutzername oder Passwort stimmt nicht."
    rolle = konto.get("rolle")
    if rolle not in ROLLEN:
        return f"Für dieses Konto ist keine gültige Rolle eingetragen. Erlaubt sind: {', '.join(ROLLEN)}."

    benutzer = {"name": konto["name"], "rolle": rolle, "anzeige": konto.get("anzeigename") or konto["name"]}
    if rolle == "Verein":
        verein = konto.get("verein", "")
        verein_id = db.wert("SELECT verein_id FROM verein WHERE name = %s", (verein,))
        if verein_id is None:
            return f"Den Verein „{verein}“ aus benutzer.toml gibt es in der Datenbank nicht."
        benutzer.update(verein_id=int(verein_id), verein=verein, anzeige=konto.get("anzeigename") or verein)
    if rolle == "Staffelleitung" and konto.get("staffeln"):
        df = db.abfrage("SELECT staffel_id FROM v_staffel WHERE kurzname = ANY(%s) ORDER BY ebene, nummer",
                        (list(konto["staffeln"]),))
        if df.empty:
            return "Keine der Staffeln aus benutzer.toml gibt es in der Datenbank."
        benutzer["staffeln"] = [int(i) for i in df["staffel_id"]]

    st.session_state["benutzer"] = benutzer
    st.session_state["_angemeldet"] = True
    return None


def abmelden():
    """Callback für den Abmelde-Knopf: vergisst alles aus der Sitzung, auch Auswahlen der Rollenseiten."""
    st.session_state.clear()
    st.session_state["_abgemeldet"] = True


def benutzer() -> dict | None:
    return st.session_state.get("benutzer")


def rolle() -> str | None:
    b = benutzer()
    return b["rolle"] if b else None


def darf(bereich: str) -> bool:
    """Darf das angemeldete Konto die Seiten dieses Bereichs sehen? Der Verband darf alles."""
    return rolle() in (bereich, "Verband")


def verein() -> tuple[int, str] | None:
    """Verein eines Vereinskontos; None für alle anderen Rollen."""
    b = benutzer()
    return (b["verein_id"], b["verein"]) if b and b["rolle"] == "Verein" else None


def staffeln() -> list[int] | None:
    """Staffeln, für die das Konto zuständig ist; None heißt alle."""
    b = benutzer()
    return b.get("staffeln") if b else None
