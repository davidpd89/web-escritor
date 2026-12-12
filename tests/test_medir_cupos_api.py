import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from medir_cupos_api import Meter, StopMeasurement, quota_evidence


class QuotaTests(unittest.TestCase):
    def test_groq_daily_and_minute_are_distinct(self):
        daily = quota_evidence('groq', {}, json.dumps({'error': {'message':
            'Rate limit reached on tokens per day (TPD): Limit 200000 Used 198000 Requested 4000 secret'}}))
        self.assertTrue(daily['daily'])
        self.assertEqual(daily['limit'], 200000)
        self.assertNotIn('secret', json.dumps(daily))
        minute = quota_evidence('groq', {'Retry-After': '20'}, json.dumps({'error': {
            'message': 'Rate limit reached on tokens per minute (TPM)'}}))
        self.assertFalse(minute['daily'])

    def test_gemini_structured_dimension_and_zero_quota(self):
        for dimension, expected in [('PerDay', True), ('PerMinute', False)]:
            body = json.dumps({'error': {'message': 'secret', 'details': [{
                '@type': 'type.googleapis.com/google.rpc.QuotaFailure', 'violations': [{
                    'quotaId': 'GenerateRequests' + dimension + 'PerProject', 'quotaValue': '0',
                    'quotaDimensions': {'private': 'secret'}}]}]}})
            result = quota_evidence('gemini', {'Authorization': 'secret'}, body)
            self.assertEqual(result['daily'], expected)
            self.assertNotIn('secret', json.dumps(result))
            self.assertEqual(result['violations'][0]['quotaValue'], '0')

    def test_http_daily_stops_without_retry_or_body_leak(self):
        import urllib.error
        import io
        body = json.dumps({'error': {'message': 'tokens per day (TPD): Limit 10 Used 9 Requested 2 SECRET'}}).encode()
        error = urllib.error.HTTPError('https://example.test', 429, 'rate limit', {'Retry-After': '123'}, io.BytesIO(body))
        with TemporaryDirectory() as directory, patch('medir_cupos_api.api.cargar_env', return_value={}):
            meter = Meter('groq', Path(directory))
            with patch('urllib.request.urlopen', side_effect=error) as request, patch('time.sleep') as sleep:
                with self.assertRaises(StopMeasurement):
                    meter.post('https://example.test', {}, {})
            request.assert_called_once()
            sleep.assert_not_called()
            report = (Path(directory) / 'summary.json').read_text(encoding='utf-8')
            self.assertNotIn('SECRET', report)
            self.assertEqual(meter.report['status'], 'daily_429')
            self.assertEqual(meter.report['first_429']['wait_seconds'], 123)

    def test_minute_wait_then_success_keeps_total_including_reasoning(self):
        import urllib.error
        import io
        from unittest.mock import MagicMock
        minute = urllib.error.HTTPError('https://example.test', 429, 'rate limit', {'Retry-After': '7'},
                                       io.BytesIO(b'{"error":{"message":"tokens per minute (TPM)"}}'))
        success = MagicMock()
        success.__enter__.return_value = success
        success.read.return_value = b'{"usage":{"prompt_tokens":10,"completion_tokens":5,"total_tokens":19}}'
        success.headers = {'x-ratelimit-remaining-tokens': '50', 'Set-Cookie': 'SECRET'}
        with TemporaryDirectory() as directory, patch('medir_cupos_api.api.cargar_env', return_value={}):
            meter = Meter('groq', Path(directory))
            with patch('urllib.request.urlopen', side_effect=[minute, success]), patch('time.sleep') as sleep:
                meter.post('https://example.test', {}, {})
            sleep.assert_called_once_with(7)
            self.assertEqual(meter.report['requests_ok'], 1)
            self.assertEqual(meter.report['total_tokens'], 19)
            self.assertEqual(meter.report['first_429']['total_tokens'], 0)
            self.assertFalse(meter.report['first_429']['daily'])
            self.assertNotIn('SECRET', json.dumps(meter.report))


if __name__ == '__main__':
    unittest.main()
