import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from weather_warning_lights import covers, qualifies, WarningLights, REPEAT_SECONDS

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
 def test_reminders_survive_restart_and_stop_when_warning_ends(self):
  with tempfile.TemporaryDirectory() as directory:
   Path(directory,'weather-warning-lights.json').write_text(json.dumps({'lifx_token':'fixture'}))
   with patch('weather_warning_lights.time.time') as clock,patch('weather_warning_lights.request') as req:
    clock.return_value=NOW
    req.side_effect=[{'features':[F]},[{'status':'ok'}]]
    WarningLights(directory,2,2).tick()
    clock.return_value=NOW+REPEAT_SECONDS-1
    req.side_effect=[{'features':[F]}]
    WarningLights(directory,2,2).tick()
    self.assertEqual(req.call_count,3)
    clock.return_value=NOW+REPEAT_SECONDS
    req.side_effect=[{'features':[F]},[{'status':'ok'}]]
    w=WarningLights(directory,2,2);w.tick()
    self.assertEqual(w.state['last_pulse'],NOW+REPEAT_SECONDS)
    clock.return_value=NOW+2*REPEAT_SECONDS
    cancelled=copy.deepcopy(F);cancelled['properties']['messageType']='Cancel'
    req.side_effect=[{'features':[cancelled]}];w.tick()
    self.assertEqual(w.state['matching_warnings'],0)
    req.side_effect=[{'features':[]}];w.tick()
    clock.return_value=1767232800  # Exact expiry, despite still appearing in a response.
    req.side_effect=[{'features':[F]}];w.tick()
    self.assertEqual(req.call_count,8)
    self.assertEqual(w.state['last_pulse'],NOW+REPEAT_SECONDS)
 def test_overlapping_warnings_share_sequence_and_failed_reminder_retries(self):
  with tempfile.TemporaryDirectory() as directory:
   Path(directory,'weather-warning-lights.json').write_text(json.dumps({'lifx_token':'fixture'}))
   second=copy.deepcopy(F);second['properties']['id']='warning-2'
   with patch('weather_warning_lights.time.time') as clock,patch('weather_warning_lights.request') as req:
    clock.return_value=NOW
    req.side_effect=[{'features':[F,second]},[{'status':'ok'}]]
    w=WarningLights(directory,2,2);w.tick()
    self.assertEqual(len(w.state['sent']),2)
    self.assertEqual(req.call_count,2)
    clock.return_value=NOW+REPEAT_SECONDS
    req.side_effect=[{'features':[F,second]},[{'status':'offline'}]]
    with self.assertRaises(RuntimeError):w.tick()
    self.assertEqual(w.state['last_pulse'],NOW)
    clock.return_value=NOW+REPEAT_SECONDS+60
    req.side_effect=[{'features':[F,second]},[{'status':'ok'}]];w.tick()
    self.assertEqual(w.state['last_pulse'],clock.return_value)
if __name__=='__main__':unittest.main()
