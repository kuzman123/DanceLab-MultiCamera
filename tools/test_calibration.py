"""Offline tests for camera calibration. No hardware or display required."""
import sys, unittest, tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import calibrate_camera as c
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

class TestCalibration(unittest.TestCase):
    def rows(self):
        return [dict(file=f"{i}.jpg",latency_ms=200+i%4,cycle_s=1.5) for i in range(15)]

    def test_holdout(self):
        r=self.rows()
        self.assertEqual(c.validate(r)["validation"]["status"],"PASS")
        for i in range(10,15):
            r[i]["latency_ms"]+=95
        failed=c.validate(r)
        self.assertEqual(failed["validation"]["status"],"FAIL")
        self.assertEqual(failed["latency_ms"],201)
        with self.assertRaises(ValueError): c.validate(r[:10])
        r[-1]=r[0]
        with self.assertRaises(ValueError): c.validate(r)

    def test_profiles(self):
        with tempfile.TemporaryDirectory() as d, patch.object(c.profiles,"STORE",Path(d)/"profiles.json"):
            fit=c.validate(self.rows())
            bad=dict(fit,validation={"status":"FAIL"})
            c.profiles.save({"active":"A","profiles":{"A":{c.NORMAL:fit,c.LIVE:bad}}})
            config=c.profiles.apply({"timing":{}})
            self.assertEqual(config["timing"]["shutter_latency_ms"],201)
            with self.assertRaises(ValueError): c.profiles.require(config,c.LIVE)
            c.profiles.require(config,c.NORMAL)

    def test_target(self):
        with self.assertRaises(ValueError): c.decode(c.Image.new("RGB",(800,600)))
        for t in [400,850,1850]:
            im=c.Image.new("RGB",(1200,800),"#222222")
            draw=c.ImageDraw.Draw(im)
            c.pattern(lambda x,y,X,Y,color:draw.rectangle((x,y,X,Y),fill=color),1200,800,t)
            data=c.io.BytesIO()
            im.save(data,format="JPEG",quality=80)
            data.seek(0)
            self.assertLess(abs(c.decode(c.Image.open(data))-t),6)

    def test_mock(self):
        def run(cmd):
            r=c.measure(cmd,c.load_toml(c.ROOT/"studio.toml"),True,[])
            print(cmd,r,flush=True)
            self.assertEqual(r["validation"]["status"],"PASS")
            self.assertLess(abs(r["latency_ms"]-(150 if cmd==c.NORMAL else 520)),35)
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(run,[c.NORMAL,c.LIVE]))

if __name__=="__main__":
    unittest.main(verbosity=2)
