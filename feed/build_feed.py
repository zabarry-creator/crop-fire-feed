"""Collects the last 7 days of satellite fire detections for Pakistan and nearby Indian states and writes fires.json for the app.

  python feed/build_feed.py out/fires.json            live data from NASA FIRMS (public 7-day files; uses the API when FIRMS_MAP_KEY is set)
  python feed/build_feed.py out/fires.json --csv a.csv --sample   from a local file, marked as sample
"""
import argparse, csv, io, json, math, os, sys, time, urllib.request, datetime as dt
from collections import defaultdict
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
BOX = '60,6,98,38'                       # west,south,east,north
SOURCES = {'VIIRS_NOAA20_NRT': 'N20', 'VIIRS_NOAA21_NRT': 'N21'}   # Suomi NPP ended in FIRMS on 2 Nov 2026
DAYS = 7
CROP_MIN = 50                            # % farmland in the ~1 km cell to call a detection "on farmland"
FIXED_DAYS = 4                           # same ~1 km cell hot on this many days of 7: probably a kiln, plant or flare
UTC = dt.timezone.utc


def download(key, now):
    """FIRMS serves a limited number of days per request, so ask for one day at a time."""
    rows, failed = [], []
    for source in SOURCES:
        for back in range(DAYS):
            day = (now - dt.timedelta(days=back)).date().isoformat()
            url = f'https://firms.modaps.eosdis.nasa.gov/api/area/csv/{key}/{source}/{BOX}/1/{day}'
            for attempt in range(3):
                try:
                    with urllib.request.urlopen(url, timeout=60) as r:
                        text = r.read().decode()
                    break
                except Exception as e:            # never print the URL: it holds the key
                    text = f'{type(e).__name__}'
                    time.sleep(5 * (attempt + 1))
            if not text.startswith('latitude'):
                failed.append(f'{source} {day}: {text.strip()[:80].replace(key, "***")}')
                continue
            rows += [dict(r, source=source) for r in csv.DictReader(io.StringIO(text))]
    for f in failed:
        print('FAILED', f, file=sys.stderr)
    # A partial week would make quiet districts look safe, so publish nothing and keep the last good file.
    if failed:
        sys.exit('Some days could not be downloaded. The previous feed stays in place.')
    return rows


PUBLIC = {'VIIRS_NOAA20_NRT': 'noaa-20-viirs-c2/csv/J1_VIIRS_C2', 'VIIRS_NOAA21_NRT': 'noaa-21-viirs-c2/csv/J2_VIIRS_C2'}


def download_public():
    """The 7-day South Asia files that FIRMS offers to everyone. No key needed."""
    rows = []
    for source, name in PUBLIC.items():
        url = f'https://firms.modaps.eosdis.nasa.gov/data/active_fire/{name}_South_Asia_7d.csv'
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=90) as r:
                    text = r.read().decode()
                break
            except Exception as e:
                text = type(e).__name__
                time.sleep(5 * (attempt + 1))
        if not text.startswith('latitude'):
            sys.exit(f'{source} could not be downloaded ({text[:60]}). The previous feed stays in place.')
        rows += [dict(r, source=source) for r in csv.DictReader(io.StringIO(text))]
    return rows


class Grid:
    def __init__(self, name):
        z = np.load(HERE / name); self.grid = z['grid']; self.W, self.S, self.E, self.N, self.R = (int(v) for v in z['meta'])

    def at(self, la, lo):
        y, x = math.floor((self.N - la) * self.R), math.floor((lo - self.W) * self.R)
        return int(self.grid[y, x]) if 0 <= y < self.grid.shape[0] and 0 <= x < self.grid.shape[1] else 0


def build(rows, now, sample=False):
    region, crop = Grid('regions.npz'), Grid('cropland.npz')

    seen, fires = set(), []
    start = now - dt.timedelta(days=DAYS)
    for r in rows:
        la, lo = float(r['latitude']), float(r['longitude'])
        hhmm = r['acq_time'].zfill(4)
        t = dt.datetime.fromisoformat(r['acq_date']).replace(hour=int(hhmm[:2]), minute=int(hhmm[2:]), tzinfo=UTC)
        if not start <= t <= now + dt.timedelta(hours=1):
            continue
        key = (r['latitude'], r['longitude'], t, r['source'])
        if key in seen:
            continue
        seen.add(key)
        fires.append([la, lo, t, r['source'], float(r['frp'] or 0), r['confidence'][:1].lower()])

    hot = defaultdict(set)
    for f in fires:
        hot[(round(f[0], 2), round(f[1], 2))].add(f[2].date())

    out = []
    for la, lo, t, src, frp, conf in fires:
        rid = region.at(la, lo)
        if not rid:
            continue                                      # another country or the sea
        fixed = len(hot[(round(la, 2), round(lo, 2))]) >= FIXED_DAYS
        kind = 2 if fixed else 1 if crop.at(la, lo) >= CROP_MIN else 0   # 1 farmland, 2 repeating heat source, 0 other land
        out.append([round(la, 3), round(lo, 3), rid, int(t.timestamp() // 60), round(frp, 1), kind, 'lnh'.find(conf)])
    out.sort(key=lambda f: f[3])
    return {'v': 1, 'sample': sample, 'updated': int(now.timestamp()), 'days': DAYS,
            'fields': ['lat', 'lon', 'region', 'minute', 'frp', 'kind', 'confidence'], 'fires': out}


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('out'); p.add_argument('--csv'); p.add_argument('--sample', action='store_true'); p.add_argument('--now')
    o = p.parse_args()
    now = dt.datetime.fromisoformat(o.now).replace(tzinfo=UTC) if o.now else dt.datetime.now(UTC)
    if o.csv:
        with open(o.csv) as f: rows = [dict(r, source=r.get('source') or r['satellite']) for r in csv.DictReader(f)]
    else:
        key = os.environ.get('FIRMS_MAP_KEY')
        rows = download(key, now) if key else download_public()
    feed = build(rows, now, o.sample)
    Path(o.out).parent.mkdir(parents=True, exist_ok=True)
    Path(o.out).write_text(json.dumps(feed, separators=(',', ':')))
    k = [f[5] for f in feed['fires']]
    print(f"{len(rows)} rows read, {len(k)} kept: {k.count(1)} on farmland, {k.count(2)} repeating heat, {k.count(0)} other land")
