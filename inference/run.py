#!/usr/bin/env python3
"""Run five-case scoring and export one score workbook per run."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
from pathlib import Path
import pandas as pd
from core.client import Client
from core.data import read_cohort
from core.pipeline import Pipeline
from core.config import validate
from core.prompt_loader import detect_prompt_language

ROOT = Path(__file__).resolve().parent


def execute(config_file, check=False, mode=None, input_file=None, prompt_language=None):
    config_file = Path(config_file).resolve()
    c = json.loads(config_file.read_text())
    c["mode"] = mode or c.get("mode", "all-information")
    c["prompt_language"] = prompt_language or c.get("prompt_language", "auto")
    if input_file is not None:
        c["input"] = str(Path(input_file).expanduser().resolve())
    validate(c)
    for key in ['input', 'output_dir']:
        path = Path(c[key]).expanduser()
        c[key] = str((config_file.parent/path).resolve() if not path.is_absolute() else path.resolve())
    cohort = read_cohort(Path(c['input']), c.get('limit'))
    pipeline = Pipeline(mode=c['mode'], prompt_language=c['prompt_language'])
    if check:
        languages = sorted({detect_prompt_language(text) for text in cohort['Combined Text']}) if c['prompt_language'] == 'auto' else [c['prompt_language']]
        print(f"Mode: {c['mode']}; prompt languages: {', '.join(languages)}; participants: {len(cohort)}; output: scores.xlsx; routed score column: overall")
        return
    dest = Path(c['output_dir'])/c['mode']/c['run_name']
    # Keep each run directory limited to the single requested score file.
    if dest.exists() and any(dest.iterdir()):
        raise ValueError('Output directory is not empty. Choose a new run_name to avoid overwriting results.')
    dest.mkdir(parents=True, exist_ok=True)
    records = {}
    errors = []
    with ThreadPoolExecutor(max_workers=c['workers']) as pool:
        jobs = {pool.submit(pipeline.run, str(eid), text, Client(c)): str(eid)
                for eid, text in cohort.itertuples(index=False, name=None)}
        for future in as_completed(jobs):
            eid = jobs[future]
            try:
                result = future.result()
                row = {'eid': eid, 'overall': result['final_score']}
                row.update({system: result['expert_results'][system][system] for system in pipeline.systems})
                records[eid] = row
            except Exception as exc:
                errors.append(eid)
                print(f"FAILED {eid}: {exc}", flush=True)
            print(f"completed={len(records)}/{len(cohort)} failed={len(errors)}", flush=True)
    fields = ['eid', 'overall'] + pipeline.systems
    # Failed cases retain their ID and blank scores.
    rows = [records.get(str(eid), {'eid': str(eid)}) for eid in cohort.n_eid]
    pd.DataFrame(rows, columns=fields).to_excel(dest/'scores.xlsx', index=False)
    print('Saved: '+str(dest/'scores.xlsx'))
    if errors:
        raise RuntimeError(f"{len(errors)} cases failed; their scores are blank. See terminal errors.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=ROOT/'config.example.json')
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--mode', choices=['all-information', 'diet-only'])
    parser.add_argument('--input', type=Path, help='Prepared input table; passed through without section filtering')
    parser.add_argument('--prompt-language', choices=['auto', 'en', 'zh'], help='Prompt language; auto detects each participant profile (default)')
    args = parser.parse_args()
    execute(args.config, args.check, args.mode, args.input, args.prompt_language)

if __name__ == '__main__': main()
