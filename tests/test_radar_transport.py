import unittest
from unittest.mock import Mock,patch
from urllib.error import HTTPError
from flight_telemetry import _bytes,FlightTelemetryService
PNG=b'\x89PNG\r\n\x1a\nfixture'
class TransportTests(unittest.TestCase):
 def connection(self,status=200,body=PNG):
  c=Mock();c.host='mesonet.agron.iastate.edu';r=Mock();r.status=status;r.reason='limited';r.headers={'Retry-After':'900'};r.read.return_value=body;c.getresponse.return_value=r;return c
 def test_complete_mosaic_reuses_one_verified_connection(self):
  c=self.connection();s=FlightTelemetryService();s.set_weather_enabled(True)
  with patch('flight_telemetry.http.client.HTTPSConnection',return_value=c) as constructor:
   s._refresh_weather({'lat':33,'lon':-96})
  constructor.assert_called_once();self.assertEqual(c.request.call_count,9);c.close.assert_called_once()
  self.assertEqual(len(s.snapshot()['weather']['tiles']),9)
  self.assertTrue(constructor.call_args.kwargs['context'].check_hostname)
 def test_http_retry_after_survives_transport(self):
  c=self.connection(status=429)
  with self.assertRaises(HTTPError) as caught:_bytes('https://mesonet.agron.iastate.edu/tile.png',connection=c)
  self.assertEqual(caught.exception.headers['Retry-After'],'900')
 def test_invalid_images_are_rejected(self):
  for body in [b'<html>error</html>',b'x'*2_000_001]:
   with self.assertRaises(ValueError):_bytes('https://mesonet.agron.iastate.edu/tile.png',connection=self.connection(body=body))
 def test_partial_failure_never_replaces_complete_mosaic(self):
  s=FlightTelemetryService();s.set_weather_enabled(True);s._data['weather']['tiles']={(0,0):PNG}
  with patch('flight_telemetry._bytes',side_effect=[PNG,TimeoutError('fixture')]):s._refresh_weather({'lat':33,'lon':-96})
  self.assertEqual(s.snapshot()['weather']['tiles'],{(0,0):PNG});self.assertFalse(s._radar_retry.ready())
