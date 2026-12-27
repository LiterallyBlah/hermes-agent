"""Apply the owner's busy preference to an already durable ACP admission."""
from hermes_cli.gateway_client import GatewayClientError, GatewayRPCError


async def steer_busy_prompt(agent, client, session_id, input_id, receipt, text, attachments):
    """Transfer only plain text; refusals leave the same admission to run normally.

    ``text`` is what the editor typed, so an explicit ``/steer`` is still recognisable here.
    Transport failures propagate through submit's retained retry identity. Never submit
    replacement text: a lost steer acknowledgement may already have transferred it.
    """
    if (receipt.get('status') != 'queued' or not receipt.get('admission_id') or attachments
            or not text.strip() or input_id in agent._pending_cancel_inputs):
        return receipt
    command = text.lstrip().split(None, 1)[0].lower()
    if command.startswith('/') and command != '/steer':
        return receipt
    if command != '/steer':
        try:
            config = await client.rpc('config.get', session_id=session_id, key='busy')
        except GatewayClientError:
            # This read cannot have transferred anything; retain the admitted prompt rather
            # than failing work over an optional preference read.
            return receipt
        if config.get('value') != 'steer' or input_id in agent._pending_cancel_inputs:
            return receipt
    try:
        return await client.rpc('prompt.steer_queued', session_id=session_id,
                                admission_id=receipt['admission_id'])
    except GatewayRPCError:
        # Older owners, an unavailable agent or a drain/settlement race: the owner
        # retains the admission and its completion, whether queued or transferred.
        return receipt
