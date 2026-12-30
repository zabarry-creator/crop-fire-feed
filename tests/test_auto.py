import datetime as dt, pathlib, sys, tempfile, unittest
from collections import Counter
sys.path.insert(0, str(pathlib.Path(__file__).parents[1] / 'feed'))
import alerts, build_history as h, build_reports as r

HOUR, NOW = 3600, 1_800_000_000
PK = lambda la, lo: 700
def rep(u, y=600, x=1460, ago=1): return {'uid': u, 'y': y, 'x': x, 'at': NOW - ago * HOUR}
FIRE = [30.03, 73.03, 700, NOW // 60 - 120, 1, 1, 1]

class Reports(unittest.TestCase):
    def go(self, reports, flags=(), strikes=None, fires=(), region=PK): return r.judge(reports, list(flags), strikes or {}, fires, NOW, region)
    def test_one_person_is_unconfirmed(self): self.assertEqual(self.go([rep('a')])[0][0][4:], [1, 0])
    def test_same_person_twice_counts_once(self): self.assertEqual(self.go([rep('a'), rep('a', ago=7), rep('a', ago=13)])[0][0][4:], [1, 0])
    def test_three_people_back_each_other(self): self.assertEqual({x[5] for x in self.go([rep('a'), rep('b', 601), rep('c', 600, 1461)])[0]}, {1})
    def test_satellite(self): self.assertEqual(self.go([rep('a')], fires=[FIRE])[0][0][5], 2)
    def test_kiln_or_far_or_old_is_no_proof(self):
        for f in (FIRE[:5] + [2, 1], [30.3] + FIRE[1:], FIRE[:3] + [NOW // 60 - 20 * 60] + FIRE[4:]): self.assertEqual(self.go([rep('a')], fires=[f])[0][0][5], 0)
    def test_expires(self): self.assertEqual(self.go([rep('a', ago=25)])[0], [])
    def test_outside_pakistan(self):
        for z in (0, 901): self.assertEqual(self.go([rep('a')], region=lambda a, b: z)[0], [])
    def test_complaints_hide(self):
        out, s = self.go([rep('a')], [rep(u) for u in 'xyz']); self.assertEqual(out, []); self.assertEqual(list(s), ['a'])
    def test_two_complaints_or_own_do_not(self): self.assertEqual(len(self.go([rep('a')], [rep('x'), rep('y'), rep('y'), rep('a')])[0]), 1)
    def test_complaints_cannot_hide_a_satellite_match(self): self.assertEqual(len(self.go([rep('a')], [rep(u) for u in 'xyz'], fires=[FIRE])[0]), 1)
    def test_blocked_after_three(self):
        s = {'a': {str(i): NOW - 86400 * i for i in range(3)}}; self.assertEqual(self.go([rep('a')], strikes=s)[0], [])
        s = {'a': {str(i): NOW - 86400 * (29 + i) for i in range(3)}}; self.assertEqual(len(self.go([rep('a')], strikes=s)[0]), 1)
    def test_no_account_in_public_file(self): self.assertNotIn('secret-id', str(self.go([rep('secret-id')])[0]))

P = {'7': {'n': 'X', 's': 'S', 'ur': 'ایکس', 'at': [30, 70]}}
FC = lambda day, aqi: {'south': 30, 'west': 70, 'step': .4, 'rows': 1, 'cols': 1, 'days': [{'day': day, 'aqi': [aqi]}]}
T = lambda hour: 20000 * 86400 + (hour - 5) * 3600       # Pakistan hour
def fs(n, now, ago=60): return [[30, 70, 7, now // 60 - ago, 1, 1, 1]] * n
class Alerts(unittest.TestCase):
    def test_fire_once(self):
        now = T(12); m, s = alerts.plan(fs(3, now), None, P, {}, now); self.assertEqual(m, [('fire', 7, 3)])
        self.assertEqual(alerts.plan(fs(3, now), None, P, s, now + 3600)[0], [])                              # same fires
        self.assertEqual(alerts.plan(fs(5, now + 7200), None, P, s, now + 7200)[0], [])                       # one a day
        self.assertEqual(alerts.plan(fs(5, now + 86400), None, P, s, now + 86400)[0], [('fire', 7, 5)])
    def test_few_or_night(self): self.assertEqual((alerts.plan(fs(2, T(12)), None, P, {}, T(12))[0], alerts.plan(fs(9, T(23)), None, P, {}, T(23))[0]), ([], []))
    def test_night_fires_told_in_the_morning(self): self.assertEqual(alerts.plan(fs(4, T(31), 300), None, P, {}, T(31))[0], [('fire', 7, 4)])
    def test_air(self):
        now = T(18); m, s = alerts.plan([], FC(20001, 250), P, {}, now); self.assertEqual(m, [('air', 7, 250)]); self.assertEqual(alerts.plan([], FC(20001, 250), P, s, now + 3600)[0], [])
        for f, t in ((FC(20001, 200), now), (FC(20000, 400), now), (FC(20001, 400), T(12))): self.assertEqual(alerts.plan([], f, P, {}, t)[0], [])
    def test_text(self):
        for l in ('en', 'ur'):
            m = alerts.message('air', 7, 600, l, P); self.assertEqual(m['topic'], 'air_7_' + l); self.assertIn('500+', m['notification']['body']); self.assertNotIn('{', str(m['notification']['title']))

HEAD = 'latitude,longitude,acq_date,acq_time\n'
class History(unittest.TestCase):
    def test_kiln_left_out(self):
        d = dt.date(2025, 11, 10); field = (30.8, 73.5)
        hot = lambda n: HEAD + ''.join(f'{field[0]},{field[1]},{d + dt.timedelta(k)},0800\n' for k in range(n))
        self.assertEqual(sum(h.count(hot(3), [d])[d].values()), 1); self.assertEqual(sum(h.count(hot(3).strip() + f'\n{field[0]},{field[1]},{d - dt.timedelta(1)},0800\n', [d])[d].values()), 0)
    def test_season_to_date(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); allyear = lambda y: {d: Counter({5: 1}) for d in h.span(dt.date(y, 1, 1), dt.date(y, 12, 31))}
            for y in range(2018, 2026): h.write(t, y, True, allyear(y))
            h.write(t, 2026, False, {d: Counter({5: 2}) for d in h.span(dt.date(2026, 10, 1), dt.date(2026, 10, 10))})
            s = h.seasons(t, dt.date(2026, 10, 13))['seasons']; self.assertEqual(s['autumn']['sofar']['5'], [10] * 8 + [20]); self.assertEqual(s['autumn']['total']['5'], [61] * 8 + [None]); self.assertEqual(s['spring']['total']['5'][-1], None)
            h.write(t, 2026, False, {d: Counter({5: 2}) for d in h.span(dt.date(2026, 10, 3), dt.date(2026, 10, 10))})
            s = h.seasons(t, dt.date(2026, 10, 13))['seasons']['autumn']; self.assertEqual((s['missing'], s['sofar']['5']), (2, [8] * 8 + [16]))      # missed days are left out of every year
    def test_collects_each_day_once(self):
        with tempfile.TemporaryDirectory() as t:
            t = pathlib.Path(t); seen = []
            def get(u, **k):
                seen.append(u)
                if 'country' in u: return None
                return 'latitude,longitude,acq_date,acq_time\n31.7,73.98,2026-12-26,0800\n'
            h.update(t, dt.date(2026, 12, 30), get); n = sum('7d' in u for u in seen); h.update(t, dt.date(2026, 12, 30), get)
            self.assertEqual((n, sum('7d' in u for u in seen), len(h.read(t, 2026)[1])), (1, 1, 3))
if __name__ == '__main__': unittest.main()
