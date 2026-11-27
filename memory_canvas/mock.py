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
        rows, raw = [], []
        for line in memory.split('\n\n'):
            try:
                row = json.loads(line)
                if 'value' in row and row.get('operation') != 'retract':
                    rows.append(row)
                elif 'text' in row:
                    raw.append(row)
            except json.JSONDecodeError:
                pass
        first = rows[0] if rows else raw[0] if raw else None
        text = first.get('value', first.get('text', '')) if first else "I don't know"
        system = messages[0]['content'] if messages and messages[0]['role'] == 'system' else ''
        if '"UNSURE:"' in system:
            # Tagged variants: doubt anything older than two weeks; ask if the prompt allows it.
            old = first is not None and (first.get('age_days') or 0) > 14
            text = (('CONFIRM: Is this still true: ' + text + '?') if old and '"CONFIRM:"' in system
                    else ('UNSURE: ' + text) if old else ('ANSWER: ' + text))
        message = {'role': 'assistant', 'content': text}
        finish = 'stop'
    return {'choices': [{'message': message, 'finish_reason': finish}]}
