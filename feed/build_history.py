"""Keeps a daily count per district in history/ and writes seasons.json, which compares farm-fire seasons year by year.

  python feed/build_history.py history out/seasons.json
Only the NOAA-20 satellite is used, because a fair comparison needs the same satellite in every year.
Finished years come from NASA's public yearly file. Until NASA puts a year out, its days are collected from the live 7-day file."""
import csv, datetime as dt, io, json, sys, time, urllib.error, urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from build_feed import CROP_MIN, FIXED_DAYS, PUBLIC, Grid

FIRST = 2018                                 # NOAA-20 data starts on 1 April 2018
SEASONS = {'spring': (4, 5), 'autumn': (10, 11)}         # after the wheat harvest, after the rice harvest
BEFORE, AFTER = 3, 2                         # days looked at around each day to spot kilns and plants. The same for every year.
OLDEST = 5                                   # the live file reaches back far enough for this many days
HOST = 'https://firms.modaps.eosdis.nasa.gov/data'
DAY = dt.timedelta(days=1)


def fetch(url, tries=3):
    """Text of a file, None when NASA does not have it yet, or an error after a few tries."""
    for k in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                return r.read().decode()
        except urllib.error.HTTPError as e:
            if e.code == 404: return None
            err = e
        except Exception as e:
            err = e
        time.sleep(5 * (k + 1))
    raise err


def count(text, days):
    """{day: Counter(region: farmland detections)} for the wanted days."""
    region, crop, rows, hot = Grid('regions.npz'), Grid('cropland.npz'), set(), defaultdict(set)
    for r in csv.DictReader(io.StringIO(text)):
        d = dt.date.fromisoformat(r['acq_date'])
        rows.add((r['latitude'], r['longitude'], d, r['acq_time']))
        hot[(round(float(r['latitude']), 2), round(float(r['longitude']), 2))].add(d)
    out = {d: Counter() for d in days}
    for la, lo, d, _ in rows:
        if d not in out: continue
        la, lo = float(la), float(lo)
        rid = region.at(la, lo)
        if not 0 < rid < 900 or crop.at(la, lo) < CROP_MIN: continue
        around = hot[(round(la, 2), round(lo, 2))]
        if sum(d + DAY * k in around for k in range(-BEFORE, AFTER + 1)) >= FIXED_DAYS: continue
        out[d][rid] += 1
    return out


def read(folder, year):
    """(finished, {day: Counter}) from history/<year>.csv. A line with region 0 marks a day that was looked at."""
    f = folder / f'{year}.csv'
    if not f.exists(): return False, {}
    head, *lines = f.read_text().splitlines()
    days = {}
    for line in lines:
        d, rid, n = line.split(',')
        c = days.setdefault(dt.date.fromisoformat(d), Counter())
        if rid != '0': c[int(rid)] = int(n)
    return head.startswith('# finished'), days


def write(folder, year, finished, days):
    lines = ['# finished: NASA yearly file' if finished else '# still being collected from the live file']
    for d in sorted(days):
        lines += [f'{d},0,{sum(days[d].values())}'] + [f'{d},{r},{n}' for r, n in sorted(days[d].items())]
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f'{year}.csv').write_text('\n'.join(lines) + '\n')


def span(a, b):
    while a <= b:
        yield a
        a += DAY


def update(folder, today, get=fetch):
    for year in range(FIRST, today.year):    # past years: replace the collected days once NASA's file is out
        if read(folder, year)[0]: continue
        text = get(f'{HOST}/country/viirs-jpss1/{year}/viirs-jpss1_{year}_Pakistan.csv')
        if text and text.startswith('latitude') and max(r['acq_date'] for r in csv.DictReader(io.StringIO(text))) >= f'{year}-12-30':
            write(folder, year, True, count(text, list(span(dt.date(year, 4 if year == FIRST else 1, 1), dt.date(year, 12, 31)))))
            print(year, 'finished')
    want = [today - DAY * k for k in range(OLDEST, AFTER, -1)]
    want = [d for d in want if not read(folder, d.year)[0] and d not in read(folder, d.year)[1]]
    if want:
        text = get(f'{HOST}/active_fire/{PUBLIC["VIIRS_NOAA20_NRT"]}_South_Asia_7d.csv')
        if not text or not text.startswith('latitude'): raise SystemExit('The live file could not be read.')
        for d, c in count(text, want).items():
            _, days = read(folder, d.year); days[d] = c; write(folder, d.year, False, days)
            print(d, sum(c.values()))


def seasons(folder, today):
    """Totals per district, season and year. `to` is set while a season is running: every year is then counted to that same date."""
    years, data = list(range(FIRST, today.year + 1)), {}
    data = {y: read(folder, y) for y in years}
    out = {'v': 1, 'made': today.isoformat(), 'years': years, 'seasons': {}}
    for name, (m1, m2) in SEASONS.items():
        now = data[today.year][1]
        first, last = dt.date(today.year, m1, 1), dt.date(today.year, m2, 31 if m2 == 5 else 30)
        got = [d for d in now if first <= d <= last]
        end = max(got) if got and first <= today - DAY * (AFTER + 1) and max(got) < last else None      # running now
        total, known, soFar, fair = defaultdict(lambda: [None] * len(years)), [], defaultdict(lambda: [None] * len(years)), []
        for i, y in enumerate(years):
            finished, days = data[y]
            whole = list(span(dt.date(y, m1, 1), last.replace(year=y)))
            if finished or all(d in days for d in whole):
                known.append(y)
                for r, n in sum((days.get(d, Counter()) for d in whole), Counter()).items(): total[r][i] = n
            if end and (finished or y == today.year):       # the very same dates in every year, so a missed day costs nothing
                fair.append(y)
                for r, n in sum((days.get(d.replace(year=y), Counter()) for d in got), Counter()).items(): soFar[r][i] = n
        for t, ok in ((total, set(known)), (soFar, set(fair))):
            for r in t: t[r] = [(n or 0) if y in ok else None for n, y in zip(t[r], years)]
        out['seasons'][name] = {'known': known, 'total': {str(r): v for r, v in sorted(total.items())}}
        if end: out['seasons'][name].update(to=end.isoformat(), missing=(end - first).days + 1 - len(got), sofar={str(r): v for r, v in sorted(soFar.items())})
    return out


if __name__ == '__main__':
    folder, today = Path(sys.argv[1]), dt.datetime.now(dt.timezone.utc).date()
    try: update(folder, today)
    except Exception as e: print('Not updated this time:', type(e).__name__, e, file=sys.stderr)    # yesterday's history is still good
    out = Path(sys.argv[2]); out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(seasons(folder, today), separators=(',', ':')))
