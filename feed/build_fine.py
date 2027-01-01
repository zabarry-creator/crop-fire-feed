"""Writes fine/<lat>_<lon>.json: weather for today and the next days (Pakistan calendar days), for squares about 9 km wide.

  python feed/build_fine.py site/fine last/fine
Source: ECMWF's IFS forecast on its own grid (O1280), read from Open-Meteo's public database on AWS (CC BY 4.0), one value an hour.
One file covers one degree, so a phone that asks for it shows an area about 100 km wide, not where the field is.
New numbers come four times a day. When the last files are already from the newest run and from today, they are kept."""
import json, shutil, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from build_forecast import chunks, reader

N, CHUNK = 1280, 504                       # O1280: 2560 rows from north to south, 20 points in the first one and 4 more in each next one
PKT, DAYS, NEEDED = 5, 6, 3                # a 6th day may still be missing its last hours
EVERY = 3                                  # hours between the values shown within a day
MARGIN = .06                               # degrees: squares just outside a file's own degree, so the nearest square is always in it
VARS = {'temperature_2m': (-60, 60), 'dew_point_2m': (-90, 45), 'precipitation': (-.5, 300), 'wind_u_component_10m': (-80, 80),
        'wind_v_component_10m': (-80, 80), 'wind_gusts_10m': (-.5, 130), 'cloud_cover': (-1, 101)}
LATS = np.degrees(np.arcsin(np.polynomial.legendre.leggauss(2 * N)[0]))[::-1]
width = lambda row: 20 + 4 * row           # northern half only, like `first`
first = lambda row: 2 * row * row + 18 * row


def tiles():
    """The one-degree squares that hold some of Pakistan, by their south-west corner."""
    z = np.load(Path(__file__).parent / 'regions.npz')
    west, south, east, north, per = z['meta'].tolist()
    # row 0 of the grid is the north edge
    ours = np.isin(z['grid'], [int(k) for k in json.loads((Path(__file__).parent / 'places.json').read_text())])
    return [(la, lo) for la in range(south, north) for lo in range(west, east) if ours[(north - la - 1) * per:(north - la) * per, (lo - west) * per:(lo - west + 1) * per].any()]


def squares(tile_list):
    """Every grid point that a file needs: row by row as (row, first column, last column)."""
    rows = {}
    for la, lo in tile_list:
        for row in np.flatnonzero((LATS >= la - MARGIN) & (LATS < la + 1 + MARGIN)).tolist():
            step = 360 / width(row)
            a, b = int(np.ceil((lo - MARGIN) / step)), int(np.floor((lo + 1 + MARGIN) / step))
            rows.setdefault(row, set()).update(range(a, b + 1))
    return [(row, min(c), max(c)) for row, c in sorted(rows.items())]


def read(var, runs, hours):
    """All squares of `runs` x hours."""
    out = []
    for c, a, b in chunks(hours, CHUNK):
        file = reader(f'ecmwf_ifs/{var}/chunk_{c}.om')
        with ThreadPoolExecutor(12) as pool:
            out.append(np.concatenate(list(pool.map(lambda r: np.asarray(file[0:1, first(r[0]) + r[1]:first(r[0]) + r[2] + 1, a:b])[0], runs)), axis=0))
    return np.concatenate(out, axis=1)


def newest_run():
    import urllib.request
    with urllib.request.urlopen('https://openmeteo.s3.amazonaws.com/data/ecmwf_ifs/static/meta.json', timeout=30) as r:
        return json.load(r)['last_run_initialisation_time']


def humidity(t, dew):
    """Relative humidity in % from temperature and dew point (Magnus formula, WMO constants)."""
    e = lambda x: np.exp(17.62 * x / (243.12 + x))
    return np.clip(100 * e(dew) / e(t), 1, 100)


def build(hour, run, get=read, tile_list=None):
    tile_list = tiles() if tile_list is None else tile_list
    today = (hour + PKT) // 24
    begin = today * 24 - PKT                                     # midnight in Pakistan
    runs = squares(tile_list)
    lat = np.concatenate([np.full(b - a + 1, LATS[r]) for r, a, b in runs])
    lon = np.concatenate([np.arange(a, b + 1) * 360 / width(r) for r, a, b in runs])
    d = {v: get(v, runs, (begin, begin + DAYS * 24 + 1)) for v in VARS}
    inside = np.zeros(len(lat), bool)
    for la, lo in tile_list:
        inside |= (lat >= la - MARGIN) & (lat < la + 1 + MARGIN) & (lon >= lo - MARGIN) & (lon < lo + 1 + MARGIN)
    good = 0
    for day in range(DAYS):
        cut = slice(day * 24, day * 24 + 25)                     # rain and gusts belong to the hour before their time, so a day needs the next midnight too
        if any(v.shape[1] < cut.stop or not np.isfinite(v[inside, cut]).all() for v in d.values()):
            break                                                # never filled in
        for k, (lo_, hi_) in VARS.items():
            v = d[k][inside, cut]
            if v.min() < lo_ or v.max() > hi_:
                sys.exit(f'{k}: impossible values. The previous files stay in place.')
        good += 1
    if good < NEEDED:
        sys.exit(f'Only {good} complete days. The previous files stay in place.')
    h = good * 24
    t, u, v = d['temperature_2m'][:, :h], d['wind_u_component_10m'], d['wind_v_component_10m']
    rain, gust = np.maximum(d['precipitation'][:, 1:h + 1], 0), np.maximum(d['wind_gusts_10m'][:, 1:h + 1], 0) * 3.6
    rh, speed = humidity(t, d['dew_point_2m'][:, :h]), np.hypot(u, v)[:, :h] * 3.6
    blow = np.rint((np.degrees(np.arctan2(u, v)) + 180) % 360 / 45)[:, :h] % 8         # where the wind comes from: 0 north, 2 east, 4 south, 6 west
    by_day = lambda z, f: f(z.reshape(len(z), good, 24), axis=2)
    slots = lambda z: z[:, ::EVERY]
    whole = {'t': slots(t), 'h': slots(rh), 'w': slots(speed), 'd': slots(blow), 'c': slots(np.clip(d['cloud_cover'][:, :h], 0, 100)),
             'lo': by_day(t, np.min), 'hi': by_day(t, np.max), 'g': by_day(gust, np.max)}
    tenths = {'r': rain.reshape(len(rain), -1, EVERY).sum(axis=2), 'mm': by_day(rain, np.sum)}
    files = {}
    for la, lo in tile_list:
        i = np.flatnonzero((lat >= la - MARGIN) & (lat < la + 1 + MARGIN) & (lon >= lo - MARGIN) & (lon < lo + 1 + MARGIN))
        files[f'{la}_{lo}'] = {'v': 1, 'run': run, 'day': today, 'days': good, 'every': EVERY, 'at': [[round(float(a), 3), round(float(b), 3)] for a, b in zip(lat[i], lon[i])],
                               **{k: np.rint(z[i]).astype(int).tolist() for k, z in whole.items()},
                               **{k: [[round(x, 1) if x % 1 else int(x) for x in row] for row in np.round(z[i].astype(float), 1).tolist()] for k, z in tenths.items()}}
    return files


if __name__ == '__main__':
    out, last = Path(sys.argv[1]), Path(sys.argv[2])
    hour, run = int(time.time()) // 3600, newest_run()
    try:
        old = json.loads((last / 'made.json').read_text())
    except (OSError, ValueError):
        old = {}
    if old.get('run') == run and old.get('day') == (hour + PKT) // 24:
        shutil.copytree(last, out, dirs_exist_ok=True)
        print('the last files are still the newest')
        sys.exit()
    files = build(hour, run)
    out.mkdir(parents=True, exist_ok=True)
    for name, f in files.items():
        (out / f'{name}.json').write_text(json.dumps(f, separators=(',', ':')))
    some = next(iter(files.values()))
    (out / 'made.json').write_text(json.dumps({'run': run, 'day': some['day'], 'files': sorted(files)}, separators=(',', ':')))
    print(len(files), 'files,', some['days'], 'days')
