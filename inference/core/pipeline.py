"""Full profile, routing, expert scores and model-generated overall score."""
import json
from pathlib import Path
from .client import validate
from .prompt_loader import LANGUAGES, detect_prompt_language, load_expert_prompts

ROOT = Path(__file__).resolve().parents[1]


def score_schema(fields):
    properties = {}
    for k in fields:
        numeric = {'type': 'integer', 'minimum': 0, 'maximum': 100}
        properties[k] = ({'anyOf': [numeric, {'type': 'string', 'enum': ['NA']}]}
                         if k in ('prostate_ca', 'bph') else numeric)
    return {'type': 'object', 'properties': properties,
            'required': list(fields), 'additionalProperties': False}


class Pipeline:
    def __init__(self, root=ROOT, mode="all-information", prompt_language="auto"):
        if mode not in ("all-information", "diet-only"):
            raise ValueError("Unsupported scoring mode: " + mode)
        self.mode = mode
        if prompt_language not in LANGUAGES:
            raise ValueError("prompt_language must be auto, en or zh")
        self.prompt_language = prompt_language
        self.root = root
        self.manifest = {e['system']: e for e in json.loads((root/'prompts/manifest.json').read_text())['experts']}
        self.systems = list(self.manifest)
        self.prompt_sets = {}
        languages = ('en', 'zh') if prompt_language == 'auto' else (prompt_language,)
        for language in languages:
            prompt_root = root/'prompts' if language == 'en' else root/'prompts/zh'
            overall_file = ('overall_aggregation_diet_only.txt' if mode == 'diet-only'
                            else f'overall_aggregation_{language}.txt')
            self.prompt_sets[language] = {
                'experts': load_expert_prompts(prompt_root, self.manifest, mode, language),
                'router': (prompt_root/'router.txt').read_text(encoding='utf-8'),
                'overall': (prompt_root/overall_file).read_text(encoding='utf-8'),
            }
        self.overall_fields = ['overall_score']
        self.routing_schema = json.loads((root/'core/routing_schema.json').read_text())
        if set(self.routing_schema['properties']['selected_experts']['items']['enum']) != set(self.systems):
            raise ValueError('Router and expert lists differ')

    def run(self, eid, text, client):
        language = detect_prompt_language(text) if self.prompt_language == 'auto' else self.prompt_language
        prompts = self.prompt_sets[language]
        trace = []
        def call(prompt, content, schema, stage):
            result, record = client.call(prompt, content, schema, stage)
            validate(result, schema)
            trace.append(record)
            return result
        selected = call(prompts['router'], text, self.routing_schema, 'routing')['selected_experts']
        experts = {}
        input_heading = '输入：' if language == 'zh' else 'Input:'
        for system in self.systems:
            role, body = prompts['experts'][system].split(input_heading, 1)
            before, after = body.split('{participant_profile}', 1)
            content = input_heading + before + text + after
            experts[system] = call(role.strip(), content,
                                   score_schema(self.manifest[system]['output_fields']),
                                   'expert_' + system)
        selected_scores = [{'system': k, 'score': experts[k][k]} for k in selected]
        # Fill the template once; never substitute placeholders inside participant data.
        prefix, rest = prompts['overall'].split('{input}', 1)
        middle, suffix = rest.split('{selected_expert_scores}', 1)
        content = (prefix + text.strip() + middle
                   + json.dumps(selected_scores, ensure_ascii=False) + suffix)
        overall_role = ('You are a nutrition expert evaluating dietary information only.'
                        if self.mode == 'diet-only' else 'You are a nutrition expert for personal overall diet assessment.')
        if language == 'zh':
            overall_role = ('你是一位仅依据饮食信息进行评估的营养专家。' if self.mode == 'diet-only'
                            else '你是一位负责个体整体饮食评估的营养专家。')
        final = call(overall_role,
                     content, score_schema(self.overall_fields), 'aggregation')[self.overall_fields[0]]
        return {'eid':str(eid),'final_score':final,
                'selected_experts':selected,
                'expert_results':experts,'calls':trace}
