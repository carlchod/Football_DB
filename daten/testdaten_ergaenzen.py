"""Erzeugt sql/testdaten_stadien_termine_schiedsrichter.sql aus dem aktuellen Stand der Datenbank.

Ergänzt die Testdaten aus TestDataGenerator/data_generator.py, ohne vorhandene Spieler, Kader, Aufstellungen,
Tore oder Karten zu ändern:

  1. Vereine liegen im Bezirk, in dem sie wirklich spielen.
  2. Jeder Verein bekommt ein Heimstadion. Wo eine Anlage tatsächlich im Bezirk des Vereins liegt, wird sie
     genommen; sonst wandert eine Anlage mit Straßennamen in den Bezirk. Vereine aus demselben Bezirk teilen
     sich teilweise eine Anlage, acht Anlagen bleiben frei für Verlegungen.
  3. Die Heimstadien bekommen eine ausgedachte Adresse und Koordinaten im Bezirk.
  4. Jede Mannschaft bekommt einen Heimplatz in ihrem Stadion.
  5. Jeder Spieltag liegt an einem Wochenende: Hinrunde ab 16.08.2026, Rückrunde ab 28.02.2027 (ohne Ostern
     und Pfingsten). Heimspiele finden im Stadion des Heimvereins statt, ohne Doppelbelegung eines Platzes.
     Freigabe- und Berichtszeiten wandern mit dem Anstoß mit.
  6. Eine Rote Karte mit Urteil wandert ins letzte Spiel ihres Spielers vor der Sperre, damit er nach den neuen
     Terminen nicht trotz Sperre im Kader steht.
  7. 150 Schiedsrichter (3 je Verein); sie leiten die gespielten Hinrundenspiele unter Einhaltung aller Regeln
     des Triggers pruefe_schiedsrichter.

Aufruf:  python3 daten/testdaten_ergaenzen.py <lokale_datenbank> > sql/testdaten_stadien_termine_schiedsrichter.sql
Das Ergebnis ist deterministisch (feste Zufallszahlen) und enthält feste Werte, damit es in Supabase genauso
wirkt wie lokal. Es prüft vorher, dass die Spiele noch genau dem Ausgangsstand entsprechen.
"""
import datetime as dt
import json
import math
import random
import re
import sys
from pathlib import Path

import psycopg2
from faker import Faker

DB = sys.argv[1]
ZUFALL = random.Random(2026)
conn = psycopg2.connect(dbname=DB)
cur = conn.cursor()


def abfrage(sql, *args):
    cur.execute(sql, args)
    return cur.fetchall()


def q(s):
    return "NULL" if s is None else "'" + str(s).replace("'", "''") + "'"


# ---------------------------------------------------------------- Ausgangsstand
FINGERABDRUCK_SPIEL = abfrage("SELECT md5(string_agg(z::text, '|' ORDER BY z.spiel_id)) FROM spiel z")[0][0]
BEZIRK_ID = {n: i for i, n in abfrage("SELECT bezirk_id, name FROM bezirk")}
VEREIN_ID = {n: i for i, n in abfrage("SELECT verein_id, name FROM verein")}
ANLAGE_ID = {n: i for i, n in abfrage("SELECT sportanlage_id, name FROM sportanlage")}
assert len(VEREIN_ID) == 50 and len(ANLAGE_ID) == 40

# ---------------------------------------------------------------- 1. Bezirke der Vereine (wo sie spielen)
VEREIN_BEZIRK = {
    "VfB Friedrichshain": "Friedrichshain-Kreuzberg", "BSV Al-Dersimspor": "Friedrichshain-Kreuzberg",
    "Hilalspor Berlin": "Friedrichshain-Kreuzberg", "FSV Hansa 07": "Friedrichshain-Kreuzberg",
    "Berliner AK 07": "Mitte", "SC Union 06 Berlin": "Mitte", "SD Croatia Berlin": "Mitte",
    "SV Empor Berlin": "Pankow", "BSV Heinersdorf": "Pankow", "SG Blankenburg": "Pankow",
    "Weißenseer FC": "Pankow", "VfB Einheit zu Pankow": "Pankow",
    "CFC Hertha 06": "Charlottenburg-Wilmersdorf", "TuS Makkabi Berlin": "Charlottenburg-Wilmersdorf",
    "SC Charlottenburg": "Charlottenburg-Wilmersdorf", "Türkspor Berlin": "Charlottenburg-Wilmersdorf",
    "Berliner SC": "Charlottenburg-Wilmersdorf",
    "SC Staaken": "Spandau", "FSV Spandauer Kickers": "Spandau", "SSC Teutonia": "Spandau", "FC Spandau 06": "Spandau",
    "Hertha 03 Zehlendorf": "Steglitz-Zehlendorf", "SFC Stern 1900": "Steglitz-Zehlendorf",
    "SC Lankwitz": "Steglitz-Zehlendorf",
    "Blau-Weiß 90 Berlin": "Tempelhof-Schöneberg", "FC Internationale Berlin": "Tempelhof-Schöneberg",
    "FC Stern Marienfelde": "Tempelhof-Schöneberg", "1. Traber FC Mariendorf": "Tempelhof-Schöneberg",
    "VfL Schöneberg": "Tempelhof-Schöneberg", "Friedenauer TSC": "Tempelhof-Schöneberg",
    "Concordia Britz": "Neukölln", "Tasmania Berlin": "Neukölln", "TSV Rudow": "Neukölln",
    "Grün-Weiss Neukölln": "Neukölln", "DJK Schwarz-Weiss Neukölln": "Neukölln",
    "VSG Altglienicke": "Treptow-Köpenick", "Köpenicker SC": "Treptow-Köpenick", "Adlershofer BC": "Treptow-Köpenick",
    "SV Schmöckwitz-Eichwalde": "Treptow-Köpenick", "SV Treptow 46": "Treptow-Köpenick", "FC Treptow": "Treptow-Köpenick",
    "Eintracht Mahlsdorf": "Marzahn-Hellersdorf", "VfB Fortuna Biesdorf": "Marzahn-Hellersdorf",
    "SV Lichtenberg 47": "Lichtenberg", "SV Sparta Lichtenberg": "Lichtenberg",
    "Füchse Berlin Reinickendorf": "Reinickendorf", "Frohnauer SC": "Reinickendorf", "Nordberliner SC": "Reinickendorf",
    "VfB Hermsdorf": "Reinickendorf", "Wittenauer SC Concordia": "Reinickendorf",
}
assert set(VEREIN_BEZIRK) == set(VEREIN_ID), set(VEREIN_ID) ^ set(VEREIN_BEZIRK)

# ---------------------------------------------------------------- 2. und 3. Heimstadien mit Adresse
# Anlage: (Vereine, Ortsteil, Straße, Hausnummer, PLZ). Die erste Anlage je Verein ist sein Heimstadion.
# Liegt die Anlage wirklich in diesem Bezirk, bleibt sie dort; die übrigen ziehen in den Bezirk ihrer Vereine.
STADIEN = {
    "Poststadion": (["Berliner AK 07", "SC Union 06 Berlin"], "Moabit", "Am Poststadion", 6, 10557),
    "Sportplatz Wullenweberstraße": (["SD Croatia Berlin"], "Hansaviertel", "Wullenweberstraße", 14, 10555),
    "Katzbachstadion": (["Hilalspor Berlin"], "Kreuzberg", "Katzbachstraße", 12, 10965),
    "Sportanlage Lobeckstraße": (["FSV Hansa 07"], "Kreuzberg", "Lobeckstraße", 62, 10969),
    "Sportanlage Vor dem Schlesischen Tor": (["VfB Friedrichshain", "BSV Al-Dersimspor"], "Kreuzberg-Ost",
                                             "Vor dem Schlesischen Tor", 3, 10997),
    "Jahnsportpark": (["SV Empor Berlin", "VfB Einheit zu Pankow"], "Prenzlauer Berg", "Am Jahnsportpark", 24, 10437),
    "Sportplatz Grüngürtel": (["SG Blankenburg"], "Blankenburg", "Am Grüngürtel", 9, 13129),
    "Hans-Rosenthal-Sportanlage": (["Weißenseer FC", "BSV Heinersdorf"], "Weißensee", "Hans-Rosenthal-Weg", 3, 13088),
    "Sportanlage Sömmeringstraße": (["CFC Hertha 06"], "Charlottenburg", "Sömmeringstraße", 29, 10589),
    "Julius-Hirsch-Sportanlage": (["TuS Makkabi Berlin"], "Westend", "Am Eichkamp", 11, 14055),
    "Sportplatz Jungfernheide": (["Türkspor Berlin"], "Charlottenburg-Nord", "Jungfernheideweg", 8, 13627),
    "Mommsenstadion": (["SC Charlottenburg", "Berliner SC"], "Westend-Süd", "Am Mommsenstadion", 4, 14055),
    "Stadion Hakenfelde": (["FC Spandau 06", "SSC Teutonia"], "Hakenfelde", "Hakenfelder Sportweg", 10, 13587),
    "Sportplatz Askanierring": (["SC Staaken"], "Spandau", "Askanierring", 48, 13585),
    "Sportplatz Rohrdamm": (["FSV Spandauer Kickers"], "Siemensstadt", "Rohrdamm", 33, 13629),
    "Ernst-Reuter-Sportfeld": (["Hertha 03 Zehlendorf"], "Zehlendorf", "Ernst-Reuter-Weg", 40, 14169),
    "Preussenstadion": (["SC Lankwitz", "SFC Stern 1900"], "Lankwitz", "Preußenweg", 24, 12249),
    "Volksparkstadion Mariendorf": (["Blau-Weiß 90 Berlin", "1. Traber FC Mariendorf"], "Mariendorf",
                                    "Am Volkspark Mariendorf", 2, 12107),
    "Sportanlage Bosestraße": (["FC Stern Marienfelde", "Friedenauer TSC"], "Tempelhof", "Bosestraße", 21, 12103),
    "Sportplatz auf dem Tempelhofer Feld": (["FC Internationale Berlin", "VfL Schöneberg"], "Tempelhof-Nord",
                                            "Am Tempelhofer Feld", 7, 12101),
    "Stadion Neukölln": (["Tasmania Berlin", "DJK Schwarz-Weiss Neukölln"], "Neukölln", "Am Stadion Neukölln", 1, 12051),
    "Sportanlage Halemweg": (["Concordia Britz", "TSV Rudow"], "Britz", "Halemweg", 18, 12347),
    "Sportanlage Heckerdamm": (["Grün-Weiss Neukölln"], "Buckow", "Heckerdamm", 52, 12349),
    "Sportplatz am Ziegelhof": (["VSG Altglienicke", "Adlershofer BC"], "Adlershof", "Ziegelhof", 5, 12489),
    "Sportplatz Kühler Weg": (["Köpenicker SC", "SV Schmöckwitz-Eichwalde"], "Köpenick", "Kühler Weg", 12, 12557),
    "Sportanlage Paulsternstraße": (["SV Treptow 46", "FC Treptow"], "Plänterwald", "Paulsternstraße", 26, 12437),
    "Sportanlage Allee der Kosmonauten": (["Eintracht Mahlsdorf", "VfB Fortuna Biesdorf"], "Marzahn",
                                          "Allee der Kosmonauten", 131, 12681),
    "Sportanlage Kaskelstraße": (["SV Lichtenberg 47"], "Rummelsburg", "Kaskelstraße", 40, 10317),
    "Sportplatz Zachertstraße": (["SV Sparta Lichtenberg"], "Friedrichsfelde", "Zachertstraße", 54, 10315),
    "Sportanlage Saatwinkler Damm": (["Füchse Berlin Reinickendorf", "Wittenauer SC Concordia"], "Wittenau",
                                     "Saatwinkler Damm", 80, 13437),
    "Sportplatz an der Nonnendammallee": (["Frohnauer SC", "VfB Hermsdorf"], "Hermsdorf", "Nonnendammallee", 44, 13467),
    "Sportplatz an der Züllichauer Straße": (["Nordberliner SC"], "Waidmannslust", "Züllichauer Straße", 8, 13469),
}
vergeben = [v for a in STADIEN.values() for v in a[0]]
assert sorted(vergeben) == sorted(VEREIN_ID), "jeder Verein genau ein Heimstadion"
assert set(STADIEN) <= set(ANLAGE_ID)
for name, (vereine, *_r) in STADIEN.items():
    assert len({VEREIN_BEZIRK[v] for v in vereine}) == 1, name
FREI = sorted(set(ANLAGE_ID) - set(STADIEN))

# Ungefähre Mitte des Ortsteils (Breite, Länge)
ORTSTEIL = {
    "Moabit": (52.5300, 13.3420), "Hansaviertel": (52.5190, 13.3420), "Kreuzberg": (52.4970, 13.4030),
    "Kreuzberg-Ost": (52.5000, 13.4380), "Prenzlauer Berg": (52.5420, 13.4150), "Blankenburg": (52.5900, 13.4450),
    "Weißensee": (52.5530, 13.4610), "Charlottenburg": (52.5220, 13.3030), "Westend": (52.5030, 13.2590),
    "Westend-Süd": (52.4960, 13.2780), "Charlottenburg-Nord": (52.5330, 13.2950), "Hakenfelde": (52.5600, 13.2050),
    "Spandau": (52.5360, 13.2000), "Siemensstadt": (52.5390, 13.2650), "Zehlendorf": (52.4380, 13.2500),
    "Lankwitz": (52.4350, 13.3450), "Mariendorf": (52.4400, 13.3870), "Tempelhof": (52.4660, 13.3850),
    "Tempelhof-Nord": (52.4750, 13.4000), "Neukölln": (52.4720, 13.4400), "Britz": (52.4430, 13.4330),
    "Buckow": (52.4170, 13.4300), "Adlershof": (52.4370, 13.5450), "Köpenick": (52.4450, 13.5770),
    "Plänterwald": (52.4800, 13.4750), "Marzahn": (52.5450, 13.5640), "Rummelsburg": (52.4980, 13.4900),
    "Friedrichsfelde": (52.5060, 13.5170), "Wittenau": (52.5850, 13.3300), "Hermsdorf": (52.6230, 13.3080),
    "Waidmannslust": (52.6050, 13.3170),
}

# Projektion und Bezirksgrenzen wie in der App (daten/berlin_bezirke.json)
KARTE = json.loads((Path(__file__).with_name("berlin_bezirke.json")).read_text())
P = KARTE["projektion"]
WEST, NORD, KX, M = P["west"], P["nord"], P["kx"], P["massstab"]


def xy(lat, lon):
    return (lon - WEST) * KX * M, (NORD - lat) * M


def latlon(x, y):
    return NORD - y / M, WEST + x / (KX * M)


RINGE = {b["name"]: [[tuple(map(float, p)) for p in re.findall(r"([\d.]+),([\d.]+)", teil)]
                     for teil in re.findall(r"M[^Z]*Z", b["pfad"])] for b in KARTE["bezirke"]}


def drin(bezirk, x, y):
    n = 0
    for ring in RINGE[bezirk]:
        for i in range(len(ring)):
            (x1, y1), (x2, y2) = ring[i], ring[i - 1]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
                n += 1
    return n % 2 == 1


def abstand_rand(bezirk, x, y):
    best = 1e9
    for ring in RINGE[bezirk]:
        for i in range(len(ring)):
            (x1, y1), (x2, y2) = ring[i], ring[i - 1]
            dx, dy = x2 - x1, y2 - y1
            t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)))
            best = min(best, math.hypot(x - (x1 + t * dx), y - (y1 + t * dy)))
    return best


# Zufällige Koordinaten bis etwa 700 m um die Ortsteilmitte, im Bezirk, nicht am Rand, Abstand zu anderen Nadeln
gesetzt, KOORD = [], {}
for name, (vereine, ortsteil, *_r) in STADIEN.items():
    bezirk = VEREIN_BEZIRK[vereine[0]]
    mx, my = xy(*ORTSTEIL[ortsteil])
    for versuch in range(2000):
        r = 15 * math.sqrt(ZUFALL.random()) * (1 + versuch / 400)
        w = ZUFALL.random() * 2 * math.pi
        x, y = mx + r * math.cos(w), my + r * math.sin(w)
        if drin(bezirk, x, y) and abstand_rand(bezirk, x, y) >= 6 and all(math.hypot(x - a, y - b) >= 12 for a, b in gesetzt):
            break
    else:
        raise SystemExit(f"keine Lage für {name}")
    gesetzt.append((x, y))
    KOORD[name] = tuple(round(c, 6) for c in latlon(x, y))

# ---------------------------------------------------------------- 4. Heimplätze der Mannschaften
PLAETZE = {}
for pid, name, belag, flutlicht, aid in abfrage("SELECT platz_id, name, belag, flutlicht, sportanlage_id FROM platz"):
    PLAETZE.setdefault(aid, []).append((pid, name, belag, flutlicht))


def platz_rang(p):
    pid, name, belag, flutlicht = p
    art = 0 if name.startswith("Hauptplatz") else 1 if name.startswith(("Rasenplatz", "Kunstrasenplatz")) else \
        2 if name.startswith("Hartplatz") else 3
    return (art, not flutlicht, pid)


for aid in PLAETZE:
    PLAETZE[aid].sort(key=platz_rang)

MANNSCHAFTEN = abfrage("SELECT m.mannschaft_id, m.nummer, v.name FROM mannschaft m JOIN verein v USING (verein_id) "
                       "ORDER BY v.name, m.nummer")
HEIMSTADION = {}   # Verein -> Anlage
for name, (vereine, *_r) in STADIEN.items():
    for v in vereine:
        HEIMSTADION[v] = name
HEIMPLATZ = {}     # mannschaft_id -> platz_id
for mid, nummer, verein in MANNSCHAFTEN:
    anlage = HEIMSTADION[verein]
    plaetze = PLAETZE[ANLAGE_ID[anlage]]
    versatz = STADIEN[anlage][0].index(verein)
    HEIMPLATZ[mid] = plaetze[(nummer - 1 + versatz) % len(plaetze)][0]

# ---------------------------------------------------------------- 5. Termine und Spielorte
SONNTAGE_HIN = [dt.date(2026, 8, 16) + dt.timedelta(weeks=i) for i in range(13)]
SONNTAGE_RUECK = [d for d in (dt.date(2027, 2, 28) + dt.timedelta(weeks=i) for i in range(16))
                  if d not in (dt.date(2027, 3, 28), dt.date(2027, 5, 16))][:13]   # Ostern, Pfingsten frei
# Anstoß nach Spielklasse: (Tag relativ zum Sonntag, Stunde) in der Reihenfolge der Vorliebe
SLOTS = {1: [(0, 14), (-1, 14), (0, 12), (-1, 12), (0, 16), (-1, 16), (0, 10), (-1, 10)],
         2: [(0, 14), (0, 12), (-1, 14), (0, 16), (-1, 12), (-1, 16), (0, 10), (-1, 10)],
         4: [(0, 12), (0, 14), (0, 10), (-1, 14), (-1, 12), (0, 16), (-1, 16), (-1, 10)],
         7: [(0, 10), (0, 12), (-1, 14), (-1, 12), (0, 14), (-1, 10), (0, 16), (-1, 16)]}


def slots(ebene):
    return SLOTS[1 if ebene == 1 else 2 if ebene <= 3 else 4 if ebene <= 6 else 7]


SPIELE = abfrage("""
    SELECT s.spiel_id, s.anstoss_zeit, st.nummer, st.staffel_id, st.spieltag_id, k.ebene, s.heim_teilnahme_id,
           mh.mannschaft_id, vh.name, (SELECT count(*) FROM staffel_teilnahme t WHERE t.staffel_id = st.staffel_id)
    FROM spiel s JOIN spieltag st USING (spieltag_id) JOIN staffel sf USING (staffel_id)
    JOIN spielklasse k USING (spielklasse_id)
    JOIN staffel_teilnahme th ON th.teilnahme_id = s.heim_teilnahme_id
    JOIN mannschaft mh ON mh.mannschaft_id = th.mannschaft_id JOIN verein vh ON vh.verein_id = mh.verein_id
    ORDER BY s.spiel_id""")
nach_sonntag, RAHMEN = {}, {}
for spiel in SPIELE:
    sid, alt, nummer, staffel, spieltag_id, ebene, heim, mid, verein, n = spiel
    sonntag = SONNTAGE_HIN[nummer - 1] if nummer <= n - 1 else SONNTAGE_RUECK[nummer - n]
    RAHMEN[spieltag_id] = sonntag
    nach_sonntag.setdefault(sonntag, []).append(spiel)

belegt, NEU = set(), {}
for sonntag in sorted(nach_sonntag):
    for sid, alt, nummer, staffel, spieltag_id, ebene, heim, mid, verein, n in sorted(nach_sonntag[sonntag],
                                                                                    key=lambda s: (s[5], s[0])):
        anlage = ANLAGE_ID[HEIMSTADION[verein]]
        kandidaten = [HEIMPLATZ[mid]] + [p[0] for p in PLAETZE[anlage] if p[0] != HEIMPLATZ[mid]]
        for tag, stunde in slots(ebene):
            zeit = dt.datetime.combine(sonntag + dt.timedelta(days=tag), dt.time(stunde))
            frei = [p for p in kandidaten if (p, zeit) not in belegt]
            if frei:
                belegt.add((frei[0], zeit))
                NEU[sid] = (zeit, frei[0], alt)
                break
        else:
            raise SystemExit(f"kein freier Platz für Spiel {sid}")

# ---------------------------------------------------------------- 5b. Rote Karten mit Urteil
# Eine Rote Karte mit Urteil muss im letzten Spiel liegen, in dem der Spieler auf dem Bogen stand; sonst stünde er
# nach den neuen Terminen trotz Sperre in späteren Spielen. Mit Zustimmung des Teams wandert die Karte dann in dieses
# letzte Spiel (Urteil und Minute bleiben).
VERSCHIEBEN = []   # (spielereignis_id, altes Spiel, neues Spiel, neue spieltag_kader_id, Spieler)
for ereignis, spiel_alt, kader_id, spieler in abfrage("""
        SELECT e.spielereignis_id, e.spiel_id, sk.kader_id, p.vorname || ' ' || p.nachname
        FROM urteil u JOIN karte ka ON ka.spielereignis_id = u.spielereignis_id
        JOIN spielereignis e ON e.spielereignis_id = ka.spielereignis_id
        JOIN spieltag_kader sk ON sk.spieltag_kader_id = ka.spieltag_kader_id
        JOIN kader k ON k.kader_id = sk.kader_id JOIN person p ON p.person_id = k.person_id
        WHERE ka.art IN ('Rot', 'Gelb-Rot')"""):
    auf_bogen = abfrage("SELECT spiel_id, spieltag_kader_id FROM spieltag_kader WHERE kader_id = %s", kader_id)
    letztes, sk_neu = max(auf_bogen, key=lambda r: NEU[r[0]][0])
    if letztes != spiel_alt:
        VERSCHIEBEN.append((ereignis, spiel_alt, letztes, sk_neu, spieler))

# ---------------------------------------------------------------- 6. Schiedsrichter
fake = Faker("de_DE")
Faker.seed(2026)
ebenen = [1] * 30 + [2] * 22 + [3] * 22 + [4] * 16 + [5] * 16 + [6] * 14 + [7] * 15 + [8] * 15
ZUFALL.shuffle(ebenen)
NAECHSTE_PERSON = abfrage("SELECT max(person_id) FROM person")[0][0] + 1
SCHIRIS = []   # (person_id, vorname, nachname, geburtsdatum, ebene, verein_id, lizenz)
pid = NAECHSTE_PERSON
for i, (verein, vid) in enumerate(sorted(VEREIN_ID.items(), key=lambda kv: kv[1])):
    for j in range(3):
        weiblich = ZUFALL.random() < 0.1
        vorname = fake.first_name_female() if weiblich else fake.first_name_male()
        geburt = fake.date_of_birth(minimum_age=21, maximum_age=60)
        lizenz = ZUFALL.choice([dt.date(2027, 6, 30), dt.date(2027, 12, 31), dt.date(2028, 6, 30)])
        SCHIRIS.append((pid, vorname, fake.last_name(), geburt, ebenen[3 * i + j], vid, lizenz))
        pid += 1

VEREIN_DER_TEILNAHME = dict(abfrage("SELECT t.teilnahme_id, m.verein_id FROM staffel_teilnahme t "
                                    "JOIN mannschaft m USING (mannschaft_id)"))
GESPIELT = abfrage("""SELECT s.spiel_id, s.heim_teilnahme_id, s.gast_teilnahme_id, k.ebene
                      FROM spiel s JOIN spieltag st USING (spieltag_id) JOIN staffel sf USING (staffel_id)
                      JOIN spielklasse k USING (spielklasse_id)
                      WHERE EXISTS (SELECT 1 FROM aufstellung_freigabe f WHERE f.spiel_id = s.spiel_id)""")
einsaetze = {s[0]: 0 for s in SCHIRIS}
am_tag = {}
EINTEILUNG = []   # (spiel_id, person_id, rolle, bestaetigt_am)
for spiel_id, heim, gast, ebene in sorted(GESPIELT, key=lambda g: (NEU[g[0]][0], g[3], g[0])):
    zeit = NEU[spiel_id][0]
    tag = zeit.date()
    besetzt = am_tag.setdefault(tag, set())
    vereine = {VEREIN_DER_TEILNAHME[heim], VEREIN_DER_TEILNAHME[gast]}
    rollen = ["Schiedsrichter", "Assistent 1", "Assistent 2"] if ebene <= 3 else ["Schiedsrichter"]
    for rolle in rollen:
        passend = [s for s in SCHIRIS if s[4] <= ebene and s[5] not in vereine and s[0] not in besetzt]
        if not passend:
            raise SystemExit(f"kein Schiedsrichter frei für Spiel {spiel_id} ({rolle})")
        # Wenig Einsätze zuerst; Schiedsrichter passend zur Spielklasse, Assistenten gern eine Stufe darunter
        ziel = ebene if rolle == "Schiedsrichter" else ebene + 1
        wahl = min(passend, key=lambda s: (einsaetze[s[0]], abs(ziel - s[4]), s[0]))
        besetzt.add(wahl[0])
        einsaetze[wahl[0]] += 1
        EINTEILUNG.append((spiel_id, wahl[0], rolle))

# ---------------------------------------------------------------- SQL ausgeben
aus = []
w = aus.append
w("""-- =====================================================================
--  ZLMV – Testdaten ergänzen: Bezirke der Vereine, Heimstadien mit Adresse,
--  Spieltermine je Wochenende, Heimspiele im Heimstadion, Schiedsrichter
--
--  Erzeugt mit daten/testdaten_ergaenzen.py aus dem Stand nach dem Laden von
--  TestDataGenerator/testdaten_insert.sql. Spieler, Kader, Aufstellungen,
--  Tore und Karten bleiben unverändert. Geändert werden:
--   - verein.bezirk_id: der Bezirk, in dem der Verein wirklich spielt
--   - sportanlage: Bezirk, Adresse und Koordinaten der 32 Heimstadien
--     (8 Anlagen bleiben unverändert und frei für Verlegungen)
--   - mannschaft.heimplatz_id: ein Platz im Stadion des Vereins
--   - spieltag.rahmentermin, spiel.anstoss_zeit und spiel.platz_id:
--     ein Wochenende je Spieltag, Heimspiele im Heimstadion
--   - aufstellung_freigabe.freigegeben_am und spiel.bericht_freigegeben_am
--     wandern um denselben Abstand wie der Anstoß
--   - eine Rote Karte mit Urteil (Enrico Etzler) wandert ins letzte
--     Hinrundenspiel ihres Spielers, damit er nach den neuen Terminen nicht
--     trotz Sperre im Kader steht (mit Zustimmung des Teams)
--  Neu: 150 Schiedsrichter (3 je Verein) und ihre Einteilung in den
--  gespielten Spielen der Hinrunde.
--
--  Das Skript prüft zuerst, dass die Spiele noch dem Ausgangsstand
--  entsprechen, und am Ende, dass alle Regeln eingehalten sind. Es läuft in
--  einer Transaktion; bricht es ab, ändert sich nichts.
-- =====================================================================

BEGIN;
""")
w(f"""DO $$
BEGIN
    IF (SELECT md5(string_agg(z::text, '|' ORDER BY z.spiel_id)) FROM spiel z) <> '{FINGERABDRUCK_SPIEL}' THEN
        RAISE EXCEPTION 'Die Spiele entsprechen nicht dem Ausgangsstand; Skript nicht ausgeführt';
    END IF;
    IF EXISTS (SELECT 1 FROM schiedsrichter) OR (SELECT max(person_id) FROM person) <> {NAECHSTE_PERSON - 1} THEN
        RAISE EXCEPTION 'Es gibt schon Schiedsrichter oder neue Personen; Skript nicht ausgeführt';
    END IF;
END $$;
""")

w("-- 1. Vereine im Bezirk, in dem sie spielen")
w("UPDATE verein v SET bezirk_id = x.bezirk_id FROM (VALUES")
w(",\n".join(f"    ({VEREIN_ID[v]}, {BEZIRK_ID[b]})" for v, b in sorted(VEREIN_BEZIRK.items(), key=lambda kv: VEREIN_ID[kv[0]])))
w(") AS x(verein_id, bezirk_id) WHERE v.verein_id = x.verein_id;\n")

w("-- 2. Heimstadien: Bezirk der Vereine, ausgedachte Adresse, Koordinaten im Bezirk")
w('UPDATE sportanlage a SET bezirk_id = x.bezirk_id, "straße" = x.strasse, hausnummer = x.nr, plz = x.plz,')
w("       breitengrad = x.lat, laengengrad = x.lon FROM (VALUES")
zeilen = []
for name, (vereine, ortsteil, strasse, nr, plz) in sorted(STADIEN.items(), key=lambda kv: ANLAGE_ID[kv[0]]):
    lat, lon = KOORD[name]
    zeilen.append(f"    ({ANLAGE_ID[name]}, {BEZIRK_ID[VEREIN_BEZIRK[vereine[0]]]}, {q(strasse)}, {nr}, {plz}, "
                  f"{lat:.6f}, {lon:.6f})   -- {name}: {', '.join(vereine)}")
for i, z in enumerate(zeilen):
    wert, kommentar = z.split("   --")
    w(wert + ("," if i < len(zeilen) - 1 else "") + "   --" + kommentar)
w(") AS x(sportanlage_id, bezirk_id, strasse, nr, plz, lat, lon) WHERE a.sportanlage_id = x.sportanlage_id;")
w(f"-- Frei für Verlegungen, unverändert: {', '.join(FREI)}\n")

w("-- 3. Heimplatz jeder Mannschaft im Stadion ihres Vereins")
w("UPDATE mannschaft m SET heimplatz_id = x.platz_id FROM (VALUES")
werte = [f"({mid},{pid_})" for mid, pid_ in sorted(HEIMPLATZ.items())]
w(",\n".join("    " + ",".join(werte[i:i + 12]) for i in range(0, len(werte), 12)))
w(") AS x(mannschaft_id, platz_id) WHERE m.mannschaft_id = x.mannschaft_id;\n")

# Rahmentermin als Formel; Kontrolle, dass sie genau die Termine oben ergibt
RUNDEN = dict(abfrage("SELECT staffel_id, count(*) - 1 FROM staffel_teilnahme GROUP BY staffel_id"))
for spieltag_id, nummer, staffel in abfrage("SELECT spieltag_id, nummer, staffel_id FROM spieltag"):
    r = RUNDEN[staffel]
    soll = RAHMEN.get(spieltag_id)
    formel = (SONNTAGE_HIN[nummer - 1] if nummer <= r else SONNTAGE_RUECK[nummer - r - 1]) if nummer <= 2 * r else None
    assert soll == formel, (spieltag_id, soll, formel)
w("-- 4. Rahmentermin (Sonntag) je Spieltag: Hinrunde wöchentlich ab 16.08.2026, Rückrunde ab 28.02.2027,")
w("--    Ostern und Pfingsten spielfrei. Spieltage ohne Spiele bleiben ohne Termin.")
w("UPDATE spieltag s SET rahmentermin = CASE WHEN s.nummer <= x.runden THEN DATE '2026-08-16' + 7 * (s.nummer - 1)")
w("       ELSE (ARRAY[" + ", ".join(f"DATE '{d}'" for d in SONNTAGE_RUECK[:7]) + ",")
w("                   " + ", ".join(f"DATE '{d}'" for d in SONNTAGE_RUECK[7:]) + "])[s.nummer - x.runden] END")
w("FROM (SELECT staffel_id, count(*) - 1 AS runden FROM staffel_teilnahme GROUP BY staffel_id) x")
w("WHERE x.staffel_id = s.staffel_id AND s.nummer <= 2 * x.runden;\n")

# Anstoß und Platz als Code mit drei Zeichen je Spiel, in der Reihenfolge der spiel_id
SLOT_CODE = {(0, 10): "a", (0, 12): "b", (0, 14): "c", (0, 16): "d", (-1, 10): "e", (-1, 12): "f", (-1, 14): "g", (-1, 16): "h"}
assert [s_[0] for s_ in SPIELE] == list(range(1, len(SPIELE) + 1)), "spiel_id lückenlos ab 1"
assert max(p for z, p, a in NEU.values()) < 100
code = "".join(SLOT_CODE[((NEU[s_[0]][0].date() - RAHMEN[s_[4]]).days, NEU[s_[0]][0].hour)] + f"{NEU[s_[0]][1]:02d}"
               for s_ in SPIELE)
w("""-- 5. Anstoß und Platz jedes Spiels. Der Code hat drei Zeichen je Spiel, in der Reihenfolge der spiel_id:
--    ein Buchstabe für den Anstoß (a, b, c, d = Sonntag des Spieltags um 10, 12, 14, 16 Uhr; e, f, g, h = Samstag
--    davor zu denselben Zeiten) und zwei Ziffern für platz_id. Erst alle Spiele weit in die Zukunft schieben, damit
--    beim Umsetzen kein Zwischenstand mit dem Exclusion Constraint excl_kein_doppel_platz kollidiert.
CREATE TEMP TABLE t_versatz ON COMMIT DROP AS
WITH code AS (SELECT""")
w("\n".join("    '" + code[i:i + 120] + "'" for i in range(0, len(code), 120)) + " AS s),")
w("""neu AS (SELECT i AS spiel_id, substr(c.s, 3 * i - 2, 1) AS slot, substr(c.s, 3 * i - 1, 2)::int AS platz_id
        FROM code c, generate_series(1, length(c.s) / 3) AS i)
SELECT n.spiel_id, n.platz_id, t.anstoss, t.anstoss - s.anstoss_zeit AS versatz
FROM neu n JOIN spiel s USING (spiel_id) JOIN spieltag st USING (spieltag_id)
CROSS JOIN LATERAL (SELECT st.rahmentermin - CASE WHEN n.slot < 'e' THEN 0 ELSE 1 END
                           + make_interval(hours => 10 + 2 * ((ascii(n.slot) - 97) % 4)) AS anstoss) t;
DO $$
BEGIN
    IF (SELECT count(*) FROM t_versatz WHERE anstoss IS NOT NULL) <> (SELECT count(*) FROM spiel) THEN
        RAISE EXCEPTION 'Neue Termine passen nicht zu den Spielen';
    END IF;
END $$;

UPDATE spiel SET anstoss_zeit = anstoss_zeit + interval '100 years';
UPDATE spiel s SET anstoss_zeit = v.anstoss, platz_id = v.platz_id,
                   bericht_freigegeben_am = s.bericht_freigegeben_am + v.versatz
FROM t_versatz v WHERE s.spiel_id = v.spiel_id;
UPDATE aufstellung_freigabe f SET freigegeben_am = f.freigegeben_am + v.versatz
FROM t_versatz v WHERE v.spiel_id = f.spiel_id;
""")

if VERSCHIEBEN:
    w("-- 5b. Rote Karte mit Urteil ins letzte Spiel des Spielers vor der Sperre (Urteil und Minute bleiben)")
for ereignis, alt, neu, sk_neu, spieler in VERSCHIEBEN:
    w(f"--     {spieler}: Spiel {alt} ({NEU[alt][0]:%d.%m.%Y}) -> Spiel {neu} ({NEU[neu][0]:%d.%m.%Y})")
    w(f"UPDATE spielereignis SET spiel_id = {neu} WHERE spielereignis_id = {ereignis} AND spiel_id = {alt};")
    w(f"UPDATE karte SET spieltag_kader_id = {sk_neu} WHERE spielereignis_id = {ereignis};")
if VERSCHIEBEN:
    w("")

w("-- 6. Schiedsrichter: 3 je Verein (Stammverein), jede und jeder kann leiten oder assistieren")
w("CREATE TEMP TABLE t_schiri (person_id int, vorname text, nachname text, geburtsdatum date, ebene smallint,")
w("                           verein_id int, lizenz date) ON COMMIT DROP;")
w("INSERT INTO t_schiri VALUES")
w(",\n".join(f"    ({s[0]},{q(s[1])},{q(s[2])},'{s[3]}',{s[4]},{s[5]},'{s[6]}')" for s in SCHIRIS) + ";")
w("INSERT INTO person (person_id, vorname, nachname, geburtsdatum)")
w("SELECT person_id, vorname, nachname, geburtsdatum FROM t_schiri ORDER BY person_id;")
w("INSERT INTO schiedsrichter (person_id, hoechste_ebene, stammverein_id, aktiv, lizenz_gueltig_bis)")
w("SELECT person_id, ebene, verein_id, true, lizenz FROM t_schiri ORDER BY person_id;")
w("SELECT setval(pg_get_serial_sequence('person', 'person_id'), (SELECT max(person_id) FROM person));\n")
je_spiel = {}
for spiel_id, person, rolle in EINTEILUNG:
    je_spiel.setdefault(spiel_id, []).append(person - (NAECHSTE_PERSON - 1))
code = "".join("".join(f"{n:03d}" for n in (je_spiel[g] + [0, 0])[:3]) for g in sorted(je_spiel))
assert sorted(je_spiel) == sorted(g[0] for g in GESPIELT)
w(f"""-- Einteilung für die gespielten Spiele. Der Code hat neun Ziffern je gespieltem Spiel (Reihenfolge der
-- spiel_id): Schiedsrichter, Assistent 1, Assistent 2 als Nummer 1 bis 150 (person_id - {NAECHSTE_PERSON - 1});
-- 000 heißt nicht besetzt, unterhalb der Landesliga gibt es keine Assistenten. Bestätigt haben sie 2 bis 6 Tage
-- vor dem Spiel am Abend. Der Trigger pruefe_schiedsrichter prüft jede Zeile.
INSERT INTO spiel_schiedsrichter (spiel_id, person_id, rolle, bestaetigt_am)
WITH code AS (SELECT""")
w("\n".join("    '" + code[i:i + 117] + "'" for i in range(0, len(code), 117)) + " AS s),")
w(f"""gespielt AS (SELECT s.spiel_id, s.anstoss_zeit, row_number() OVER (ORDER BY s.spiel_id)::int AS k FROM spiel s
             WHERE EXISTS (SELECT 1 FROM aufstellung_freigabe f WHERE f.spiel_id = s.spiel_id))
SELECT g.spiel_id, {NAECHSTE_PERSON - 1} + x.nr, (ARRAY['Schiedsrichter', 'Assistent 1', 'Assistent 2'])[r],
       g.anstoss_zeit::date - (2 + (g.spiel_id + x.nr) % 5) + make_interval(hours => 17 + (7 * g.spiel_id + x.nr) % 5)
FROM gespielt g CROSS JOIN code c CROSS JOIN generate_series(1, 3) AS r
CROSS JOIN LATERAL (SELECT substr(c.s, 9 * (g.k - 1) + 3 * r - 2, 3)::int AS nr) x
WHERE x.nr > 0;
""")

w("""-- 7. Kontrolle: bricht ab, wenn eine Regel verletzt ist
DO $$
DECLARE
    v_fehler text;
BEGIN
    SELECT string_agg(nr || ': ' || pruefung, '; ') INTO v_fehler FROM v_datenpruefung WHERE verstoesse > 0;
    IF v_fehler IS NOT NULL THEN
        RAISE EXCEPTION 'Datenprüfung meldet Verstöße: %', v_fehler;
    END IF;
    IF EXISTS (SELECT 1 FROM (SELECT heim_teilnahme_id AS t, anstoss_zeit::date AS d FROM spiel
                              UNION ALL SELECT gast_teilnahme_id, anstoss_zeit::date FROM spiel) x
               GROUP BY t, d HAVING count(*) > 1) THEN
        RAISE EXCEPTION 'Eine Mannschaft spielt zweimal am selben Tag';
    END IF;
    IF EXISTS (SELECT 1 FROM (SELECT st.staffel_id, st.nummer, max(s.anstoss_zeit) AS bis,
                                     lead(min(s.anstoss_zeit)) OVER (PARTITION BY st.staffel_id ORDER BY st.nummer) AS danach
                              FROM spiel s JOIN spieltag st USING (spieltag_id) GROUP BY st.staffel_id, st.nummer) x
               WHERE x.danach <= x.bis) THEN
        RAISE EXCEPTION 'Spieltage liegen nicht in zeitlicher Reihenfolge';
    END IF;
    IF EXISTS (SELECT 1 FROM spiel s JOIN staffel_teilnahme t ON t.teilnahme_id = s.heim_teilnahme_id
               JOIN mannschaft m ON m.mannschaft_id = t.mannschaft_id
               JOIN platz hp ON hp.platz_id = m.heimplatz_id JOIN platz sp ON sp.platz_id = s.platz_id
               WHERE hp.sportanlage_id <> sp.sportanlage_id) THEN
        RAISE EXCEPTION 'Ein Heimspiel liegt nicht im Stadion des Heimvereins';
    END IF;
    IF EXISTS (SELECT 1 FROM aufstellung_freigabe f JOIN spiel s USING (spiel_id) WHERE f.freigegeben_am >= s.anstoss_zeit) THEN
        RAISE EXCEPTION 'Eine Freigabe liegt nicht vor dem Anstoß';
    END IF;
    IF EXISTS (SELECT 1 FROM spiel s WHERE EXISTS (SELECT 1 FROM aufstellung_freigabe f WHERE f.spiel_id = s.spiel_id)
               AND NOT EXISTS (SELECT 1 FROM spiel_schiedsrichter x WHERE x.spiel_id = s.spiel_id AND x.rolle = 'Schiedsrichter')) THEN
        RAISE EXCEPTION 'Ein gespieltes Spiel hat keinen Schiedsrichter';
    END IF;
END $$;

COMMIT;
""")
print("\n".join(aus))
print(f"-- {len(STADIEN)} Heimstadien, {len(FREI)} frei, {len(NEU)} Spiele, {len(SCHIRIS)} Schiedsrichter, "
      f"{len(EINTEILUNG)} Einteilungen; Einsätze je Schiedsrichter {min(einsaetze.values())} bis "
      f"{max(einsaetze.values())}", file=sys.stderr)
