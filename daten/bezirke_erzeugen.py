"""Erzeugt daten/berlin_bezirke.json (SVG-Pfade der zwölf Bezirke) aus einer GeoJSON-Datei.

Nur nötig, wenn die Karte neu erzeugt werden soll; die App selbst braucht shapely nicht.
Quelle der Grenzen: Amt für Statistik Berlin-Brandenburg, aufbereitet von der Berliner Morgenpost
(github.com/funkeinteraktiv/Berlin-Geodaten, berlin_bezirke.geojson), Lizenz CC BY.

Aufruf: pip install shapely && python daten/bezirke_erzeugen.py pfad/zu/berlin_bezirke.geojson
"""
import json
import math
import sys
from pathlib import Path

import shapely
from shapely.geometry import shape
from shapely.ops import polylabel

BREITE = 1000          # Breite der SVG-Zeichenfläche
TOLERANZ = 1.2         # Vereinfachung in Zeicheneinheiten (1 Einheit ≈ 45 m)


def main(quelle: str):
    daten = json.loads(Path(quelle).read_text(encoding="utf-8"))
    formen = {f["properties"]["name"]: shape(f["geometry"]) for f in daten["features"]}
    minx = min(g.bounds[0] for g in formen.values()); maxx = max(g.bounds[2] for g in formen.values())
    miny = min(g.bounds[1] for g in formen.values()); maxy = max(g.bounds[3] for g in formen.values())
    kx = math.cos(math.radians((miny + maxy) / 2))           # Längengrade schrumpfen nach Norden
    massstab = BREITE / ((maxx - minx) * kx)
    hoehe = round((maxy - miny) * massstab)

    def projizieren(punkte):
        return [((x - minx) * kx * massstab, (maxy - y) * massstab) for x, y in punkte]

    bezirke = []
    for name, form in sorted(formen.items()):
        flaeche = shapely.transform(form, lambda a: __import__("numpy").array(projizieren(a)))
        flaeche = flaeche.simplify(TOLERANZ, preserve_topology=True)
        teile = list(flaeche.geoms) if flaeche.geom_type == "MultiPolygon" else [flaeche]
        pfad = []
        for teil in teile:
            for ring in [teil.exterior, *teil.interiors]:
                punkte = list(ring.coords)[:-1]
                pfad.append("M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in punkte) + "Z")
        # Beschriftung an den Punkt, der am weitesten vom Rand entfernt ist (im größten Teil)
        mitte = polylabel(max(teile, key=lambda t: t.area), tolerance=0.5)
        bezirke.append({"name": name, "pfad": "".join(pfad), "x": round(mitte.x, 1), "y": round(mitte.y, 1)})

    ziel = Path(__file__).with_name("berlin_bezirke.json")
    # Mit der Projektion setzt die App Punkte aus Breiten- und Längengrad (Spielstätten) auf die Karte
    projektion = {"west": minx, "nord": maxy, "kx": round(kx, 9), "massstab": round(massstab, 6)}
    ziel.write_text(json.dumps({"breite": BREITE, "hoehe": hoehe, "projektion": projektion, "bezirke": bezirke},
                               ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{ziel}: {len(bezirke)} Bezirke, {ziel.stat().st_size // 1024} KB, Fläche {BREITE} x {hoehe}")


if __name__ == "__main__":
    main(sys.argv[1])
