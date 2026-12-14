import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server

class FileOperations(unittest.IsolatedAsyncioTestCase):
    async def test_cad_export_rejects_unsafe_targets_before_submission(self):
        with tempfile.TemporaryDirectory() as d, patch.object(server, 'submit', new_callable=AsyncMock) as submit:
            existing = Path(d) / 'existing.dwg'
            existing.write_bytes(b'keep')
            original = Path(d) / 'ORIGINAL'
            original.mkdir()
            for target in ('relative.dwg', str(Path(d) / 'wrong.skp'),
                           str(Path(d) / 'missing' / 'x.dwg'), str(existing),
                           str(original / 'x.dwg')):
                with self.assertRaises(ValueError):
                    await server.export_cad('s', 'm', 'current.skp', target)
            self.assertEqual(existing.read_bytes(), b'keep')
            submit.assert_not_called()

    async def test_cad_export_keeps_binding_options_and_single_submission(self):
        with tempfile.TemporaryDirectory() as d, patch.object(server, 'submit', new_callable=AsyncMock) as submit:
            target = str(Path(d) / 'model.dwg')
            await server.export_cad('s', 'm', 'current.skp', target)
            submit.assert_awaited_once_with('export_cad', dict(session_id='s',
                model_token='m', expected_path='current.skp', output_path=target,
                acad_version='acad_2013', edges=False, materials=False, overwrite=False))

    async def test_cad_export_invalid_version_never_queued(self):
        with tempfile.TemporaryDirectory() as d, patch.object(server, 'submit', new_callable=AsyncMock) as submit:
            with self.assertRaises(ValueError):
                await server.export_cad('s', 'm', 'current.skp', str(Path(d) / 'x.dwg'), acad_version='invalid')
            submit.assert_not_called()

    async def test_invalid_input_never_queued(self):
        with patch.object(server, 'submit', new_callable=AsyncMock) as submit:
            for path in ('relative.skp', 'missing.skp', __file__):
                with self.assertRaises(ValueError):
                    await server.open_model('s', 'm', '', path)
            submit.assert_not_called()

    async def test_open_keeps_identity_and_single_submission(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'input.skp'
            p.write_bytes(b'test')
            with patch.object(server, 'submit', new_callable=AsyncMock) as submit:
                await server.open_model('s', 'm', 'current.skp', str(p))
                submit.assert_awaited_once_with('open', dict(session_id='s', model_token='m', expected_path='current.skp', input_path=str(p)))

if __name__ == '__main__':
    unittest.main()
