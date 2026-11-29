#!/usr/bin/env python3
"""#180: بيحمّل بلاطات الارتفاعات (Terrarium PNG) لمستطيل دولة من AWS Terrain Tiles (Registry of Open Data، مفتوحة)
وبيكتبها MBTiles؛ بعدين pmtiles convert بيحوّلها PMTiles. الاستخدام: terrain_build.py "minlon,minlat,maxlon,maxlat" MAXZ out.mbtiles
المصدر: https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png  (مصدر التضاريس: SRTM وغيره — راجع attribution.md فى tilezen/joerd)"""
import sys, math, sqlite3, urllib.request, time, os
from concurrent.futures import ThreadPoolExecutor
BASE = os.environ.get("TER_BASE", "https://s3.amazonaws.com/elevation-tiles-prod/terrarium")
def tile(lon, lat, z):
    n = 1 << z; x = int((lon + 180.0) / 360.0 * n)
    la = math.radians(lat); y = int((1.0 - math.asinh(math.tan(la)) / math.pi) / 2.0 * n)
    return max(0, min(n - 1, x)), max(0, min(n - 1, y))
def fetch(zxy):
    z, x, y = zxy
    for i in range(4):
        try:
            with urllib.request.urlopen("%s/%d/%d/%d.png" % (BASE, z, x, y), timeout=30) as r: return zxy, r.read()
        except Exception:
            time.sleep(1 + i)
    return zxy, None
def main():
    bb = [float(v) for v in sys.argv[1].split(",")]; maxz = int(sys.argv[2]); out = sys.argv[3]
    if os.path.exists(out): os.remove(out)
    db = sqlite3.connect(out); c = db.cursor()
    c.execute("CREATE TABLE metadata (name text, value text)"); c.execute("CREATE TABLE tiles (zoom_level integer, tile_column integer, tile_row integer, tile_data blob)")
    c.execute("CREATE UNIQUE INDEX tile_index on tiles (zoom_level, tile_column, tile_row)")
    for k, v in [("name", "terrain"), ("format", "png"), ("type", "overlay"), ("minzoom", "0"), ("maxzoom", str(maxz)), ("encoding", "terrarium"),
                 ("bounds", sys.argv[1]), ("attribution", "Terrain Tiles on AWS (Mapzen/Tilezen): SRTM, GMTED, ETOPO1 and others")]:
        c.execute("INSERT INTO metadata VALUES (?,?)", (k, v))
    todo = []
    for z in range(0, maxz + 1):
        x0, y1 = tile(bb[0], bb[1], z); x1, y0 = tile(bb[2], bb[3], z)
        todo += [(z, x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    print("tiles:", len(todo), flush=True); ok = miss = 0
    with ThreadPoolExecutor(16) as ex:
        for (z, x, y), data in ex.map(fetch, todo):
            if data is None: miss += 1; continue
            c.execute("INSERT OR REPLACE INTO tiles VALUES (?,?,?,?)", (z, x, (1 << z) - 1 - y, data)); ok += 1
            if ok % 500 == 0: db.commit(); print(ok, "/", len(todo), flush=True)
    db.commit(); db.close()
    print("done ok=%d miss=%d" % (ok, miss))
    if ok == 0 or miss > len(todo) * 0.02: sys.exit(1)
if __name__ == "__main__": main()
