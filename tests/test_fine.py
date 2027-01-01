import json,sys,unittest,pathlib,numpy as np
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]/'feed'))
import build_fine as f
BASE={'temperature_2m':20.,'dew_point_2m':10.,'precipitation':0.,'wind_u_component_10m':0.,'wind_v_component_10m':-2.,'wind_gusts_10m':5.,'cloud_cover':40.}
T=[(31,73)]
def get(change=None,good=999):
    def r(var,runs,hours):
        z=np.full((sum(b-a+1 for _,a,b in runs),hours[1]-hours[0]),BASE[var]);z[:,good:]=np.nan
        if change: change(var,z,hours)
        return z
    return r
def one(**k): return f.build(24*100,7,get(**k),T)['31_73']
class Fine(unittest.TestCase):
    def test_grid(self):        # O1280, checked against the heights of Quetta, Murree and Skardu in the source
        self.assertEqual(f.first(1280)+f.width(1279)*0,2*1280*1280+18*1280);self.assertAlmostEqual(f.LATS[831],31.529,2);self.assertEqual(f.width(1279),5136);self.assertEqual(2*f.first(1280),6599680)
    def test_every_place_has_a_square_near(self):
        d=one();a=np.array(d['at'])
        for la in np.linspace(31,31.999,12):
            for lo in np.linspace(73,73.999,12): self.assertLess(np.hypot(a[:,0]-la,(a[:,1]-lo)*.855).min(),.06)
    def test_tiles_cover_places(self):
        t={f'{a}_{b}' for a,b in f.tiles()}
        for p in json.loads((pathlib.Path(f.__file__).parent/'places.json').read_text()).values(): self.assertIn(f"{int(p['at'][0])}_{int(p['at'][1])}",t)
    def test_values(self):
        d=one();self.assertEqual((d['day'],d['days'],d['every'],d['run']),(100,6,3,7));self.assertEqual(len(d['t'][0]),48);self.assertEqual(d['d'][0][0],0);self.assertEqual(d['w'][0][0],7);self.assertEqual(d['g'][0][0],18);self.assertTrue(51<=d['h'][0][0]<=54)
    def test_rain_in_its_hours(self):
        def rain(v,z,h):
            if v=='precipitation': z[:,13]=2.5          # the hour that ends at 13:00 in Pakistan
        d=one(change=rain);self.assertEqual(d['r'][0][:8],[0,0,0,0,2.5,0,0,0]);self.assertEqual(d['mm'][0][0],2.5)
    def test_rain_up_to_midnight_is_today(self):
        def rain(v,z,h):
            if v=='precipitation': z[:,24]=1
        d=one(change=rain);self.assertEqual(d['mm'][0][:2],[1,0]);self.assertEqual(d['r'][0][7:9],[1,0])
    def test_wind_direction(self):
        def west(v,z,h):
            if v=='wind_u_component_10m': z[:]=5
            if v=='wind_v_component_10m': z[:]=0
        self.assertEqual(one(change=west)['d'][0][0],6)
    def test_missing_days(self): self.assertEqual(one(good=24*4+1)['days'],4)
    def test_too_little(self):
        with self.assertRaises(SystemExit): one(good=40)
    def test_impossible(self):
        def hot(v,z,h):
            if v=='temperature_2m': z[:]=90
        with self.assertRaises(SystemExit): one(change=hot)
if __name__=='__main__': unittest.main()
