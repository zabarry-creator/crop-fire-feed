"""Writes forecast.json: expected air quality and wind for the next days (Pakistan calendar days) in and around Pakistan.

  python feed/build_forecast.py out/forecast.json
Air: Copernicus CAMS global forecast. Wind at 10 m: NOAA GFS. Both read from Open-Meteo's public database on AWS (CC BY 4.0).
It is a forecast of all fine and coarse particles, not of crop smoke alone."""
import json, math, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from build_aqi import CHUNK, PM10, PM25, STEP, index

S, W, ROWS, COLS = 23.2, 60.4, 37, 50        # first cell centre (south-west) and size, on the CAMS grid
EVERY = 3                                    # wind is kept for every third cell, enough for arrows
PKT, WANTED, NEEDED = 5, 3, 2                # hours ahead of UTC, days to try, days that must be complete
G_CHUNK, G_LAT0, G_DLAT, G_DLON = 481, -89.912125, 2 * 89.912125 / 1535, 360 / 3072


def chunks(hours, size):
    a, b = hours
    for c in range(a // size, (b - 1) // size + 1):
        yield c, max(a, c * size) - c * size, min(b, (c + 1) * size) - c * size


def reader(path):
    import fsspec
    from omfiles import OmFileReader
    return OmFileReader.from_fsspec(fsspec.filesystem('s3', anon=True), f'openmeteo/data/{path}')


def read_air(var, hours):
    """ROWS x COLS x hours, for hours since 1970 from hours[0] up to but not including hours[1]."""
    y, x, parts = round((S + 90) / STEP), round((W + 180) / STEP), []
    for c, a, b in chunks(hours, CHUNK):
        def strip(k):
            return reader(f'cams_global/{var}/chunk_{c}.om')[y + k:y + min(k + 7, ROWS), x:x + COLS, a:b]
        with ThreadPoolExecutor(6) as pool:
            parts.append(np.concatenate(list(pool.map(strip, range(0, ROWS, 7))), axis=0))
    return np.concatenate(parts, axis=2)


def read_wind(var, hours):
    """The same, for every third cell, taken from the nearest wind cell (about 13 km wide)."""
    ys = [round((S + STEP * r - G_LAT0) / G_DLAT) for r in range(0, ROWS, EVERY)]
    xs = np.array([round((W + STEP * k + 180) / G_DLON) for k in range(0, COLS, EVERY)])
    parts = []
    for c, a, b in chunks(hours, G_CHUNK):
        def line(y):
            return reader(f'ncep_gfs013/{var}/chunk_{c}.om')[y:y + 1, xs[0]:xs[-1] + 1, a:b][:, xs - xs[0], :]
        with ThreadPoolExecutor(13) as pool:
            parts.append(np.concatenate(list(pool.map(line, ys)), axis=0))
    return np.concatenate(parts, axis=2)


def build(hour, air=read_air, wind=read_wind):
    today = (hour + PKT) // 24               # days since 1970, Pakistan time
    first = (today + 1) * 24 - PKT
    span = (first, first + WANTED * 24)
    pm25, pm10, u, v = air('pm2_5', span), air('pm10', span), wind('wind_u_component_10m', span), wind('wind_v_component_10m', span)
    days = []
    for d in range(WANTED):
        cut = slice(d * 24, d * 24 + 24)
        a, b, p, q = (z[:, :, cut] for z in (pm25, pm10, u, v))
        ok = all(z.shape[2] == 24 and np.isfinite(z).all() for z in (a, b, p, q)) and min(a.min(), b.min()) >= 0 and max(a.max(), b.max()) < 100000 and max(abs(p).max(), abs(q).max()) < 80
        if not ok:
            break                            # a later day without all its hours is left out, never filled in
        i, j = ([index(x, t, n) for x in z.mean(axis=2).ravel().tolist()] for z, t, n in ((a, PM25, 1), (b, PM10, 0)))
        days.append({'day': today + 1 + d, 'aqi': [max(z) for z in zip(i, j)], 'u': [round(x, 1) for x in p.mean(axis=2).ravel().tolist()], 'v': [round(x, 1) for x in q.mean(axis=2).ravel().tolist()]})
    if len(days) < NEEDED:
        sys.exit(f'Only {len(days)} complete days. The previous forecast stays in place.')
    return {'v': 1, 'made': hour * 3600, 'south': S, 'west': W, 'step': STEP, 'rows': ROWS, 'cols': COLS, 'every': EVERY,
            'wrows': math.ceil(ROWS / EVERY), 'wcols': math.ceil(COLS / EVERY), 'days': days}


if __name__ == '__main__':
    out = build(int(time.time()) // 3600)
    Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True)
    Path(sys.argv[1]).write_text(json.dumps(out, separators=(',', ':')))
    print(len(out['days']), 'days, highest', [max(d['aqi']) for d in out['days']])
