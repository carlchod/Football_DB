import pandas as pd
from faker import Faker
import random
import itertools
from datetime import datetime, timedelta

fake = Faker('de_DE')
random.seed(42)
Faker.seed(42)

def esc(val):
    if pd.isna(val) or val is None:
        return "NULL"
    if isinstance(val, str):
        return "'" + val.replace("'", "''") + "'"
    if isinstance(val, bool):
        return "true" if val else "false"
    return str(val)

# 1. Daten laden
try:
    df_vereine = pd.read_csv('TestDataGenerator/testdaten/vereine.csv')
    df_anlagen = pd.read_csv('TestDataGenerator/testdaten/sportanlagen.csv')
    df_plaetze = pd.read_csv('TestDataGenerator/testdaten/plaetze.csv')
except FileNotFoundError:
        print("CSV-Dateien nicht gefunden.")
        exit(1)

output_file = "testdaten_insert.sql"
with open(output_file, "w", encoding="utf-8") as f:
    f.write("-- ZLMV BERLIN TESTDATEN\n")
    f.write("BEGIN;\n\n")

    # --- 0. STAMMDATEN ---
    print("Generiere Stammdaten (Bezirke, Ligen, etc.)...")
    bezirke = ["Mitte", "Friedrichshain-Kreuzberg", "Pankow", "Charlottenburg-Wilmersdorf", "Spandau", "Steglitz-Zehlendorf", "Tempelhof-Schöneberg", "Neukölln", "Treptow-Köpenick", "Marzahn-Hellersdorf", "Lichtenberg", "Reinickendorf"]
    for i, b in enumerate(bezirke, 1):
        f.write(f"INSERT INTO bezirk (bezirk_id, name) VALUES ({i}, {esc(b)});\n")
        
    f.write("INSERT INTO saison (saison_id, bezeichnung, beginn, ende) VALUES (1, '2026/2027', '2026-07-01', '2027-06-30');\n")
    
    f.write("INSERT INTO strafenkatalog (strafe_id, vergehen, standard_sperre_spiele, geldstrafe_eur) VALUES (1, 'Notbremse', 1, 50.00);\n")
    f.write("INSERT INTO strafenkatalog (strafe_id, vergehen, standard_sperre_spiele, geldstrafe_eur) VALUES (2, 'Grobes Foulspiel', 3, 100.00);\n")
    f.write("INSERT INTO strafenkatalog (strafe_id, vergehen, standard_sperre_spiele, geldstrafe_eur) VALUES (3, 'Beleidigung', 4, 150.00);\n")
    f.write("INSERT INTO strafenkatalog (strafe_id, vergehen, standard_sperre_spiele, geldstrafe_eur) VALUES (4, 'Tätlichkeit', 6, 300.00);\n")
    
    staffeln = ["Berlin-Liga", "Landesliga 1", "Landesliga 2", "Bezirksliga 1", "Bezirksliga 2", "Bezirksliga 3", "Kreisliga A 1", "Kreisliga A 2"]
    for i, s in enumerate(staffeln, 1):
        f.write(f"INSERT INTO spielklasse (spielklasse_id, name, ebene, altersklasse) VALUES ({i}, {esc(s)}, {i}, 'Herren');\n")
        f.write(f"INSERT INTO staffel (staffel_id, nummer, spielklasse_id, saison_id, aufsteiger, absteiger) VALUES ({i}, 1, {i}, 1, 2, 3);\n")
        
    st_id = 1
    for staffel_id in range(1, 9):
        for st_num in range(1, 31):
            f.write(f"INSERT INTO spieltag (spieltag_id, nummer, staffel_id) VALUES ({st_id}, {st_num}, {staffel_id});\n")
            st_id += 1

    # --- 1. SPORTANLAGEN & PLÄTZE ---
    print("Generiere Sportanlagen & Plätze...")
    aid, pid = 1, 1
    platz_ids = []
    for _, row in df_anlagen.iterrows():
        f.write(f"INSERT INTO sportanlage (sportanlage_id, name, bezirk_id) VALUES ({aid}, {esc(row['Name'])}, {random.randint(1,12)});\n")
        for _ in range(random.randint(1, 3)):
            p_row = df_plaetze.sample(1).iloc[0]
            belag = "Kunstrasen" if "Kunst" in p_row['Platzname'] else "Rasen"
            f.write(f"INSERT INTO platz (platz_id, name, belag, sportanlage_id, flutlicht) VALUES ({pid}, {esc(p_row['Platzname'])}, {esc(belag)}, {aid}, {esc(random.choice([True, False]))});\n")
            platz_ids.append(pid)
            pid += 1
        aid += 1
        
    # --- 2. VEREINE & MANNSCHAFTEN ---
    print("Generiere exakt 102 Mannschaften für die 8 Ligen...")
    verein_ids = []
    vid = 1
    for _, row in df_vereine.iterrows():
        f.write(f"INSERT INTO verein (verein_id, name, gruendungsjahr, bezirk_id, vereinsfarben) VALUES ({vid}, {esc(row['Name'])}, {row['Gruendungsjahr']}, {random.randint(1,12)}, {esc(row['Farben'])});\n")
        verein_ids.append(vid)
        vid += 1
        
    teams_per_staffel = {
        1: 14, 2: 14, 3: 12, 4: 14, 5: 12, 6: 10, 7: 14, 8: 12
    }
    
    verein_cycle = itertools.cycle(verein_ids)
    team_counter_per_verein = {}
    
    mid, tid = 1, 1
    teilnahme_kader_map = {}
    staffel_teams = {i: [] for i in range(1, 9)}
    
    for staffel_id, count in teams_per_staffel.items():
        for _ in range(count):
            v_id = next(verein_cycle)
            team_counter_per_verein[v_id] = team_counter_per_verein.get(v_id, 0) + 1
            num = team_counter_per_verein[v_id]
            
            hpid = random.choice(platz_ids)
            f.write(f"INSERT INTO mannschaft (mannschaft_id, nummer, verein_id, heimplatz_id) VALUES ({mid}, {num}, {v_id}, {hpid});\n")
            f.write(f"INSERT INTO staffel_teilnahme (teilnahme_id, punkteabzug, staffel_id, mannschaft_id) VALUES ({tid}, 0, {staffel_id}, {mid});\n")
            
            staffel_teams[staffel_id].append(tid)
            teilnahme_kader_map[tid] = {'verein_id': v_id, 'kader_ids': []}
            
            mid += 1
            tid += 1
            
    # --- 3. PERSONEN & KADER ---
    print("Generiere über 2.000 Spieler & Kader...")
    person_id, kader_id, pass_id = 1, 1, 1
    aktuelle_passnummer = 100000 
    
    for t_id, t_data in teilnahme_kader_map.items():
        v_id = t_data['verein_id']
        for nr in range(1, 21):
            geb = fake.date_of_birth(minimum_age=18, maximum_age=35).strftime("%Y-%m-%d")
            f.write(f"INSERT INTO person (person_id, vorname, nachname, geburtsdatum) VALUES ({person_id}, {esc(fake.first_name_male())}, {esc(fake.last_name())}, {esc(geb)});\n")
            pos = random.choice(['Tor', 'Abwehr', 'Abwehr', 'Mittelfeld', 'Mittelfeld', 'Sturm'])
            f.write(f"INSERT INTO spieler (person_id, position) VALUES ({person_id}, {esc(pos)});\n")
            
            pass_nr = str(aktuelle_passnummer)
            f.write(f"INSERT INTO spielerpass (pass_id, gueltig_ab, gueltig_bis, person_id, verein_id, passnummer, spielberechtigt_ab) VALUES ({pass_id}, '2025-07-01', '2028-06-30', {person_id}, {v_id}, {esc(pass_nr)}, '2025-07-01');\n")
            aktuelle_passnummer += 1
            
            f.write(f"INSERT INTO kader (kader_id, rueckennummer, teilnahme_id, person_id) VALUES ({kader_id}, {nr}, {t_id}, {person_id});\n")
            t_data['kader_ids'].append(kader_id)
            
            person_id += 1
            pass_id += 1
            kader_id += 1
            
    # --- 4. SPIELE & EREIGNISSE ---
    print("Plane exakt berechnete Hin- und Rückrunde für jede Liga...")
    spiel_id, sk_id, ereignis_id = 1, 1, 1
    
    # NEU: Das Gedächtnis speichert nun die echten datetime Objekte pro Platz
    belegte_plaetze = {} 
    
    for staffel_id, teams in staffel_teams.items():
        n = len(teams)
        
        # Round-Robin-Algorithmus
        for round_idx in range(n - 1):
            st_num_hin = round_idx + 1
            st_id_hin = (staffel_id - 1) * 30 + st_num_hin
            
            st_num_rueck = round_idx + 1 + (n - 1)
            st_id_rueck = (staffel_id - 1) * 30 + st_num_rueck
            
            for i in range(n // 2):
                heim_tid = teams[i]
                gast_tid = teams[n - 1 - i]
                
                # -------------------------------------------------------------
                # HINRUNDE (Gespielt)
                # -------------------------------------------------------------
                while True:
                    anstoss_raw = fake.date_time_between(start_date=datetime(2026, 8, 1), end_date=datetime(2026, 11, 30))
                    anstoss_hin = anstoss_raw.replace(hour=random.choice([10, 12, 14, 15, 16]), minute=0, second=0)
                    p_id_hin = random.choice(platz_ids)
                    
                    # NEU: Prüfen, ob im Umkreis von 2 Stunden (7200 Sekunden) auf dem Platz schon gespielt wird
                    overlap = False
                    if p_id_hin in belegte_plaetze:
                        for existing_time in belegte_plaetze[p_id_hin]:
                            if abs((anstoss_hin - existing_time).total_seconds()) < 7200:
                                overlap = True
                                break
                    
                    if not overlap:
                        if p_id_hin not in belegte_plaetze:
                            belegte_plaetze[p_id_hin] = []
                        belegte_plaetze[p_id_hin].append(anstoss_hin)
                        anstoss_hin_str = anstoss_hin.strftime("%Y-%m-%d %H:%M:%S")
                        break
                
                freigabe_aufstellung = (anstoss_hin - timedelta(minutes=45)).strftime("%Y-%m-%d %H:%M:00")
                freigabe_bericht = (anstoss_hin + timedelta(hours=2, minutes=random.randint(5, 30))).strftime("%Y-%m-%d %H:%M:00")
                tore_heim, tore_gast = random.randint(0, 4), random.randint(0, 3)
                
                f.write(f"INSERT INTO spiel (spiel_id, anstoss_zeit, heim_teilnahme_id, gast_teilnahme_id, platz_id, spieltag_id, status, wertung_heim, wertung_gast, zuschauer, bericht_freigegeben_am) VALUES ({spiel_id}, {esc(anstoss_hin_str)}, {heim_tid}, {gast_tid}, {p_id_hin}, {st_id_hin}, 'geplant', {tore_heim}, {tore_gast}, {random.randint(20, 300)}, {esc(freigabe_bericht)});\n")
                
                heim_spieler = random.sample(teilnahme_kader_map[heim_tid]['kader_ids'], 15)
                heim_sk_ids = []
                for idx, k_id in enumerate(heim_spieler):
                    startelf, kapitaen = idx < 11, idx == 0
                    f.write(f"INSERT INTO spieltag_kader (spieltag_kader_id, startelf, spiel_id, kader_id, kapitaen) VALUES ({sk_id}, {esc(startelf)}, {spiel_id}, {k_id}, {esc(kapitaen)});\n")
                    if startelf: heim_sk_ids.append(sk_id)
                    sk_id += 1
                    
                gast_spieler = random.sample(teilnahme_kader_map[gast_tid]['kader_ids'], 15)
                gast_sk_ids = []
                for idx, k_id in enumerate(gast_spieler):
                    startelf, kapitaen = idx < 11, idx == 0
                    f.write(f"INSERT INTO spieltag_kader (spieltag_kader_id, startelf, spiel_id, kader_id, kapitaen) VALUES ({sk_id}, {esc(startelf)}, {spiel_id}, {k_id}, {esc(kapitaen)});\n")
                    if startelf: gast_sk_ids.append(sk_id)
                    sk_id += 1

                f.write(f"INSERT INTO aufstellung_freigabe (spiel_id, teilnahme_id, freigegeben_am, freigegeben_durch) VALUES ({spiel_id}, {heim_tid}, {esc(freigabe_aufstellung)}, 'verein');\n")
                f.write(f"INSERT INTO aufstellung_freigabe (spiel_id, teilnahme_id, freigegeben_am, freigegeben_durch) VALUES ({spiel_id}, {gast_tid}, {esc(freigabe_aufstellung)}, 'verein');\n")
                
                for _ in range(tore_heim):
                    f.write(f"INSERT INTO spielereignis (spielereignis_id, minute, spiel_id) VALUES ({ereignis_id}, {random.randint(1, 90)}, {spiel_id});\n")
                    f.write(f"INSERT INTO tor (spielereignis_id, spieltag_kader_id, art) VALUES ({ereignis_id}, {random.choice(heim_sk_ids)}, 'Feldtor');\n")
                    ereignis_id += 1
                    
                for _ in range(tore_gast):
                    f.write(f"INSERT INTO spielereignis (spielereignis_id, minute, spiel_id) VALUES ({ereignis_id}, {random.randint(1, 90)}, {spiel_id});\n")
                    f.write(f"INSERT INTO tor (spielereignis_id, spieltag_kader_id, art) VALUES ({ereignis_id}, {random.choice(gast_sk_ids)}, 'Feldtor');\n")
                    ereignis_id += 1
                    
                if random.random() > 0.6:
                    f.write(f"INSERT INTO spielereignis (spielereignis_id, minute, spiel_id) VALUES ({ereignis_id}, {random.randint(1, 90)}, {spiel_id});\n")
                    f.write(f"INSERT INTO karte (spielereignis_id, art, spieltag_kader_id) VALUES ({ereignis_id}, 'Gelb', {random.choice(heim_sk_ids + gast_sk_ids)});\n")
                    ereignis_id += 1
                    
                spiel_id += 1
                
                # -------------------------------------------------------------
                # RÜCKRUNDE (Geplant in der Zukunft)
                # -------------------------------------------------------------
                while True:
                    anstoss_raw = fake.date_time_between(start_date=datetime(2027, 2, 1), end_date=datetime(2027, 5, 30))
                    anstoss_rueck = anstoss_raw.replace(hour=random.choice([10, 12, 14, 15, 16]), minute=0, second=0)
                    p_id_rueck = random.choice(platz_ids)
                    
                    # Gleiche Prüfung für die Rückrunde
                    overlap = False
                    if p_id_rueck in belegte_plaetze:
                        for existing_time in belegte_plaetze[p_id_rueck]:
                            if abs((anstoss_rueck - existing_time).total_seconds()) < 7200:
                                overlap = True
                                break
                    
                    if not overlap:
                        if p_id_rueck not in belegte_plaetze:
                            belegte_plaetze[p_id_rueck] = []
                        belegte_plaetze[p_id_rueck].append(anstoss_rueck)
                        anstoss_rueck_str = anstoss_rueck.strftime("%Y-%m-%d %H:%M:%S")
                        break
                
                f.write(f"INSERT INTO spiel (spiel_id, anstoss_zeit, heim_teilnahme_id, gast_teilnahme_id, platz_id, spieltag_id, status, wertung_heim, wertung_gast, zuschauer, bericht_freigegeben_am) VALUES ({spiel_id}, {esc(anstoss_rueck_str)}, {gast_tid}, {heim_tid}, {p_id_rueck}, {st_id_rueck}, 'geplant', NULL, NULL, NULL, NULL);\n")
                
                spiel_id += 1

            # Rotiere Mannschaften für den Round-Robin Algorithmus
            teams = [teams[0]] + [teams[-1]] + teams[1:-1]
            
    f.write("\n-- Auto-Increment (Sequences) aktualisieren\n")
    tables_cols = [('bezirk', 'bezirk_id'), ('saison', 'saison_id'), ('spielklasse', 'spielklasse_id'), ('staffel', 'staffel_id'), ('strafenkatalog', 'strafe_id'), ('spieltag', 'spieltag_id'), ('sportanlage', 'sportanlage_id'), ('platz', 'platz_id'), ('verein', 'verein_id'), ('mannschaft', 'mannschaft_id'), ('staffel_teilnahme', 'teilnahme_id'), ('person', 'person_id'), ('spielerpass', 'pass_id'), ('kader', 'kader_id'), ('spiel', 'spiel_id'), ('spieltag_kader', 'spieltag_kader_id'), ('spielereignis', 'spielereignis_id')]
    for table, col in tables_cols:
        f.write(f"SELECT setval(pg_get_serial_sequence('{table}', '{col}'), coalesce(max({col}), 1)) FROM {table};\n")
        
    f.write("\nCOMMIT;\n")
    
print("Fertig! Die Datei 'testdaten_insert.sql' wurde erstellt.")