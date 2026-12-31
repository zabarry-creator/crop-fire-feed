import sys,unittest,pathlib,numpy as np
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]/'feed'))
import build_field as f
BASE={'temperature_2m':20.,'temperature_2m_min':10.,'temperature_2m_max':25.,'relative_humidity_2m':60.,'precipitation':0.,'wind_u_component_10m':2.,'wind_v_component_10m':0.,'wind_gusts_10m':5.}
def get(change=None,good=99,seen=None):
    def r(var,span):
        if seen is not None: seen.append(span)
        z=np.full((f.ROWS,f.COLS,span[1]-span[0]),BASE[var]);z[:,:,good:]=np.nan
        if change: change(var,z,span)
        return z
    return r
def day0(**k): return f.build(24*100,near=[[30,70]],**k)
class T(unittest.TestCase):
    def test_pakistan_day(self):
        for hour,day in((100*24+18,100),(100*24+19,101)): self.assertEqual(f.build(hour,get(),[[30,70]])['days'][0]['day'],day)
    def test_first_value_ends_after_midnight(self):
        s=[];day0(get=get(seen=s));self.assertEqual(s[0][0]*3,100*24-3)            # 21 UTC, 02:00 in Pakistan
    def test_good_day(self):
        d=day0(get=get());self.assertEqual(len(d['days']),6);self.assertEqual(set(d['days'][0]['spray']),{0});self.assertEqual(d['days'][0]['gust'][0],18)
    def test_rain_hits_the_right_signs(self):
        def rain(v,z,s):
            if v=='precipitation': z[:,:,100*8+4-s[0]]=4                            # falls 09-12 UTC, 14:00-17:00 in Pakistan
        x=day0(get=get(rain))['days'][0];self.assertEqual('%04d'%x['spray'][0],'0222');self.assertEqual(x['mm'][0],4)
    def test_each_reason(self):
        w=lambda wind,dt,rain:int(f.spray(np.array([wind]),np.array([dt]),np.array([rain]))[0])
        self.assertEqual([w(8,5,0),w(16,5,0),w(8,5,1),w(8,9,0),w(1,5,0),w(8,1,0),w(16,9,1)],[0,1,2,3,4,5,2])
    def test_delta_t(self):
        for t,rh,want in((20,50,6.3),(30,30,11.6),(35,20,16.1),(20,90,1.1)): self.assertAlmostEqual(float(f.delta_t(np.array(t,float),np.array(rh,float))),want,delta=.7)
    def test_missing_days_left_out(self): self.assertEqual(len(day0(get=get(good=35))['days']),4)
    def test_too_little_stops(self):
        with self.assertRaises(SystemExit): day0(get=get(good=20))
    def test_impossible_stops(self):
        def hot(v,z,s):
            if v=='temperature_2m_max': z[:]=300
        with self.assertRaises(SystemExit): day0(get=get(hot))
    def test_only_near_places(self): self.assertTrue(0<len(day0(get=get())['cells'])<60)
if __name__=='__main__': unittest.main()
