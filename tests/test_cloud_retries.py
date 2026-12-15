import unittest
from unittest.mock import Mock,patch
from flight_telemetry import FlightTelemetryService
from office_telemetry import TelemetryService
class CloudRetryTests(unittest.TestCase):
 def test_radar_has_home_center_when_aircraft_receiver_is_offline(self):
  with patch.dict('os.environ',{'HOME_MONITOR_LAT':'33','HOME_MONITOR_LON':'-96'}):s=FlightTelemetryService()
  self.assertEqual(s.snapshot()['receiver'],{'lat':33.0,'lon':-96.0,'fallback':True})
  s.set_weather_enabled(True)
  with patch('flight_telemetry._bytes',return_value=b'tile') as fetch:s._refresh_weather(s.snapshot()['receiver'])
  self.assertEqual(fetch.call_count,9);self.assertGreater(s.snapshot()['weather']['updated'],0)

 def test_radar_failure_retains_complete_tiles_and_does_not_retry_immediately(self):
  s=FlightTelemetryService();s.set_weather_enabled(True);s._data['weather']['tiles']={(1,1):b'old'}
  with patch('flight_telemetry._bytes',side_effect=OSError('down')) as fetch:
   s._refresh_weather({'lat':33,'lon':-96});s._refresh_weather({'lat':33,'lon':-96})
  self.assertEqual(fetch.call_count,1);self.assertEqual(s._data['weather']['tiles'],{(1,1):b'old'})
 def test_one_lake_failure_does_not_repeat_healthy_feeds(self):
  s=TelemetryService();s._refresh_lake_temperatures=Mock()
  response=Mock();response.__enter__=Mock(return_value=response);response.__exit__=Mock(return_value=False)
  response.read.return_value=b''
  with patch('office_telemetry.urllib.request.urlopen',return_value=response) as fetch,patch('office_telemetry.json.load',return_value={}),patch('office_telemetry.lake_history',side_effect=[ValueError('failed'),{'raw_ok':True},{'raw_ok':True}]),patch('office_telemetry.release_report',return_value={}):
   s._water_tick();self.assertEqual(fetch.call_count,4)
   s._water_retries['richland'].deadline=0
   with patch('office_telemetry.lake_history',return_value={'raw_ok':True}):s._water_tick()
   self.assertEqual(fetch.call_count,5)
