import sys,unittest,pathlib,numpy as np
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]/'feed'))
import build_forecast as f
def air(good_hours=99,fill=30.):
    def read(var,span):
        z=np.full((f.ROWS,f.COLS,span[1]-span[0]),fill);z[:,:,good_hours:]=np.nan;return z
    return read
def wind(var,span): return np.full((13,17,span[1]-span[0]),2. if '_u_' in var else -1.)
class T(unittest.TestCase):
    def test_days_are_pakistan_days(self):
        for hour,day in((100*24+18,101),(100*24+19,102)): self.assertEqual(f.build(hour,air(),wind)['days'][0]['day'],day)   # 19:00 UTC is midnight in Pakistan
    def test_window_starts_at_midnight(self):
        seen=[]
        def spy(v,s): seen.append(s);return air()(v,s)
        f.build(2400,spy,wind);self.assertEqual(seen[0],(101*24-5,104*24-5))
    def test_incomplete_day_left_out(self): self.assertEqual(len(f.build(2400,air(60),wind)['days']),2)
    def test_too_little_stops(self):
        with self.assertRaises(SystemExit): f.build(2400,air(40),wind)
    def test_sizes(self):
        d=f.build(2400,air(),wind);self.assertEqual(len(d['days'][0]['aqi']),d['rows']*d['cols']);self.assertEqual(len(d['days'][0]['u']),d['wrows']*d['wcols'])
    def test_chunk_edges(self): self.assertEqual(list(f.chunks((210,220),217)),[(0,210,217),(1,0,3)])
if __name__=='__main__': unittest.main()
