"""Writes field.json: farm weather for today and the next days (Pakistan calendar days), for squares about 25 km wide.

  python feed/build_field.py out/field.json
Source: ECMWF's open forecast, read from Open-Meteo's public database on AWS (CC BY 4.0), one value every three hours.
Spraying: wind 3 to 15 km/h and Delta T 2 to 8 (Agriculture Victoria, "Managing spray drift"), and no rain just before or in the next six hours."""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from build_forecast import chunks, reader

STEP, S, W, ROWS, COLS = .25, 23.5, 60.75, 56, 67
PKT, DAYS, NEEDED, CHUNK, H = 5, 6, 4, 104, 3               # H: hours between two values
NEAR = 1.0                                                  # degrees: squares further than this from every place are left out
HOURS = (8, 11, 14, 17)                                     # Pakistan times that get a spraying sign
OK, WIND, RAIN, DRY, CALM, DAMP = range(6)
VARS = ('temperature_2m', 'temperature_2m_min', 'temperature_2m_max', 'relative_humidity_2m', 'precipitation', 'wind_u_component_10m', 'wind_v_component_10m', 'wind_gusts_10m')
RANGE = {'temperature_2m': (-60, 60), 'temperature_2m_min': (-60, 60), 'temperature_2m_max': (-60, 60), 'relative_humidity_2m': (0, 101), 'precipitation': (0, 500),
         'wind_u_component_10m': (-70, 70), 'wind_v_component_10m': (-70, 70), 'wind_gusts_10m': (0, 110)}


def read(var, steps):
    """ROWS x COLS x steps. A step is a number of three-hour periods since 1970."""
    y, x, parts = round((S + 90) / STEP), round((W + 180) / STEP), []
    for c, a, b in chunks(steps, CHUNK):
        def strip(k):
            return reader(f'ecmwf_ifs025/{var}/chunk_{c}.om')[y + k:y + min(k + 14, ROWS), x:x + COLS, a:b]
        with ThreadPoolExecutor(4) as pool:
            parts.append(np.concatenate(list(pool.map(strip, range(0, ROWS, 14))), axis=0))
    return np.concatenate(parts, axis=2)


def delta_t(t, rh):
    """Air temperature minus wet-bulb temperature (Stull 2011, for sea level pressure)."""
    rh = np.clip(rh, 5, 99)
    wet = t * np.arctan(.151977 * np.sqrt(rh + 8.313659)) + np.arctan(t + rh) - np.arctan(rh - 1.676331) + .00391838 * rh ** 1.5 * np.arctan(.023101 * rh) - 4.686035
    return t - wet


def spray(wind, dt, rain):
    """One sign per square. rain: mm in the three hours before and the six hours after."""
    return np.select([rain >= .5, wind > 15, dt > 8, wind < 3, dt < 2], [RAIN, WIND, DRY, CALM, DAMP], OK)


def places():
    return [p['at'] for p in json.loads((Path(__file__).parent / 'places.json').read_text()).values()]


def build(hour, get=read, near=None):
    today = (hour + PKT) // 24
    # Values belong to the end of their three hours: a Pakistan day is 00:00 (18-21 UTC, first value) to the value at 18 UTC, 23:00 in Pakistan.
    first = (today * 24 - PKT) // H + 1
    span = (first, first + DAYS * 8)
    d = {v: get(v, span) for v in VARS}
    lat, lon = np.meshgrid(S + STEP * np.arange(ROWS), W + STEP * np.arange(COLS), indexing='ij')
    pts = np.array(places() if near is None else near)
    keep = np.flatnonzero((np.hypot(lat[..., None] - pts[:, 0], lon[..., None] - pts[:, 1]).min(axis=2) <= NEAR).ravel())
    d = {k: v.reshape(ROWS * COLS, -1)[keep] for k, v in d.items()}
    raw, d['precipitation'] = d['precipitation'], np.maximum(d['precipitation'], 0)      # the packed values can sit just below zero
    if np.nanmin(raw, initial=0) < -.5:
        sys.exit('precipitation: impossible values. The previous file stays in place.')
    days = []
    for i in range(DAYS):
        a, b = i * 8, i * 8 + 8
        if any(v.shape[1] < b or not np.isfinite(v[:, a:b]).all() for v in d.values()):
            break                                           # never filled in
        for k, (lo, hi) in RANGE.items():
            v = d[k][:, a:b]
            if v.min() < lo or v.max() > hi:
                sys.exit(f'{k}: impossible values. The previous file stays in place.')
        kmh, signs = np.hypot(d['wind_u_component_10m'], d['wind_v_component_10m']) * 3.6, []
        for h in HOURS:
            j = ((today + i) * 24 + h - PKT) // H - first
            signs.append(spray(kmh[:, j], delta_t(d['temperature_2m'][:, j], d['relative_humidity_2m'][:, j]), d['precipitation'][:, j:j + 3].sum(axis=1)))
        code = sum(s * 10 ** (3 - n) for n, s in enumerate(signs))
        whole = lambda z: np.rint(z).astype(int).tolist()
        days.append({'day': today + i, 'lo': whole(d['temperature_2m_min'][:, a:b].min(axis=1)), 'hi': whole(d['temperature_2m_max'][:, a:b].max(axis=1)),
                     'mm': whole(d['precipitation'][:, a:b].sum(axis=1)), 'gust': whole(d['wind_gusts_10m'][:, a:b].max(axis=1) * 3.6), 'spray': code.astype(int).tolist()})
    if len(days) < NEEDED:
        sys.exit(f'Only {len(days)} complete days. The previous file stays in place.')
    return {'v': 1, 'made': hour * 3600, 'south': S, 'west': W, 'step': STEP, 'cols': COLS, 'cells': keep.tolist(), 'hours': HOURS, 'days': days}


if __name__ == '__main__':
    out = build(int(time.time()) // 3600)
    Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True)
    Path(sys.argv[1]).write_text(json.dumps(out, separators=(',', ':')))
    print(len(out['days']), 'days,', len(out['cells']), 'squares')
