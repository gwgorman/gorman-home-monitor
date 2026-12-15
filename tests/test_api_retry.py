import unittest
from unittest.mock import patch
from api_retry import RetrySchedule
from urllib.error import HTTPError
class RetryTests(unittest.TestCase):
 def test_backoff_and_retry_after(self):
  now=[1000];r=RetrySchedule(300,clock=lambda:now[0]);self.assertTrue(r.ready())
  r.failure();self.assertEqual(r.remaining(),60);r.failure();self.assertEqual(r.remaining(),120)
  r.failure(HTTPError('fixture',429,'limited',{'Retry-After':'900'},None));self.assertEqual(r.remaining(),900)
  r.success();self.assertEqual(r.remaining(),300);self.assertEqual(r.failures,0)
 def test_feeds_are_independent(self):
  now=[1000];a=RetrySchedule(900,clock=lambda:now[0]);b=RetrySchedule(900,clock=lambda:now[0])
  a.failure();b.success();now[0]+=60
  self.assertTrue(a.ready());self.assertFalse(b.ready())
