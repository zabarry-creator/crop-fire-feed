"""Writes aqi.json: the US air quality index for every 0.4 degree cell over India and Pakistan.

  python feed/build_aqi.py out/aqi.json
Source: Copernicus CAMS global forecast, read from Open-Meteo's public database on AWS (CC BY 4.0). No key needed.
Values are the average of the last 24 hours, which is what the index is defined for."""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

CHUNK, STEP = 217, 0.4                       # hours per file, degrees per cell
S, W, ROWS, COLS = 6.0, 60.0, 81, 96         # first cell centre (south-west) and size
# (lowest concentration, highest, lowest index, highest), ug/m3. PM2.5 as revised by the US EPA in May 2024.
PM25 = [(0, 9, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150), (55.5, 125.4, 151, 200), (125.5, 225.4, 201, 300), (225.5, 325.4, 301, 500)]
PM10 = [(0, 54, 0, 50), (55, 154, 51, 100), (155, 254, 101, 150), (255, 354, 151, 200), (355, 424, 201, 300), (425, 604, 301, 500)]


def index(c, table, digits):
    """Index for one concentration. 500 means 500 or more."""
    f = 10 ** digits
    c = int(round(c * f, 6)) / f             # the EPA rule cuts extra digits off, it does not round
    for lo, hi, a, b in table:
        if c <= hi:
            return round((b - a) / (hi - lo) * (c - lo) + a)
    return 500


def last_day(var, hour):
    """24-hour mean ending at `hour` (hours since 1970), as a ROWS x COLS array."""
    import fsspec
    from omfiles import OmFileReader
    fs = fsspec.filesystem('s3', anon=True)
    y, x = round((S + 90) / STEP), round((W + 180) / STEP)
    parts = []
    for c in range((hour - 23) // CHUNK, hour // CHUNK + 1):
        a, b = max(hour - 23, c * CHUNK) - c * CHUNK, min(hour, (c + 1) * CHUNK - 1) - c * CHUNK + 1

        def strip(k):                        # the file is read in many small pieces, so read rows side by side
            r = OmFileReader.from_fsspec(fs, f'openmeteo/data/cams_global/{var}/chunk_{c}.om')
            return r[y + k:y + min(k + 7, ROWS), x:x + COLS, a:b]
        with ThreadPoolExecutor(12) as pool:
            parts.append(np.concatenate(list(pool.map(strip, range(0, ROWS, 7))), axis=0))
    d = np.concatenate(parts, axis=2)
    if d.shape != (ROWS, COLS, 24) or not np.isfinite(d).all() or d.min() < 0 or d.max() > 100000:
        sys.exit(f'{var}: incomplete or impossible values. The previous index stays in place.')
    return d.mean(axis=2)


def build(hour, read=last_day):
    a = [index(v, PM25, 1) for v in read('pm2_5', hour).ravel().tolist()]
    b = [index(v, PM10, 0) for v in read('pm10', hour).ravel().tolist()]
    return {'v': 1, 'time': hour * 3600, 'south': S, 'west': W, 'step': STEP, 'rows': ROWS, 'cols': COLS, 'aqi': [max(p) for p in zip(a, b)]}


if __name__ == '__main__':
    out = build(int(time.time()) // 3600)
    Path(sys.argv[1]).parent.mkdir(parents=True, exist_ok=True)
    Path(sys.argv[1]).write_text(json.dumps(out, separators=(',', ':')))
    print('highest', max(out['aqi']), 'median', sorted(out['aqi'])[len(out['aqi']) // 2])
