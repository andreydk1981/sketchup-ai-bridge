"""Opt-in queue/undo checks, only on the empty model made by live_smoke.py."""
import asyncio
import json
from pathlib import Path
import sys
import time
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server


async def main():
    info = (await server.model_info())['result']
    expected = server.ROOT / 'var' / 'tests' / 'mcp-smoke.skp'
    assert Path(info['path']).resolve() == expected.resolve() and info['entity_count'] == 0 and not info['modified']
    binding = {k: info[k] for k in ('session_id', 'model_token')}
    binding['expected_path'] = info['path']
    checks = {}
    edit = await server.execute_ruby(**binding, code='g=model.entities.add_group; g.entities.add_cpoint([0,0,0]); g.persistent_id')
    assert edit['state'] == 'completed', edit
    result = await server.undo(**binding, edit_job_id=edit['job_id'])
    assert result['state'] == 'completed', result
    noop = await server.execute_ruby(**binding, code='{noop:true}')
    refused = await server.undo(**binding, edit_job_id=noop['job_id'])
    assert refused['state'] == 'failed', refused
    assert (await server.model_info())['result']['entity_count'] == 0
    checks['no_op_cannot_undo_previous_work'] = True

    # User Ruby locals must not clobber the dispatcher (q, path, status, result, error, job_id, model ops).
    shadow = await server.execute_ruby(**binding, code=(
        'q = [1]; path = 2; status = 3; result = 4; error = 5; job_id = 6; commits_before = 7\n'
        'g = model.entities.add_group; g.entities.add_cpoint([0,0,0]); q.length'))
    assert shadow['state'] == 'completed' and shadow['result']['value'] == 1, shadow
    undone = await server.undo(**binding, edit_job_id=shadow['job_id'])
    assert undone['state'] == 'completed', undone
    assert (await server.model_info())['result']['entity_count'] == 0
    checks['script_locals_isolated_and_undoable'] = True
    # A failing script and a non-JSON result both roll back their geometry.
    for code in ('model.entities.add_group.entities.add_cpoint([0,0,0]); raise "boom"',
                 'model.entities.add_group.entities.add_cpoint([0,0,0]); Float::NAN'):
        bad = await server.execute_ruby(**binding, code=code)
        assert bad['state'] == 'failed', bad
        assert (await server.model_info())['result']['entity_count'] == 0
    checks['failed_script_rolled_back'] = True

    # Test the durable dispatcher itself: expired/session-stale requests never run.
    for label, changes in [('expired', {'expires_at': time.time() - 1}), ('old_session', {'bridge_session': 'old'})]:
        job = uuid.uuid4().hex
        q = {'job_id': job, 'action': 'ruby', 'created_at': time.time(), 'expires_at': time.time()+30,
             'bridge_session': info['session_id'], **binding, 'code': 'model.entities.add_group', 'operation_name': label, **changes}
        server.atomic_json(server.SPOOL / f'{job}.request.json', q)
        for _ in range(50):
            result = server.job_record(job)
            if result['state'] == 'failed': break
            await asyncio.sleep(.1)
        assert result['state'] == 'failed', result
        checks[label + '_rejected'] = True
    # Duplicate of a completed edit must not re-execute.
    job = edit['job_id']
    claimed = server.read_json(server.SPOOL / f'{job}.running.json')
    server.atomic_json(server.SPOOL / f'{job}.request.json', claimed)
    for _ in range(50):
        if (server.SPOOL / f'{job}.request.json.duplicate').exists(): break
        await asyncio.sleep(.1)
    assert (server.SPOOL / f'{job}.request.json.duplicate').exists()
    assert (await server.model_info())['result']['entity_count'] == 0
    checks['completed_command_not_replayed'] = True
    saved = await server.save_model(**binding, output_path=str(expected), overwrite=True)
    assert saved['state'] == 'completed'
    (server.ROOT / 'var/tests/live-safety-report.json').write_text(json.dumps(checks, indent=2))
    print(json.dumps(checks, indent=2))


if __name__ == '__main__':
    asyncio.run(main())
