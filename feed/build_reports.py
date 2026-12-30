"""Turns people's fire reports into reports.json without anyone checking them by hand.

  python feed/build_reports.py site/fires.json site/reports.json
The public file holds only a map square about 5 km wide, the hour, how many people reported it and its status. Accounts never leave Firebase.
Status: 0 not confirmed, 1 reported by several people, 2 a satellite saw heat nearby at about the same time."""
import json, math, sys, time
from collections import defaultdict
from pathlib import Path
import cloud
from build_feed import Grid

CELL = 0.05                                  # degrees, about 5 km. The phone rounds to this before it sends anything.
SHOW, KEEP = 24 * 3600, 48 * 3600            # shown for a day, deleted after two
NEAR_KM, NEAR_H = 8, 12                      # how close a satellite detection must be
SEVERAL = 3                                  # different people that make a report "backed", or complaints that hide it
STRIKES, STRIKE_DAYS = 3, 30                 # hidden this often in this many days: that account's reports are ignored


def km(a, b, c, d):
    return 111.2 * math.hypot(a - c, (b - d) * math.cos(math.radians((a + c) / 2)))


def judge(reports, flags, strikes, fires, now, region):
    """reports and flags: [{uid, y, x, at}]. strikes: {uid: {square: time}}. Returns (public list, new strikes)."""
    strikes = {u: s for u, s in ((u, {k: t for k, t in s.items() if now - t < STRIKE_DAYS * 86400}) for u, s in strikes.items()) if s}
    blocked = {u for u, s in strikes.items() if len(s) >= STRIKES}
    who, against = defaultdict(dict), defaultdict(set)
    for r in reports:
        if r['uid'] not in blocked and now - SHOW <= r['at'] <= now + 300: who[(r['y'], r['x'])][r['uid']] = max(r['at'], who[(r['y'], r['x'])].get(r['uid'], 0))
    for f in flags:
        if f['uid'] not in blocked and now - SHOW <= f['at'] <= now + 300: against[(f['y'], f['x'])].add(f['uid'])
    out = []
    for (y, x), people in sorted(who.items()):
        la, lo = (y + .5) * CELL, (x + .5) * CELL
        rid = region(la, lo)
        if not 0 < rid < 900: continue                   # outside Pakistan
        near = {u for a in (-1, 0, 1) for b in (-1, 0, 1) for u in who.get((y + a, x + b), ())}
        seen = any(f[5] != 2 and km(la, lo, f[0], f[1]) <= NEAR_KM and any(abs(f[3] * 60 - t) <= NEAR_H * 3600 for t in people.values()) for f in fires)
        no = against[(y, x)] - set(people)
        if not seen and len(no) >= max(SEVERAL, len(near)):          # complaints win unless a satellite agrees
            for u in people: strikes.setdefault(u, {})[f'{y}_{x}_{int(now // 86400)}'] = int(now)
            continue
        out.append([y, x, rid, int(max(people.values()) // 3600 * 3600), len(people), 2 if seen else 1 if len(near) >= SEVERAL else 0])
    return out, strikes


if __name__ == '__main__':
    if not cloud.ready: sys.exit('Fire reports are not switched on yet (no FIREBASE_KEY).')
    now = time.time()
    fires = json.loads(Path(sys.argv[1]).read_text())['fires']
    reports, flags = ([d for _, d in cloud.query(k, 'GREATER_THAN', now - SHOW)] for k in ('reports', 'flags'))
    old = [d for _, d in cloud.query('strikes', 'GREATER_THAN', 0)]
    before = {d['uid']: d['hidden'] for d in old}
    public, strikes = judge(reports, flags, before, fires, now, Grid('regions.npz').at)
    base = f'projects/{cloud.project()}/databases/(default)/documents'
    w = [{'delete': n} for k in ('reports', 'flags') for n, _ in cloud.query(k, 'LESS_THAN', now - KEEP)]
    w += [{'delete': f'{base}/strikes/{u}'} for u in before if u not in strikes]
    w += [{'update': {'name': f'{base}/strikes/{u}', 'fields': {'uid': {'stringValue': u}, 'at': cloud.stamp(now), 'hidden': {'mapValue': {'fields': {k: {'integerValue': str(t)} for k, t in s.items()}}}}}} for u, s in strikes.items() if s != before.get(u)]
    if w: cloud.commit(w)
    Path(sys.argv[2]).write_text(json.dumps({'v': 1, 'made': int(now), 'cell': CELL, 'fields': ['y', 'x', 'region', 'time', 'people', 'status'], 'reports': public}, separators=(',', ':')))
    print(len(public), 'squares shown,', len(w), 'records tidied')
