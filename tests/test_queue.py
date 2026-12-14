import asyncio
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


class QueueContract(unittest.IsolatedAsyncioTestCase):
    async def test_timeout_retains_one_request_and_status(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(server, 'SPOOL', Path(directory)):
            server.atomic_json(server.SPOOL / 'bridge.json', {'session_id': 'test', 'heartbeat': time.time()})
            result = await server.submit('ruby', {'code': 'test'}, wait_seconds=0.01)
            self.assertEqual(result['state'], 'pending_or_unknown')
            self.assertEqual(len(list(server.SPOOL.glob('*.request.json'))), 1)
            job = result['job_id']
            self.assertEqual(server.job_record(job)['state'], 'queued')
            request = server.SPOOL / f'{job}.request.json'
            request.rename(server.SPOOL / f'{job}.running.json')
            self.assertEqual(server.job_record(job)['state'], 'running_or_interrupted')
            server.atomic_json(server.SPOOL / f'{job}.result.json', {'state': 'completed', 'value': 42})
            self.assertEqual(server.job_record(job)['value'], 42)

    async def test_offline_does_not_enqueue(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(server, 'SPOOL', Path(directory)):
            with self.assertRaisesRegex(RuntimeError, 'offline'):
                await server.submit('ruby', {})
            self.assertEqual(list(server.SPOOL.iterdir()), [])

    async def test_reject_path_traversal_job_id(self):
        with self.assertRaises(ValueError):
            server.job_record('../bridge')


if __name__ == '__main__':
    unittest.main()
