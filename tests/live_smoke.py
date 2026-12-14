"""Explicit opt-in acceptance test. Requires a NEW unsaved SketchUp model."""
import asyncio
import json
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]


async def main():
    report = {}
    async with stdio_client(StdioServerParameters(command=sys.executable, args=[str(ROOT / 'server.py')])) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            report['tools'] = [t.name for t in (await session.list_tools()).tools]

            async def call(name, args=None, failed=False):
                r = await session.call_tool(name, args or {})
                assert not r.isError, r
                data = r.structuredContent or json.loads(r.content[0].text)
                assert data.get('state') == ('failed' if failed else 'completed'), data
                return data

            info = (await call('model_info'))['result']
            assert info['path'] == '' and info['entity_count'] <= 1 and not info['modified'], 'Use a new untouched model only'
            binding = {k: info[k] for k in ('session_id', 'model_token')}
            binding['expected_path'] = ''
            # Remove only the template figure in this explicitly isolated test model.
            await call('execute_ruby', {**binding, 'code': 'model.entities.clear!; {count: model.entities.length}', 'operation_name': 'Prepare empty MCP test model'})
            test_path = ROOT / 'var' / 'tests' / 'mcp-smoke.skp'
            assert not test_path.exists(), 'Test target already exists; use a fresh isolated target'
            await call('save_model', {**binding, 'output_path': str(test_path)})
            binding['expected_path'] = str(test_path)
            before = (await call('model_info'))['result']
            assert before['entity_count'] == 0
            wrong = await call('execute_ruby', {**binding, 'expected_path': str(ROOT / 'wrong.skp'), 'code': 'raise "should never execute"'}, failed=True)
            assert 'path mismatch' in wrong['error']
            stale = await call('execute_ruby', {**binding, 'model_token': 'stale', 'code': 'raise "should never execute"'}, failed=True)
            assert 'Model changed' in stale['error']
            report['wrong_model_rejected'] = True
            code = 'g=model.entities.add_group; g.name="MCP test cube"; f=g.entities.add_face([0,0,0],[100.mm,0,0],[100.mm,100.mm,0],[0,100.mm,0]); f.reverse! if f.normal.z<0; f.pushpull(100.mm); {id:g.persistent_id, count:model.entities.length}'
            created = await call('execute_ruby', {**binding, 'code': code, 'operation_name': 'MCP smoke cube 100 mm'})
            cube_id = created['result']['value']['id']
            inspected = (await call('inspect_entities', binding))['result']
            assert inspected['total'] == 1 and inspected['entities'][0]['id'] == cube_id
            bounds = inspected['entities'][0]['bounds_mm']
            assert all(abs(x - 100) < 1e-6 for x in bounds[1]), bounds
            child = (await call('inspect_entities', {**binding, 'parent_id': cube_id}))['result']
            assert sum(e['type'] == 'Face' for e in child['entities']) == 6
            report['cube_mm'] = bounds
            await call('undo', {**binding, 'edit_job_id': created['job_id']})
            assert (await call('model_info'))['result']['entity_count'] == 0
            await call('undo', {**binding, 'edit_job_id': created['job_id']}, failed=True)
            report['undo_and_double_undo_guard'] = True
            failed = await call('execute_ruby', {**binding, 'code': 'model.entities.add_group; raise "intentional rollback test"'}, failed=True)
            assert 'intentional rollback test' in failed['error']
            assert (await call('model_info'))['result']['entity_count'] == 0
            report['error_rollback'] = True
            exported = await call('export_view', {**binding, 'width': 640, 'height': 480})
            assert Path(exported['result']['path']).read_bytes().startswith(b'\x89PNG')
            report['png_export'] = True
            await call('save_model', {**binding, 'output_path': str(test_path)}, failed=True)
            saved = await call('save_model', {**binding, 'output_path': str(test_path), 'overwrite': True})
            assert not saved['result']['modified'] and test_path.stat().st_size > 0
            report['explicit_save_and_overwrite_guard'] = True
            status = await session.call_tool('job_status', {'job_id': created['job_id']})
            data = status.structuredContent or json.loads(status.content[0].text)
            assert data['state'] == 'completed' and data['result']['value']['id'] == cube_id
            report['durable_job_status'] = True
            report['final_model'] = (await call('model_info'))['result']
    (ROOT / 'var' / 'tests' / 'live-smoke-report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    asyncio.run(main())
