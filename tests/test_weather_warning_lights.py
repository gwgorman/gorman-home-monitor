import copy
import tempfile
import unittest
from unittest.mock import patch
from weather_warning_lights import covers, qualifies, WarningLights

G={'type':'Polygon','coordinates':[[[0,0],[10,0],[10,10],[0,10],[0,0]],[[4,4],[6,4],[6,6],[4,6],[4,4]]]}
F={'id':'warning-1','geometry':G,'properties':{'id':'warning-1','event':'Tornado Warning','status':'Actual','messageType':'Alert','sent':'2026-01-01T00:00:00Z','expires':'2026-01-01T02:00:00Z'}}
NOW=1767229200
class Tests(unittest.TestCase):
 def test_polygon(self):
  self.assertTrue(covers(G,2,2));self.assertFalse(covers(G,5,5));self.assertFalse(covers(G,20,2));self.assertTrue(covers(G,0,2))
  self.assertTrue(covers({'type':'MultiPolygon','coordinates':[G['coordinates']]},2,2))
 def test_qualifiers(self):
  self.assertTrue(qualifies(F,2,2,NOW))
  for field,value in [('status','Test'),('event','Tornado Watch'),('messageType','Cancel'),('expires','2025-01-01T00:00:00Z')]:
   f=copy.deepcopy(F);f['properties'][field]=value;self.assertFalse(qualifies(f,2,2,NOW))
  f=copy.deepcopy(F);f['geometry']=None;self.assertFalse(qualifies(f,2,2,NOW))
 def test_persistent_dedup_and_failed_retry(self):
  import json
  from pathlib import Path
  with tempfile.TemporaryDirectory() as directory:
   Path(directory,'weather-warning-lights.json').write_text(json.dumps({'lifx_token':'fixture'}))
   with patch('weather_warning_lights.time.time',return_value=NOW),patch('weather_warning_lights.request') as req:
    req.side_effect=[{'features':[F]},[{'status':'offline'}]]
    w=WarningLights(directory,2,2)
    with self.assertRaises(RuntimeError):w.tick()
    self.assertFalse(w.state['sent'])
    req.side_effect=[{'features':[F]},[{'status':'ok'}]];w.tick()
    req.side_effect=[{'features':[F]}];WarningLights(directory,2,2).tick()
    self.assertEqual(req.call_count,5)
if __name__=='__main__':unittest.main()
