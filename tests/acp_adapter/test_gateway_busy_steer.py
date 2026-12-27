"""Busy=steer transfers this ACP prompt's durable row, without replacing a turn."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import acp
import pytest

from acp_adapter.gateway_busy import steer_busy_prompt
from acp_adapter.gateway_server import GatewayACPAgent
from gateway.session_controls import AuthorityConnection
from hermes_cli.gateway_client import GatewayClientError, GatewayRPCError
from tests.acp_adapter.test_gateway_submit_retry import Wire
from tests.gateway.test_prompt_queued_controls import Turn, interactive
from tests.gateway.test_session_authority_cancel_settlement import _authority, _submit
from tests.waiting import async_wait_until


@pytest.mark.asyncio
@pytest.mark.parametrize('lost_ack', [None, 'prompt.submit', 'prompt.steer_queued'])
@pytest.mark.parametrize('prompt_text', ['status please', '/steer status please'])
async def test_busy_prompt_transfers_once_and_retries_exact_admission(tmp_path, monkeypatch, lost_ack, prompt_text):
    db, authority = _authority(tmp_path, monkeypatch)
    interactive(db, source='acp')
    authority.sessions['s'].busy_input_mode = 'queue' if prompt_text.startswith('/steer') else 'steer'
    turn = Turn(monkeypatch)
    wire = Wire(asyncio.get_running_loop())
    wire.lose_ack = False
    wire.viewer = AuthorityConnection(authority, wire, {'user_id': 'human'})
    agent = GatewayACPAgent()
    agent._gateway, agent._conn = wire, AsyncMock()
    # The bridge is already attached; exercise admission and settlement, not session creation.
    wire.viewer.subscriptions['s'] = 'attached'
    authority.sessions['s'].event_stream.observers.add(wire.write)
    agent._snapshots['s'] = {}
    agent._aliases['editor'] = 's'
    calls, lose = [], lost_ack
    original = wire.rpc

    async def rpc(method, **params):
        nonlocal lose
        calls.append((method, params))
        result = await original(method, **params)
        if method == lose:
            lose = None
            raise GatewayClientError('lost acknowledgement')
        return result
    wire.rpc = rpc
    agent._event_task = asyncio.create_task(agent._events())
    task = None
    try:
        await _submit(authority, 'notification')
        await asyncio.wait_for(turn.claimed.wait(), 5)
        if lost_ack:
            with pytest.raises(GatewayClientError, match='lost acknowledgement'):
                await agent.prompt([acp.text_block(prompt_text)], 'editor')
        task = asyncio.create_task(agent.prompt([acp.text_block(prompt_text)], 'editor'))
        await async_wait_until(lambda: turn.agent.steers == ['status please'], timeout=5,
                               what='the follow-up reached the active agent')
        assert not task.done(), 'a transfer must wait for the receiving turn to settle'
        submits = [p for m, p in calls if m == 'prompt.submit']
        assert len({p['input_id'] for p in submits}) == 1
        rows = db.admissions.list(session_id='s', pending_only=False)
        ours = next(row for row in rows if row.payload['text'] == 'status please')
        assert all(p == {'session_id': 's', 'admission_id': ours.admission_id}
                   for m, p in calls if m == 'prompt.steer_queued')
        turn.release.set()
        assert (await asyncio.wait_for(task, 5)).stop_reason == 'end_turn'
        await asyncio.wait_for(authority.sessions['s'].task, 5)
        assert turn.ran == ['notification'] and turn.agent.steers == ['status please']
        rows = db.admissions.list(session_id='s', pending_only=False)
        assert len(rows) == 2 and rows[-1].outcome == 'steered'
        assert not any(m in {'session.interrupt', 'session.steer', 'prompt.cancel'} for m, _ in calls)
    finally:
        turn.release.set()
        if task and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        agent._event_task.cancel()
        await asyncio.gather(agent._event_task, return_exceptions=True)
        await wire.viewer.close()
        if authority.sessions['s'].task:
            await asyncio.gather(authority.sessions['s'].task, return_exceptions=True)
        db.close()


@pytest.mark.asyncio
@pytest.mark.parametrize('text,attachments,status', [
    ('/queue later', [], 'queued'), (' /queue later', [], 'queued'),
    ('hello', [{'kind': 'image'}], 'queued'),
    ('hello', [], 'started'), ('hello', [], 'terminal'), (' ', [], 'queued'),
])
async def test_only_plain_queued_text_reads_busy_config(text, attachments, status):
    client = AsyncMock()
    receipt = {'admission_id': 'ours', 'status': status}
    agent = SimpleNamespace(_pending_cancel_inputs=set())
    assert await steer_busy_prompt(agent, client, 's', 'i', receipt, text, attachments) is receipt
    client.rpc.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('mode', ['queue', 'interrupt', None])
async def test_other_busy_modes_do_not_interrupt_or_transfer(mode):
    client = AsyncMock()
    client.rpc.return_value = {'value': mode}
    receipt = {'admission_id': 'ours', 'status': 'queued'}
    result = await steer_busy_prompt(SimpleNamespace(_pending_cancel_inputs=set()), client, 's', 'i', receipt, 'hi', [])
    assert result is receipt
    client.rpc.assert_awaited_once_with('config.get', session_id='s', key='busy')


@pytest.mark.asyncio
@pytest.mark.parametrize('method,reason', [
    ('config.get', 'method_not_found'), ('prompt.steer_queued', 'method_not_found'),
    ('prompt.steer_queued', 'session_idle'), ('prompt.steer_queued', 'admission_started'),
    ('prompt.steer_queued', 'steer_unavailable'), ('prompt.steer_queued', 'unsupported_control'),
    ('prompt.steer_queued', 'permission_denied'),
])
async def test_refusals_keep_the_durable_admission(method, reason):
    client = AsyncMock()
    async def rpc(verb, **params):
        if verb == method:
            raise GatewayRPCError(reason)
        return {'value': 'steer'}
    client.rpc.side_effect = rpc
    receipt = {'admission_id': 'ours', 'status': 'queued'}
    result = await steer_busy_prompt(SimpleNamespace(_pending_cancel_inputs=set()), client, 's', 'i', receipt, 'hi', [])
    assert result is receipt
    assert all(call.args[0] in {'config.get', 'prompt.steer_queued'} for call in client.rpc.await_args_list)


@pytest.mark.asyncio
async def test_failed_preference_read_keeps_the_already_admitted_prompt():
    client = AsyncMock()
    client.rpc.side_effect = GatewayClientError('preference read lost')
    receipt = {'admission_id': 'ours', 'status': 'queued'}
    result = await steer_busy_prompt(SimpleNamespace(_pending_cancel_inputs=set()), client, 's', 'i', receipt, 'hi', [])
    assert result is receipt
    client.rpc.assert_awaited_once_with('config.get', session_id='s', key='busy')


@pytest.mark.asyncio
@pytest.mark.parametrize('during_config', [False, True])
async def test_stop_before_transfer_leaves_cancel_for_exact_admission(during_config):
    agent = SimpleNamespace(_pending_cancel_inputs=set() if during_config else {'i'})
    client = AsyncMock()
    async def rpc(method, **params):
        agent._pending_cancel_inputs.add('i')
        return {'value': 'steer'}
    client.rpc.side_effect = rpc
    receipt = {'admission_id': 'ours', 'status': 'queued'}
    assert await steer_busy_prompt(agent, client, 's', 'i', receipt, 'hi', []) is receipt
    assert 'i' in agent._pending_cancel_inputs
    assert all(call.args[0] == 'config.get' for call in client.rpc.await_args_list)
