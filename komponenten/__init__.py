"""Eigene Bedienelemente mit HTML, CSS und JavaScript (st.components.v2).

aufstellung_brett: Teambuilder wie in FIFA – Formation wählen, Spieler auf Positionen und die Bank setzen.
berlin_karte:      Bezirke von Berlin; beim Überfahren zeigt ein Bereich daneben Vereine und Sportanlagen.

Die Dateien liegen neben diesem Modul und werden einmal beim Import eingelesen.
"""

import json
import math
from html import escape
from pathlib import Path

import streamlit as st

ORDNER = Path(__file__).parent


def _lesen(name: str) -> str:
    return (ORDNER / name).read_text(encoding="utf-8")


def _json_sicher(wert):
    """NaN aus pandas wird zu None; der Browser liest die Daten als JSON, und NaN ist dort ungültig."""
    if isinstance(wert, float) and math.isnan(wert):
        return None
    if isinstance(wert, dict):
        return {k: _json_sicher(v) for k, v in wert.items()}
    if isinstance(wert, (list, tuple)):
        return [_json_sicher(v) for v in wert]
    return wert


# ------------------------------------------------------------------ Teambuilder

# Positionen je Formation: Kürzel, x und y in Prozent der Spielfeldbreite und -höhe (eigenes Tor unten)
FORMATIONEN = {
    "4-4-2": [("TW", 50, 89), ("LV", 14, 69), ("IV", 37, 73), ("IV", 63, 73), ("RV", 86, 69),
              ("LM", 14, 43), ("ZM", 37, 47), ("ZM", 63, 47), ("RM", 86, 43), ("ST", 37, 17), ("ST", 63, 17)],
    "4-3-3": [("TW", 50, 89), ("LV", 14, 69), ("IV", 37, 73), ("IV", 63, 73), ("RV", 86, 69),
              ("ZM", 28, 47), ("DM", 50, 54), ("ZM", 72, 47), ("LA", 16, 21), ("ST", 50, 15), ("RA", 84, 21)],
    "4-2-3-1": [("TW", 50, 89), ("LV", 14, 70), ("IV", 37, 74), ("IV", 63, 74), ("RV", 86, 70),
                ("DM", 36, 56), ("DM", 64, 56), ("LM", 15, 34), ("OM", 50, 36), ("RM", 85, 34), ("ST", 50, 14)],
    "4-1-4-1": [("TW", 50, 89), ("LV", 14, 71), ("IV", 37, 75), ("IV", 63, 75), ("RV", 86, 71),
                ("DM", 50, 58), ("LM", 14, 38), ("ZM", 37, 41), ("ZM", 63, 41), ("RM", 86, 38), ("ST", 50, 14)],
    "3-5-2": [("TW", 50, 89), ("IV", 26, 73), ("IV", 50, 76), ("IV", 74, 73), ("LM", 10, 44),
              ("ZM", 31, 49), ("DM", 50, 57), ("ZM", 69, 49), ("RM", 90, 44), ("ST", 37, 17), ("ST", 63, 17)],
    "5-3-2": [("TW", 50, 89), ("LV", 9, 62), ("IV", 29, 73), ("IV", 50, 76), ("IV", 71, 73), ("RV", 91, 62),
              ("ZM", 27, 45), ("ZM", 50, 49), ("ZM", 73, 45), ("ST", 37, 17), ("ST", 63, 17)],
}
GRUPPE = {"TW": "Tor", "LV": "Abwehr", "IV": "Abwehr", "RV": "Abwehr", "DM": "Mittelfeld", "ZM": "Mittelfeld",
          "LM": "Mittelfeld", "RM": "Mittelfeld", "OM": "Mittelfeld", "LA": "Sturm", "RA": "Sturm", "ST": "Sturm"}
POSITION_TEXT = {"TW": "Torwart", "LV": "Linker Verteidiger", "IV": "Innenverteidiger", "RV": "Rechter Verteidiger",
                 "DM": "Defensives Mittelfeld", "ZM": "Zentrales Mittelfeld", "LM": "Linkes Mittelfeld",
                 "RM": "Rechtes Mittelfeld", "OM": "Offensives Mittelfeld", "LA": "Linksaußen",
                 "RA": "Rechtsaußen", "ST": "Sturm"}
STANDARD_FORMATION = "4-4-2"
BANK_PLAETZE = 7


def verteilen(formation: str, ids: list[int], gruppe_von: dict[int, str]) -> list:
    """Spieler auf die elf Positionen einer Formation legen: zuerst passende Positionen, dann der Rest."""
    plaetze = FORMATIONEN[formation]
    start = [None] * len(plaetze)
    rest = list(ids)
    for i, (kuerzel, _, _) in enumerate(plaetze):
        treffer = next((k for k in rest if gruppe_von.get(k) == GRUPPE[kuerzel]), None)
        if treffer is not None:
            start[i] = treffer
            rest.remove(treffer)
    for i in range(len(start)):
        if start[i] is None and rest:
            start[i] = rest.pop(0)
    return start


_brett = st.components.v2.component(
    "zlmv_aufstellung", html='<div class="zb"></div>', css=_lesen("aufstellung.css"), js=_lesen("aufstellung.js"))


def aufstellung_brett(spieler: list[dict], stand: dict, gesperrte_erlaubt: bool, key: str):
    """Teambuilder anzeigen. Rückgabe: der aktuelle Stand {formation, start (11 IDs oder None), bank}.

    spieler: [{id, nr, name, nachname, pos, sperre}], stand: Ausgangsstand (aus der DB oder gemerkt).
    Der Stand lebt im Browser; jede Änderung kommt sofort in Python an. Ein neuer key setzt ihn zurück.
    """
    zustand = st.session_state.get(key)
    gemerkt = zustand.get("aufstellung") if hasattr(zustand, "get") else None
    daten = {
        "spieler": spieler, "stand": gemerkt or stand, "gesperrteErlaubt": gesperrte_erlaubt, "token": key,
        "formationen": {f: [{"k": k, "x": x, "y": y, "g": GRUPPE[k], "t": POSITION_TEXT[k]} for k, x, y in plaetze]
                        for f, plaetze in FORMATIONEN.items()},
        "bankPlaetze": BANK_PLAETZE,
    }
    ergebnis = _brett(data=_json_sicher(daten), default={"aufstellung": _json_sicher(stand)}, key=key,
                      on_aufstellung_change=lambda: None)
    return ergebnis.aufstellung or stand


# ------------------------------------------------------------------ Berlin-Karte

_GEO = json.loads(_lesen("../daten/berlin_bezirke.json"))


def _karte_html() -> str:
    flaechen, namen = [], []
    for b in _GEO["bezirke"]:
        name = escape(b["name"])
        flaechen.append(f'<path d="{b["pfad"]}" data-bezirk="{name}" tabindex="0" role="button" '
                        f'aria-label="{name}"><title>{name}</title></path>')
        teile = b["name"].split("-")
        zeilen = "".join(f'<tspan x="{b["x"]}" dy="{0 if i == 0 else 1.15}em">{escape(t)}{"-" if i < len(teile) - 1 else ""}'
                         f'</tspan>' for i, t in enumerate(teile))
        namen.append(f'<text x="{b["x"]}" y="{b["y"] - (len(teile) - 1) * 13 + 7}" data-name="{name}">{zeilen}</text>')
    return (f'<div class="zk"><div class="zk-raster"><div class="zk-karte"><svg viewBox="0 0 {_GEO["breite"]} {_GEO["hoehe"]}" '
            f'role="group" aria-label="Karte der Berliner Bezirke">'
            f'<g class="zk-flaechen">{"".join(flaechen)}</g><g class="zk-namen" aria-hidden="true">{"".join(namen)}</g>'
            f'<g class="zk-nadeln"></g></svg><div class="zk-blase" role="dialog" hidden></div></div>'
            f'<div class="zk-info" aria-live="polite"></div></div></div>')


def karten_punkt(breitengrad: float, laengengrad: float) -> tuple[float, float]:
    """Breiten- und Längengrad in Koordinaten der Kartenzeichnung (dieselbe Projektion wie die Bezirke)."""
    pr = _GEO["projektion"]
    x = (float(laengengrad) - pr["west"]) * pr["kx"] * pr["massstab"]
    y = (pr["nord"] - float(breitengrad)) * pr["massstab"]
    return round(x, 1), round(y, 1)


_karte = st.components.v2.component(
    "zlmv_berlin_karte", html=_karte_html(), css=_lesen("karte.css"), js=_lesen("karte.js"))


def berlin_karte(bezirke: dict, gesamt: dict, nadeln: list[dict], key: str = "berlin_karte"):
    """Karte anzeigen. nadeln: Spielstätten mit x, y, name, adresse, plaetze, bezirk, vereine [{id, name}].

    Rückgabe: ID des angeklickten Vereins oder None.
    """
    ergebnis = _karte(data=_json_sicher({"bezirke": bezirke, "gesamt": gesamt, "nadeln": nadeln}), key=key,
                      on_verein_change=lambda: None)
    return ergebnis.verein
