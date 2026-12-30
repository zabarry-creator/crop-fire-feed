import sys,unittest,pathlib,numpy as np
sys.path.insert(0,str(pathlib.Path(__file__).parents[1]/'feed'))
import build_aqi as b
class T(unittest.TestCase):
    def test_pm25_edges(self): self.assertEqual([b.index(c,b.PM25,1) for c in(0,9,9.09,9.1,35.4,35.5,55.4,55.5,125.4,125.5,225.4,225.5,900)],[0,50,50,51,100,101,150,151,200,201,300,301,500])
    def test_pm10_edges(self): self.assertEqual([b.index(c,b.PM10,0) for c in(54.9,55,154,155,604,605)],[50,51,100,101,500,500])
    def test_worse_pollutant_wins(self):
        g=b.build(1,lambda v,h:np.full((b.ROWS,b.COLS),{'pm2_5':5,'pm10':300}[v]));self.assertTrue(set(g['aqi'])=={b.index(300,b.PM10,0)});self.assertEqual(len(g['aqi']),g['rows']*g['cols'])
if __name__=='__main__': unittest.main()
