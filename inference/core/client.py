"""OpenAI-compatible JSON requests with strict local validation and retries."""
import json
import os
import time
import urllib.request


def validate(value, schema):
    if 'anyOf' in schema:
        for option in schema['anyOf']:
            try:
                validate(value, option)
                return
            except ValueError:
                pass
        raise ValueError('Value does not match any allowed schema')
    kind = schema.get('type')
    if kind == 'object':
        if not isinstance(value, dict):
            raise ValueError('Expected JSON object')
        properties = schema['properties']
        if set(schema.get('required', [])) - set(value):
            raise ValueError('Missing required fields')
        if schema.get('additionalProperties') is False and set(value) - set(properties):
            raise ValueError('Unexpected fields')
        for k, v in value.items():
            if k in properties: validate(v, properties[k])
    elif kind == 'integer':
        if type(value) is not int or not schema.get('minimum', value) <= value <= schema.get('maximum', value):
            raise ValueError('Invalid integer score')
    elif kind == 'string':
        if not isinstance(value, str) or len(value.strip()) < schema.get('minLength', 0):
            raise ValueError('Invalid text field')
        if 'enum' in schema and value not in schema['enum']:
            raise ValueError('Unknown expert')
    elif kind == 'array':
        if not isinstance(value, list) or not schema.get('minItems',0) <= len(value) <= schema.get('maxItems',len(value)):
            raise ValueError('Invalid expert selection')
        if schema.get('uniqueItems') and len(value) != len(set(value)):
            raise ValueError('Duplicate experts')
        for item in value: validate(item, schema['items'])


class Client:
    def __init__(self, config):
        self.config = config

    def call(self, prompt, text, schema, stage):
        c = self.config
        payload = {'model': c['model'], 'messages': [
            {'role': 'system', 'content': prompt}, {'role': 'user', 'content': text}],
            'response_format': {'type': 'json_schema', 'json_schema': {
                'name': stage, 'strict': True, 'schema': schema}},
            'temperature': c['temperature'], 'seed': c['seed'], 'top_p': c['top_p'],
            'max_tokens': c['max_tokens'], 'top_k': -1, 'min_p': 0.0,
            'repetition_penalty': 1.0, 'presence_penalty': 0.0, 'frequency_penalty': 0.0}
        if stage == 'routing':
            payload['response_format'] = {'type': 'json_object'}
        if c.get('reasoning_effort'): payload['reasoning_effort'] = c['reasoning_effort']
        for attempt in range(c['retries'] + 1):
            try:
                req = urllib.request.Request(c['base_url'].rstrip('/')+'/chat/completions',
                    data=json.dumps(payload).encode(), headers={
                        'Content-Type': 'application/json',
                        'Authorization': 'Bearer '+os.environ.get('OPENAI_API_KEY','EMPTY')})
                with urllib.request.urlopen(req, timeout=c['timeout']) as response:
                    body = json.load(response)
                choice = body['choices'][0]
                if choice.get('finish_reason') == 'length':
                    raise ValueError('Response truncated; increase max_tokens')
                raw = choice['message']['content']
                result = json.loads(raw)
                validate(result, schema)
                return result, {'stage': stage, 'response': result, 'raw_response': raw,
                                'usage': body.get('usage'), 'attempts': attempt+1}
            except Exception as exc:
                if attempt == c['retries']:
                    raise RuntimeError(f'{stage}: {exc}') from exc
                time.sleep(min(2**attempt, 8))
