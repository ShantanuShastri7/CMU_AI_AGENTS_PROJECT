"""Deterministic plumbing demo ONLY; no claims about real benchmark accuracy."""
import json


def respond(payload: dict, role: str):
    messages = payload['messages']
    if role != 'reader':
        raise ValueError('Mock supports structured fixture ingestion and rule planning only')
    user = next(json.loads(m['content']) for m in messages if m['role'] == 'user')
    tools = [m for m in messages if m['role'] == 'tool']
    if payload.get('tools') and not tools:
        plan = user['query_plan']
        message = {'role': 'assistant', 'content': None, 'tool_calls': [
            {'id': 'offline-read', 'type': 'function', 'function': {'name': 'memory_search',
             'arguments': json.dumps({'query': user['question'], 'mode': plan['mode'], 'as_of': plan['as_of']})}}]}
        finish = 'tool_calls'
    else:
        memory = tools[-1]['content'] if tools else user.get('memory', '')
        rows = []
        for line in memory.split('\n\n'):
            try:
                row = json.loads(line)
                if 'value' in row and row.get('operation') != 'retract':
                    rows.append(row)
            except json.JSONDecodeError:
                pass
        message = {'role': 'assistant', 'content': rows[0]['value'] if rows else "I don't know"}
        finish = 'stop'
    return {'choices': [{'message': message, 'finish_reason': finish}]}
