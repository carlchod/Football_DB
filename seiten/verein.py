"""Seiten für Vereinsverantwortliche: Aufstellung melden und Spielerpässe des eigenen Vereins."""

import datetime as dt
from html import escape

import pandas as pd
import streamlit as st

import auth
import db
import komponenten
import ui

STARTELF = 11
BANK_MAX = 7


def _verein_waehlen(nur_mit_mannschaften: bool = False) -> tuple[int, str]:
    """Verein, für den die Seite arbeitet.

    Ein Vereinskonto ist an seinen Verein gebunden und bekommt keine Auswahl. Der Verband wählt frei.
    """
    eigener = auth.verein()
    if eigener:
        return eigener
    df = db.abfrage("SELECT DISTINCT verein_id, verein AS name FROM v_teilnahme ORDER BY 2" if nur_mit_mannschaften
                    else "SELECT verein_id, name FROM verein ORDER BY name")
    namen = dict(zip(df["verein_id"].astype(int), df["name"]))
    verein_id = ui.stabile_auswahl(st.selectbox, "Verein", list(namen), namen.get, merk="mein_verein")
    return verein_id, namen[verein_id]


def _verein_und_mannschaft():
    a, b = st.columns(2)
    if auth.verein():
        verein_id, _ = auth.verein()
        feld = a
    else:
        with a:
            verein_id, _ = _verein_waehlen(nur_mit_mannschaften=True)
        feld = b
    teams = db.abfrage("""SELECT teilnahme_id, mannschaft FROM v_teilnahme WHERE verein_id = %s ORDER BY nummer""",
                       (verein_id,))
    tnamen = dict(zip(teams["teilnahme_id"].astype(int), teams["mannschaft"]))
    teilnahme_id = feld.selectbox("Mannschaft", list(tnamen), format_func=tnamen.get, key=f"team_{verein_id}")
    return verein_id, teilnahme_id


# ------------------------------------------------------------------ Aufstellung melden

def _stand_aus_db(kader: pd.DataFrame, merk: dict | None) -> dict:
    """Ausgangsstand für den Teambuilder: gemerkte Formation und Positionen, wenn sie zur DB passen."""
    start_ids = [int(i) for i in kader.loc[kader["startelf"], "kader_id"]]
    bank_ids = [int(i) for i in kader.loc[kader["bank"], "kader_id"]]
    if merk and sorted(i for i in merk["start"] if i) == sorted(start_ids) and sorted(merk["bank"]) == sorted(bank_ids):
        return merk
    formation = merk["formation"] if merk else komponenten.STANDARD_FORMATION
    gruppe_von = dict(zip(kader["kader_id"].astype(int), kader["position"]))
    return {"formation": formation, "start": komponenten.verteilen(formation, start_ids, gruppe_von), "bank": bank_ids}


def freigabe_text(spiel, teilnahme_id: int) -> str:
    """„freigegeben am …“ oder „noch nicht freigegeben“ für eine Mannschaft eines Spiels (Zeile aus v_spiel)."""
    spalte = "heim_freigegeben_am" if int(spiel["heim_teilnahme_id"]) == teilnahme_id else "gast_freigegeben_am"
    wann = spiel[spalte]
    return "noch nicht freigegeben" if pd.isna(wann) else f"freigegeben am {wann:%d.%m.%Y um %H:%M} Uhr"


def _bogen_schreiben(cur, spiel_id: int, kader_ids: list[int], start: list[int], bank: list[int]):
    """Spielberichtsbogen einer Mannschaft auf den neuen Stand bringen.

    Nur die Unterschiede werden geschrieben: Wer bleibt, behält seine Zeile (und damit Tore, Karten und Wechsel),
    wer nicht mehr dabei ist, wird gelöscht, wer neu ist, eingefügt.
    """
    cur.execute("SELECT kader_id, startelf FROM spieltag_kader WHERE spiel_id = %s AND kader_id = ANY(%s)",
                (spiel_id, kader_ids))
    vorhanden = dict(cur.fetchall())
    soll = {k: True for k in start} | {k: False for k in bank}
    weg = [k for k in vorhanden if k not in soll]
    if weg:
        cur.execute("DELETE FROM spieltag_kader WHERE spiel_id = %s AND kader_id = ANY(%s)", (spiel_id, weg))
    for kader_id, ist_start in soll.items():
        if kader_id not in vorhanden:
            cur.execute("INSERT INTO spieltag_kader (startelf, spiel_id, kader_id) VALUES (%s, %s, %s)",
                        (ist_start, spiel_id, kader_id))
        elif vorhanden[kader_id] != ist_start:
            cur.execute("UPDATE spieltag_kader SET startelf = %s WHERE spiel_id = %s AND kader_id = %s",
                        (ist_start, spiel_id, kader_id))


def aufstellung_bearbeiten(spiel_id: int, teilnahme_id: int, durch: str, schluessel: str):
    """Teambuilder für ein Spiel und eine Mannschaft samt Prüfung und Speichern.

    durch = "verein": Entwurf speichern oder freigeben (vor dem Anstoß).
    durch = "staffelleitung" oder "verband": nachtragen oder korrigieren; die Freigabe wird in derselben
    Transaktion zurückgenommen, die Aufstellung geändert und wieder freigegeben.
    """
    kader = db.abfrage("""
        SELECT k.kader_id, k.rueckennummer AS nr, p.vorname || ' ' || p.nachname AS spieler, p.nachname, sp.position,
               fn_sperrgrund(k.kader_id, %(spiel)s) AS sperre,
               coalesce(sk.startelf, false) AS startelf,
               (sk.spieltag_kader_id IS NOT NULL AND NOT sk.startelf) AS bank,
               (sk.spieltag_kader_id IS NOT NULL AND EXISTS (
                    SELECT 1 FROM tor t WHERE sk.spieltag_kader_id IN (t.spieltag_kader_id, t.vorlage_spieltag_kader_id)
                    UNION ALL SELECT 1 FROM karte ka WHERE ka.spieltag_kader_id = sk.spieltag_kader_id
                    UNION ALL SELECT 1 FROM wechsel w
                     WHERE sk.spieltag_kader_id IN (w.spieltag_kader_id_raus, w.spieltag_kader_id_rein))) AS hat_ereignis
        FROM kader k
        JOIN person p   ON p.person_id = k.person_id
        JOIN spieler sp ON sp.person_id = k.person_id
        LEFT JOIN spieltag_kader sk ON sk.kader_id = k.kader_id AND sk.spiel_id = %(spiel)s
        WHERE k.teilnahme_id = %(t)s
        ORDER BY CASE sp.position WHEN 'Tor' THEN 1 WHEN 'Abwehr' THEN 2 WHEN 'Mittelfeld' THEN 3 ELSE 4 END, k.rueckennummer
        """, {"spiel": spiel_id, "t": teilnahme_id})
    if kader.empty:
        st.info("Im Kader dieser Mannschaft steht noch niemand.")
        return
    vorher_gemeldet = bool((kader["startelf"] | kader["bank"]).any())
    info = kader.set_index(kader["kader_id"].astype(int))

    # Formation und Positionen sind nicht in der DB gespeichert; die Sitzung merkt sie sich je Spiel
    brett_name = f"brett_{schluessel}_{spiel_id}_{teilnahme_id}"
    merk_name = f"formation_{spiel_id}_{teilnahme_id}"
    an_db = bool(st.session_state.get("sperre_testen", False))
    spieler = [{"id": int(r["kader_id"]), "nr": int(r["nr"]), "name": r["spieler"], "nachname": r["nachname"],
                "pos": r["position"], "sperre": r["sperre"]} for _, r in kader.iterrows()]
    stand = komponenten.aufstellung_brett(spieler, _stand_aus_db(kader, st.session_state.get(merk_name)),
                                          gesperrte_erlaubt=an_db,
                                          # Komponenten-Schlüssel dürfen kein "__" enthalten
                                          key=ui.schluessel(brett_name).replace("__", "_v"))

    gueltig = set(info.index)
    start = [int(i) for i in stand.get("start", []) if i is not None and int(i) in gueltig]
    bank = [int(i) for i in stand.get("bank", []) if int(i) in gueltig]
    torwart = stand["start"][0] if stand.get("start") else None

    with st.container(horizontal=True, gap="medium"):
        st.metric("Startelf", f"{len(start)} von {STARTELF}", width="content")
        st.metric("Ersatzbank", f"{len(bank)} von höchstens {BANK_MAX}", width="content")
        st.metric("Im Tor", info.at[int(torwart), "spieler"] if torwart is not None else "–", width="content")

    probleme = []
    leer = not start and not bank
    if leer:
        st.caption("Noch niemand aufgestellt.")
    elif len(start) != STARTELF:
        probleme.append(f"Die Startelf braucht genau {STARTELF} Spieler.")
    if torwart is not None and info.at[int(torwart), "position"] != "Tor":
        st.warning(f"Im Tor steht {info.at[int(torwart), 'spieler']}, sonst {info.at[int(torwart), 'position']}. "
                   "Die Meldung ist trotzdem möglich.", icon=":material/warning:")
    if len(bank) > BANK_MAX:
        probleme.append(f"Auf der Ersatzbank sind höchstens {BANK_MAX} Spieler erlaubt.")
    if len(set(start) | set(bank)) != len(start) + len(bank):
        probleme.append("Ein Spieler steht zweimal auf dem Spielberichtsbogen.")
    mit_ereignis = [i for i in info.index[info["hat_ereignis"]] if i not in set(start) | set(bank)]
    if mit_ereignis:
        probleme.append("Mit Tor, Karte oder Wechsel im Spielbericht und deshalb nicht streichbar: "
                        + ", ".join(info.at[i, "spieler"] for i in mit_ereignis) + ".")

    gesperrt = [i for i in start + bank if pd.notna(info.at[i, "sperre"])]
    with st.expander("Für die Präsentation: Sperrprüfung der Datenbank zeigen"):
        st.toggle("Gesperrte Spieler trotzdem aufstellen und an die Datenbank senden", key="sperre_testen",
                  help="Dann prüft nur noch der Trigger. Er lehnt Spieler mit laufender Sperre ab.")
    if gesperrt:
        text = "Gesperrt: " + "; ".join(f"{info.at[i, 'spieler']} ({info.at[i, 'sperre']})" for i in gesperrt)
        if an_db:
            st.warning(text + ". Die Meldung geht trotzdem an die Datenbank.", icon=":material/warning:")
        else:
            probleme.append(text + ".")
    for p in probleme:
        st.error(p, icon=":material/error:")

    kader_ids = [int(i) for i in kader["kader_id"]]
    gesperrt_zum_speichern = bool(probleme) or leer

    def merken():
        st.session_state[merk_name] = {"formation": stand["formation"], "start": stand["start"], "bank": bank}

    if durch == "verein":
        links, mitte, rechts = st.columns(3)
        if links.button("Aufstellung freigeben", type="primary", disabled=gesperrt_zum_speichern, width="stretch",
                        icon=":material/lock:", help="Danach ist die Aufstellung gesperrt. Das Spiel kann beginnen, "
                                                     "sobald auch der Gegner freigegeben hat."):
            def freigeben(cur):
                _bogen_schreiben(cur, spiel_id, kader_ids, start, bank)
                cur.execute("INSERT INTO aufstellung_freigabe (spiel_id, teilnahme_id) VALUES (%s, %s)",
                            (spiel_id, teilnahme_id))
            ok, fehler = db.transaktion(freigeben)
            if ok:
                merken()
                ui.melden(f"Aufstellung im {stand['formation']} freigegeben: {len(start)} Spieler in der Startelf, "
                          f"{len(bank)} auf der Bank. Ändern kann sie jetzt nur noch die Staffelleitung.", brett_name)
            else:
                db.fehler_anzeigen(fehler, "Aufstellung nicht freigegeben")
        if mitte.button("Als Entwurf speichern", disabled=gesperrt_zum_speichern, width="stretch",
                        icon=":material/save:"):
            ok, fehler = db.transaktion(lambda cur: _bogen_schreiben(cur, spiel_id, kader_ids, start, bank))
            if ok:
                merken()
                ui.melden(f"Entwurf im {stand['formation']} gespeichert. Freigegeben ist die Aufstellung noch nicht.",
                          brett_name)
            else:
                db.fehler_anzeigen(fehler, "Entwurf nicht gespeichert")
        if vorher_gemeldet and rechts.button("Entwurf löschen", width="stretch", icon=":material/delete:"):
            ok, fehler = db.transaktion(lambda cur: cur.execute(
                "DELETE FROM spieltag_kader WHERE spiel_id = %s AND kader_id = ANY(%s)", (spiel_id, kader_ids)))
            if ok:
                st.session_state.pop(merk_name, None)
                ui.melden("Entwurf gelöscht.", brett_name)
            else:
                db.fehler_anzeigen(fehler, "Entwurf nicht gelöscht")
    else:
        if st.button("Aufstellung nachtragen und freigeben", type="primary", disabled=gesperrt_zum_speichern,
                     icon=":material/lock:"):
            def nachtragen(cur):
                cur.execute("DELETE FROM aufstellung_freigabe WHERE spiel_id = %s AND teilnahme_id = %s",
                            (spiel_id, teilnahme_id))
                _bogen_schreiben(cur, spiel_id, kader_ids, start, bank)
                cur.execute("INSERT INTO aufstellung_freigabe (spiel_id, teilnahme_id, freigegeben_durch) "
                            "VALUES (%s, %s, %s)", (spiel_id, teilnahme_id, durch))
            ok, fehler = db.transaktion(nachtragen)
            if ok:
                merken()
                st.session_state.pop(f"korrigieren_{spiel_id}_{teilnahme_id}", None)
                ui.melden(f"Aufstellung nachgetragen und freigegeben: {len(start)} Spieler in der Startelf, "
                          f"{len(bank)} auf der Bank.", brett_name)
            else:
                db.fehler_anzeigen(fehler, "Aufstellung nicht nachgetragen")


def seite_aufstellung():
    st.title("Aufstellung melden")
    ui.meldung_zeigen()
    st.caption("Wähle Spiel und Formation, setze die Spieler auf ihre Positionen und auf die Ersatzbank und gib die "
               "Aufstellung frei. Das Spiel kann erst beginnen, wenn beide Mannschaften freigegeben haben. "
               "Gesperrte Spieler sind rot markiert und lassen sich nicht aufstellen.")
    _, teilnahme_id = _verein_und_mannschaft()
    jetzt = db.jetzt()

    offen = db.wert("""SELECT count(*) FROM v_spiel
                       WHERE %(t)s IN (heim_teilnahme_id, gast_teilnahme_id) AND anstoss_zeit <= %(jetzt)s
                         AND CASE WHEN heim_teilnahme_id = %(t)s THEN heim_freigegeben_am
                                  ELSE gast_freigegeben_am END IS NULL""", {"t": teilnahme_id, "jetzt": jetzt})
    spiele = db.abfrage("""
        SELECT * FROM v_spiel WHERE %(t)s IN (heim_teilnahme_id, gast_teilnahme_id) AND anstoss_zeit > %(jetzt)s
        ORDER BY anstoss_zeit, spieltag""", {"t": teilnahme_id, "jetzt": jetzt})
    if offen:
        st.info(f"{ui.spiele_wort(int(offen))} dieser Mannschaft liegen schon hinter uns, ohne dass ihre "
                "Aufstellung freigegeben wurde. Nach dem Anstoß kann nur noch die Staffelleitung eine Aufstellung "
                "nachtragen.", icon=":material/history:")
    if spiele.empty:
        st.info("Für diese Mannschaft steht kein Spiel an.")
        return

    def spieltext(sid):
        s = spiele[spiele["spiel_id"] == sid].iloc[0]
        eigene = freigabe_text(s, teilnahme_id)
        return (f"{s['spieltag']}. Spieltag: {s['heim']} gegen {s['gast']}, "
                f"{ui.datum_kurz(s['anstoss_zeit'])}{s['anstoss_zeit']:%Y}, {ui.uhrzeit(s['anstoss_zeit'])} Uhr"
                + (", freigegeben" if eigene.startswith("freigegeben") else ""))
    # Alle kommenden Spiele nach Datum in einer Auswahlliste; vorausgewählt ist das nächste Spiel
    spiel_id = ui.stabile_auswahl(st.selectbox, f"Spiel ({ui.spiele_wort(len(spiele))} stehen noch an, nach Datum)",
                                  [int(i) for i in spiele["spiel_id"]], spieltext, merk=f"auf_spiel_{teilnahme_id}")
    spiel = spiele[spiele["spiel_id"] == spiel_id].iloc[0]
    gegner_id = int(spiel["gast_teilnahme_id"] if int(spiel["heim_teilnahme_id"]) == teilnahme_id
                    else spiel["heim_teilnahme_id"])
    gegner = spiel["gast"] if gegner_id == int(spiel["gast_teilnahme_id"]) else spiel["heim"]
    eigene = freigabe_text(spiel, teilnahme_id)
    st.caption(f"Eigene Aufstellung: {eigene}. {gegner}: {freigabe_text(spiel, gegner_id)}.")

    if eigene.startswith("freigegeben"):
        bogen, ereignisse = ui.spielbericht_daten(spiel_id)
        st.success(f"Die Aufstellung ist {eigene} und damit gesperrt. Ändern kann sie nur noch die "
                   "Staffelleitung.", icon=":material/lock:")
        st.markdown(ui.aufstellung_html(bogen, ereignisse, teilnahme_id), unsafe_allow_html=True)
    else:
        aufstellung_bearbeiten(spiel_id, teilnahme_id, "verein", "verein")

    ui.technik(
        "Freigabe und Trigger",
        "Der Teambuilder läuft im Browser und schickt nach jeder Änderung die Startelf und die Bank an die App. "
        "Beim Speichern schreibt die App die Zeilen in `spieltag_kader`; die Formation speichert sie nicht, weil "
        "das Schema dafür keine Spalten hat. Vor jedem Einfügen prüfen die Trigger `blockiere_gesperrte_spieler` "
        "(Sperre aus `fn_sperrgrund`) und `pruefe_spielberechtigung` (gültiger Pass). Die Freigabe ist eine Zeile "
        "in `aufstellung_freigabe`: Der Trigger `pruefe_freigabe` verlangt genau 11 Spieler in der Startelf und "
        "höchstens 7 auf der Bank und lässt Vereine nur vor dem Anstoß freigeben. Danach sperrt "
        "`sperre_freigegebene_aufstellung` jede Änderung an dieser Aufstellung, und erst wenn beide Mannschaften "
        "freigegeben haben, nimmt `spielereignis` Tore, Karten und Wechsel an.",
        "-- Freigeben in einer Transaktion\n"
        "INSERT INTO spieltag_kader (startelf, spiel_id, kader_id) VALUES (:startelf, :spiel, :kader_id);\n"
        "INSERT INTO aufstellung_freigabe (spiel_id, teilnahme_id) VALUES (:spiel, :mannschaft);")


# ------------------------------------------------------------------ Spielerpässe des eigenen Vereins

ANSICHTEN = {"aktuell": "Aktuell", "neu": "Zugänge", "ehemalig": "Ehemalige"}
_DATUM = {"format": "DD.MM.YYYY"}


def _paesse_des_vereins(verein_id: int, heute) -> "pd.DataFrame":
    """Eine Zeile je Spieler, der bei diesem Verein einen Pass hat oder hatte.

    art: aktuell (Pass gilt heute), neu (Pass gilt erst später), ehemalig (alle Pässe hier abgelaufen).
    anderer_verein: Verein, bei dem der Spieler heute einen gültigen Pass hat, falls nicht hier.
    """
    return db.abfrage("""
        WITH p AS (
            SELECT sp.person_id, sp.gueltig_ab, sp.gueltig_bis,
                   CASE WHEN %(heute)s BETWEEN sp.gueltig_ab AND sp.gueltig_bis THEN 'aktuell'
                        WHEN sp.gueltig_ab > %(heute)s THEN 'neu' ELSE 'ehemalig' END AS art
            FROM spielerpass sp WHERE sp.verein_id = %(v)s),
        je_spieler AS (
            SELECT DISTINCT ON (person_id) * FROM p
            ORDER BY person_id, CASE art WHEN 'aktuell' THEN 0 WHEN 'neu' THEN 1 ELSE 2 END, gueltig_bis DESC)
        SELECT j.person_id, j.art, pe.nachname || ', ' || pe.vorname AS spieler,
               extract(year FROM pe.geburtsdatum)::int AS jg, j.gueltig_ab, j.gueltig_bis,
               k.mannschaft, k.rueckennummer AS nr,
               (SELECT v.name FROM spielerpass s2 JOIN verein v ON v.verein_id = s2.verein_id
                 WHERE s2.person_id = j.person_id AND s2.verein_id <> %(v)s
                   AND %(heute)s BETWEEN s2.gueltig_ab AND s2.gueltig_bis LIMIT 1) AS anderer_verein
        FROM je_spieler j
        JOIN person pe ON pe.person_id = j.person_id
        LEFT JOIN LATERAL (SELECT t.nummer || '. Mannschaft' AS mannschaft, kd.rueckennummer FROM kader kd
                           JOIN v_teilnahme t ON t.teilnahme_id = kd.teilnahme_id
                           WHERE kd.person_id = j.person_id AND t.verein_id = %(v)s
                           ORDER BY t.nummer LIMIT 1) k ON true
        ORDER BY pe.nachname, pe.vorname""", {"v": verein_id, "heute": heute}).fillna({"mannschaft": "kein Kader"})


def _spalten(ansicht: str) -> tuple[list, dict]:
    if ansicht == "aktuell":
        spalten = ["spieler", "jg", "mannschaft", "nr", "gueltig_bis"]
    elif ansicht == "neu":
        spalten = ["spieler", "jg", "gueltig_ab", "gueltig_bis", "anderer_verein"]
    else:
        spalten = ["spieler", "jg", "gueltig_bis", "anderer_verein"]
    config = {
        "spieler": st.column_config.TextColumn("Spieler", width=200),
        "jg": st.column_config.NumberColumn("Jg.", format="%d", width=60),
        "mannschaft": st.column_config.TextColumn("Mannschaft", width=120),
        "nr": st.column_config.NumberColumn("Nr.", width=50),
        "gueltig_ab": st.column_config.DateColumn("Gültig ab", width=100, **_DATUM),
        "gueltig_bis": st.column_config.DateColumn("Pass endete" if ansicht == "ehemalig" else "Gültig bis",
                                                   width=100, **_DATUM),
        "anderer_verein": st.column_config.TextColumn("Bisher bei" if ansicht == "neu" else "Jetzt bei", width=180),
    }
    return spalten, config


def _passhistorie(person_id: int, name: str, heute):
    paesse = db.abfrage("""SELECT v.name AS verein, sp.gueltig_ab, sp.gueltig_bis
                           FROM spielerpass sp JOIN verein v ON v.verein_id = sp.verein_id
                           WHERE sp.person_id = %s ORDER BY sp.gueltig_ab DESC""", (person_id,))
    zeilen = []
    for _, r in paesse.iterrows():
        status = ("gültig" if r["gueltig_ab"] <= heute <= r["gueltig_bis"]
                  else "gilt erst später" if r["gueltig_ab"] > heute else "abgelaufen")
        zeilen.append(f'<li><strong>{escape(r["verein"])}</strong><span>{r["gueltig_ab"]:%d.%m.%Y} bis '
                      f'{r["gueltig_bis"]:%d.%m.%Y}, {status}</span></li>')
    with st.container(border=True):
        st.subheader(name)
        st.markdown(f'<ul class="zl-paesse">{"".join(zeilen)}</ul>', unsafe_allow_html=True)


def _spieler_anmelden(verein_id: int, verein: str, heute):
    """Neuen Pass für diesen Verein ausstellen, zum Beispiel bei einem Wechsel von einem anderen Verein."""
    kandidaten = db.abfrage("""
        SELECT p.person_id, p.nachname || ', ' || p.vorname AS name, extract(year FROM p.geburtsdatum)::int AS jg,
               (SELECT v.name FROM spielerpass sp JOIN verein v ON v.verein_id = sp.verein_id
                 WHERE sp.person_id = p.person_id AND %(heute)s BETWEEN sp.gueltig_ab AND sp.gueltig_bis LIMIT 1) AS verein
        FROM person p JOIN spieler s ON s.person_id = p.person_id
        WHERE NOT EXISTS (SELECT 1 FROM spielerpass sp WHERE sp.person_id = p.person_id
                          AND sp.verein_id = %(v)s AND sp.gueltig_bis >= %(heute)s)
        ORDER BY p.nachname, p.vorname""", {"v": verein_id, "heute": heute})
    texte = {int(r["person_id"]): f"{r['name']} ({r['jg']}), " + (f"derzeit {r['verein']}" if r["verein"]
                                                                  else "ohne gültigen Pass")
             for _, r in kandidaten.iterrows()}

    with st.container(border=True):
        st.subheader("Spieler anmelden")
        st.caption(f"Stellt einen Pass für {verein} aus, zum Beispiel bei einem Vereinswechsel. "
                   "Ein Spieler darf zu jedem Zeitpunkt nur einen gültigen Pass haben.")
        with st.form(ui.schluessel("pass_anmelden"), border=False):
            person_id = st.selectbox("Spieler", list(texte), format_func=texte.get, index=None,
                                     placeholder="Nachnamen eingeben")
            ab = st.date_input("Gültig ab", value=heute, format="DD.MM.YYYY")
            bis = st.date_input("Gültig bis", value=dt.date(heute.year + 2, 6, 30), format="DD.MM.YYYY")
            beenden = st.checkbox("Bisherigen Pass am Vortag beenden", value=True,
                                  help="Ohne diesen Schritt lehnt die Datenbank den neuen Pass ab, "
                                       "weil sich zwei Pässe überschneiden würden.")
            absenden = st.form_submit_button("Pass ausstellen", type="primary", width="stretch")
    if not absenden:
        return
    if person_id is None:
        st.error("Bitte zuerst den Spieler wählen.", icon=":material/error:")
        return

    def ausstellen(cur):
        if beenden:
            cur.execute("""UPDATE spielerpass SET gueltig_bis = %(ab)s::date - 1
                           WHERE person_id = %(p)s AND gueltig_ab < %(ab)s AND gueltig_bis >= %(ab)s""",
                        {"ab": ab, "p": person_id})
        cur.execute("INSERT INTO spielerpass (gueltig_ab, gueltig_bis, person_id, verein_id) VALUES (%s, %s, %s, %s)",
                    (ab, bis, person_id, verein_id))
    ok, fehler = db.transaktion(ausstellen)
    if ok:
        name = " ".join(reversed(texte[person_id].split(" (")[0].split(", ", 1)))
        ui.melden(f"Pass für {name} bei {verein} ab {ab:%d.%m.%Y} ausgestellt.", "pass_anmelden", "pass_tabelle")
    else:
        db.fehler_anzeigen(fehler, "Pass nicht ausgestellt")


def seite_paesse():
    st.title("Spielerpässe")
    ui.meldung_zeigen()
    heute = db.jetzt().date()
    if auth.verein():
        verein_id, verein = auth.verein()
        st.caption(f"{verein}. Du siehst nur Spieler, die bei deinem Verein einen Pass haben oder hatten.")
    else:
        oben, _ = st.columns([2, 3])
        with oben:
            verein_id, verein = _verein_waehlen()

    df = _paesse_des_vereins(verein_id, heute)
    anzahl = df["art"].value_counts()

    links, rechts = st.columns([2, 1], gap="large")
    with links:
        # Die Anzahl steht in der Beschriftung; ändert sie sich, springt die Ansicht auf "Aktuell"
        ansicht = st.segmented_control(
            "Ansicht", list(ANSICHTEN), format_func=lambda a: f"{ANSICHTEN[a]} ({int(anzahl.get(a, 0))})",
            default="aktuell", key="pass_ansicht", required=True, label_visibility="collapsed")
        suche = st.text_input("Suche", placeholder="Name", key="pass_suche", icon=":material/search:",
                              label_visibility="collapsed")
        liste = df[df["art"] == ansicht]
        if suche.strip():
            liste = liste[liste["spieler"].str.contains(suche.strip(), case=False, regex=False)]
        liste = liste.reset_index(drop=True)

        if liste.empty:
            if suche.strip():
                st.info("Kein Spieler passt zur Suche.", icon=":material/search_off:")
            elif ansicht == "neu":
                st.info("Zurzeit keine Zugänge, also keine Pässe, die erst später gelten. "
                        "Neue Spieler meldest du unter „Spieler anmelden“ an.",
                        icon=":material/person_add:")
            else:
                st.info("Keine Spieler in dieser Ansicht.")
        auswahl = None
        if not liste.empty:
            spalten, config = _spalten(ansicht)
            st.caption("Klicke einen Spieler an, um alle seine Pässe zu sehen.")
            tabelle = st.dataframe(
                liste[spalten], hide_index=True, width="stretch", height=min(38 + 35 * len(liste), 560),
                column_config=config, on_select="rerun", selection_mode="single-row", placeholder="–",
                key=f"{ui.schluessel('pass_tabelle')}_{verein_id}_{ansicht}_{suche.strip().lower()}")
            if tabelle.selection.rows:
                auswahl = liste.iloc[tabelle.selection.rows[0]]
    with rechts:
        # Die Passhistorie steht oben rechts, damit sie neben der angeklickten Zeile sichtbar ist
        if auswahl is not None:
            name = " ".join(reversed(auswahl["spieler"].split(", ", 1)))
            _passhistorie(int(auswahl["person_id"]), name, heute)
        _spieler_anmelden(verein_id, verein, heute)

    ui.technik(
        "Exclusion Constraint exclude_kein_doppelpass",
        "Die Liste zeigt nur Pässe des angemeldeten Vereins; dafür sorgt die Bedingung `verein_id = :verein` "
        "mit der Vereinsnummer aus dem Konto. Die Datenbank verhindert überlappende Pässe einer Person mit einem "
        "Exclusion Constraint über den Zeitraum `daterange(gueltig_ab, gueltig_bis, '[]')`. Die Anmeldung läuft "
        "in einer Transaktion: erst wird der alte Pass beendet, dann der neue eingefügt. Schlägt ein Schritt "
        "fehl, bleibt alles unverändert. Lass das Häkchen weg, um die Ablehnung durch die Datenbank zu sehen.",
        "UPDATE spielerpass SET gueltig_bis = :ab - 1\n WHERE person_id = :spieler AND gueltig_ab < :ab AND gueltig_bis >= :ab;\n"
        "INSERT INTO spielerpass (gueltig_ab, gueltig_bis, person_id, verein_id) VALUES (:ab, :bis, :spieler, :verein);")
