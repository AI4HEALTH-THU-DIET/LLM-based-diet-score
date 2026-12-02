import math
import re

REQUIRED = ('input','base_url','model','output_dir','run_name','workers','temperature','seed','top_p','max_tokens','timeout','retries')

def validate(c):
    if c.get("prompt_language", "auto") not in ("auto", "en", "zh"):
        raise ValueError("prompt_language must be auto, en or zh")
    if c.get("mode", "all-information") not in ("all-information", "diet-only"):
        raise ValueError("mode must be all-information or diet-only")
    missing = [k for k in REQUIRED if c.get(k) is None or c.get(k) == '']
    if missing:
        raise ValueError('Fill configuration fields: ' + ', '.join(missing))
    for k in ('input','base_url','model','output_dir','run_name'):
        if not isinstance(c[k], str) or not c[k].strip():
            raise ValueError('Expected nonempty string: ' + k)
    for k in ('workers','max_tokens','timeout'):
        if type(c[k]) is not int or c[k] < 1:
            raise ValueError('Expected positive integer: ' + k)
    for k in ('seed','retries'):
        if type(c[k]) is not int or c[k] < 0:
            raise ValueError('Expected nonnegative integer: ' + k)
    if c['seed'] >= 2**31:
        raise ValueError('seed must be less than 2**31')
    for k, low, high in [('temperature',0,2),('top_p',0,1)]:
        if type(c[k]) not in (int,float) or not math.isfinite(c[k]) or not low <= c[k] <= high:
            raise ValueError('Invalid ' + k)
    if c['top_p'] == 0:
        raise ValueError('top_p must be greater than zero')
    if c.get('limit') is not None and (type(c['limit']) is not int or c['limit'] < 1):
        raise ValueError('limit must be null or a positive integer')
    if c.get('reasoning_effort') not in (None,'low','medium','high'):
        raise ValueError('reasoning_effort must be null, low, medium or high')
    if not re.fullmatch(r'[\w.-]+',c['run_name']) or c['run_name'] in ('.','..'):
        raise ValueError('run_name must be a simple directory name')
    if not c['base_url'].startswith(('http://','https://')) or c['base_url'].rstrip('/').endswith('/chat/completions'):
        raise ValueError('base_url must be an HTTP(S) API base, usually ending in /v1')
