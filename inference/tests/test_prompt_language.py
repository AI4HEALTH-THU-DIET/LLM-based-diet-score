import csv
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.config import validate
from core.client import validate as validate_response
from core.pipeline import Pipeline
from core.prompt_loader import detect_prompt_language


class RecordingClient:
    def __init__(self):
        self.calls = []

    def call(self, prompt, content, schema, stage):
        self.calls.append((stage, prompt, content))
        if stage == 'routing':
            result = {'selected_experts': ['cancer', 'blood']}
        else:
            result = {key: ('NA' if key in ('prostate_ca', 'bph') else 75)
                      for key in schema['properties']}
        return result, {'stage': stage}


class PromptLanguageTests(unittest.TestCase):
    def test_routing_selection_contract(self):
        pipeline = Pipeline()
        schema = pipeline.routing_schema
        for selection in ([pipeline.systems[0]], pipeline.systems):
            validate_response({'selected_experts': selection}, schema)
        for response in (
            {'selected_experts': []},
            {'selected_experts': ['unknown']},
            {'selected_experts': ['blood', 'blood']},
            {'selected_experts': ['blood'], 'routing_scores': {}},
            {'routing_scores': {}},
        ):
            with self.subTest(response=response), self.assertRaises(ValueError):
                validate_response(response, schema)

    def assert_run_language(self, pipeline, text, language):
        client = RecordingClient()
        result = pipeline.run('sample', text, client)
        self.assertEqual(len(client.calls), 15)
        self.assertEqual([stage for stage, _, _ in client.calls].count('routing'), 1)
        self.assertNotIn('selection', [stage for stage, _, _ in client.calls])
        self.assertNotIn('routing_scores', result)
        self.assertEqual(result['final_score'], 75)
        self.assertEqual(result['selected_experts'], ['cancer', 'blood'])
        self.assertEqual(result['expert_results']['cancer']['prostate_ca'], 'NA')
        self.assertEqual(result['expert_results']['genito']['bph'], 'NA')
        for stage, prompt, content in client.calls:
            self.assertEqual(detect_prompt_language(prompt), language, stage)
            self.assertNotRegex(prompt, r'\{(?:input_scope|task_definition|assessment_basis|task_plugin|background_support|output_schema)\}')
            if stage == 'routing':
                self.assertEqual(content, text)
            if stage.startswith('expert_'):
                heading = '输入：' if language == 'zh' else 'Input:'
                background = '背景知识：' if language == 'zh' else 'Background knowledge:'
                intro = '以下是该参与者的信息：' if language == 'zh' else 'Below is the participant’s information:'
                self.assertTrue(content.startswith(heading + '\n' + intro + '\n' + text + '\n\n' + background))
                self.assertNotIn(text, prompt)
                self.assertEqual(content.count(text), 1)
        self.assertIn(text.strip(), client.calls[-1][2])
        self.assertIn('[{"system": "cancer", "score": 75}, {"system": "blood", "score": 75}]', client.calls[-1][2])
        if language == 'zh':
            self.assertIn('通过路由选中的相关系统专家', client.calls[-1][2])

    def test_auto_detection(self):
        for text, expected in [('Wholemeal bread: 2 slices', 'en'), ('饮食：米饭', 'zh'),
                               ('BMI: 25；蔬菜：1份', 'zh'), ('飲食：蔬菜', 'zh'),
                               ('123 NA', 'en')]:
            self.assertEqual(detect_prompt_language(text), expected)

    def test_all_sample_cases_in_both_modes(self):
        for mode in ('all-information', 'diet-only'):
            pipeline = Pipeline(mode=mode)
            for language in ('en', 'zh'):
                with (ROOT.parent/f'data/sample_cases_{language}.csv').open(encoding='utf-8-sig', newline='') as f:
                    for row in csv.DictReader(f):
                        with self.subTest(mode=mode, language=language, eid=row['n_eid']):
                            # Exercise prompt dispatch using fixtures, without model requests.
                            self.assert_run_language(pipeline, row['Combined Text'], language)

    def test_explicit_language_overrides_detection(self):
        self.assert_run_language(Pipeline(prompt_language='zh'), 'Rice: 1 bowl', 'zh')
        self.assert_run_language(Pipeline(prompt_language='en'), '米饭：1碗', 'en')

    def test_mixed_language_concurrent_runs(self):
        pipeline = Pipeline()
        cases = [('米饭：1碗', 'zh'), ('Rice: 1 bowl', 'en')] * 10
        with ThreadPoolExecutor(max_workers=8) as pool:
            jobs = [pool.submit(self.assert_run_language, pipeline, text, lang) for text, lang in cases]
            for job in jobs:
                job.result()

    def test_input_placeholder_text_is_preserved(self):
        self.assert_run_language(Pipeline(), '饮食：{input} {selected_expert_scores} {participant_profile} {assessment_basis}', 'zh')

    def test_background_and_task_structure_in_both_modes(self):
        for language in ('en', 'zh'):
            prompt_root = ROOT/'prompts' if language == 'en' else ROOT/'prompts/zh'
            headings = ('Input:', 'Background knowledge:', 'Task Definition:', 'Return JSON only:') if language == 'en' else ('输入：', '背景知识：', '任务定义：', '仅返回JSON：')
            for mode in ('all-information', 'diet-only'):
                pipeline = Pipeline(mode=mode, prompt_language=language)
                for system, prompt in pipeline.prompt_sets[language]['experts'].items():
                    background = (prompt_root/f'plugins/{mode}/background/{system}.txt').read_text().strip()
                    self.assertIn(background, prompt)
                    self.assertEqual(prompt.count(headings[1]), 1)
                    positions = [prompt.index(h) for h in headings]
                    self.assertEqual(positions, sorted(positions))
                    self.assertNotIn('Scoring:' if language == 'en' else '评分：', prompt)

    def test_invalid_language_is_rejected(self):
        config = json.loads((ROOT/'config.example.json').read_text())
        config['prompt_language'] = 'invalid'
        with self.assertRaisesRegex(ValueError, 'prompt_language'):
            validate(config)
        with self.assertRaisesRegex(ValueError, 'prompt_language'):
            Pipeline(prompt_language='invalid')


if __name__ == '__main__':
    unittest.main()
