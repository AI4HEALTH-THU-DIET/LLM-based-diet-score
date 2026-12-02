# Multi-agent inference sample

This directory supports two scoring modes: all-information for personalized assessment, and diet-only for assessment using dietary information alone. Both modes use the same routing, expert scoring and overall aggregation workflow.

## Run

From this directory, install the client dependencies, set your API address and model alias in config.example.json, and run:

```bash
python3 -m pip install -r requirements.txt
bash run.sh --check
bash run.sh --mode all-information
bash run.sh --mode diet-only --input /path/to/prepared_diet_only.csv
```

The default input is ../data/sample_cases_en.csv. Input tables must contain n_eid and Combined Text. CSV, TSV and Excel files are supported. Configure input and output_dir relative to the configuration file. The default model alias is llama3-70b. OPENAI_API_KEY can be supplied as an environment variable if the server requires it.

## Workflow

The demonstration runs all 13 experts so the output includes every system score. This takes 15 model calls per participant before retries. When only the overall score is needed, run the k experts selected for that participant by the router, then aggregate their scores. This takes k + 2 calls before retries.

1. The routing model receives one participant profile, assesses expert relevance and information overlap, and returns only selected_experts in one call. It uses the 13-expert list and their scopes, with no predefined expert groups or fixed selection threshold.
2. In the demonstration, each of the 13 experts produces system and disease scores.
3. The aggregation model reads the participant profile and the selected experts’ system scores, labeled by system. It returns an integer from 0 to 100 in `overall_score`, exported as `overall`.

Routing, expert scoring and aggregation use the same model endpoint and inference settings.

## Files

- run.py: data loading, concurrent execution and score export.
- core/client.py: model API requests, JSON validation and retry.
- core/pipeline.py: routing, expert scoring and overall score aggregation.
- core/data.py: input table checks.
- core/config.py: configuration validation.
- core/routing_schema.json: required routing output structure.
- prompts/router.txt and overall_aggregation_en.txt / overall_aggregation_diet_only.txt: combined routing/selection and overall prompts.
- core/prompt_loader.py: shared expert template and mode-plugin composition.
- prompts/expert_templates/: 13 English expert templates.
- prompts/zh/: corresponding Chinese routing, expert templates, mode plugins and aggregation prompts.
- prompts/manifest.json: expert output fields.

Expert prompts follow this order: role, input, background knowledge, task definition, and output format. Shared expert templates define the assessment task and scoring requirements. Assessment basis and background knowledge are loaded from the selected mode's plugins. The input section inserts the participant's Combined Text directly through {participant_profile}. The role is sent as the system message; the input, background knowledge, task definition and output format are sent together as the user message. Both modes use background plugins: diet-only includes dietary mechanisms and disease-specific constraints; all-information also includes personal health-context guidance. English and Chinese prompts use the same structure.

Files under prompts/plugins/<mode>/ (or prompts/zh/plugins/<mode>/ for Chinese):

- tasks/<system>.txt: the assessment basis inserted through {assessment_basis}: dietary information alone, or dietary information and health background.
- background/<system>.txt: the combined background knowledge.

Disease scores precede the system score in both the rendered JSON examples and API schemas. Each scoring mode has its own aggregation prompt.

## Outputs

Each language run exports one scores.xlsx with 15 columns: eid, overall (the overall score), and the 13 system scores. Disease-specific scores, routing details and raw responses are not exported. No checkpoint or resume is used. Failed cases retain their ID with blank scores and errors are printed to the terminal. Existing nonempty output directories are rejected.

The five all-information examples in `../data/result/` contain `id`, `input` and `raw_response`. The `raw_response` field contains the formatted scores.

## Deployment

Install requirements.txt in a Linux x86_64 environment using Python 3.10-3.12 for local vLLM deployment. The same requirements file includes client dependencies; on other platforms, server dependencies are skipped. Copy deployment.env.example to deployment.env, fill the local MODEL_PATH, then run:

```bash
bash deploy_vllm.sh deployment.env
```

All dependencies are listed in requirements.txt. Server pins include vLLM 0.8.5, torch 2.6.0 and transformers 4.51.3. Both example configurations set max_tokens to 4096. Increase `max_tokens` if responses are truncated.

## Shell entry point

`bash run.sh` uses config.example.json beside run.py. `bash run.sh --check` validates without model calls. Use `bash run.sh --config /path/to/config.json` for another configuration. All arguments are forwarded to run.py. Set `PYTHON_BIN=/path/to/python3` to select an environment. Dependencies must be installed before running; the launcher does not install packages or start the model server automatically.

## Run the sample inputs

English sample inputs:

```bash
bash run.sh --mode all-information
bash run.sh --mode diet-only --input /path/to/prepared_diet_only.csv
```

Chinese sample inputs:

```bash
bash run.sh --config config.zh.example.json
```

Both example configurations use `prompt_language: "auto"`. Each profile containing Han characters uses Chinese prompts; other profiles use English prompts. Mixed-language batches are supported. Override detection with `--prompt-language zh` or `--prompt-language en` (or set `prompt_language` in the configuration).

## Selecting a mode

Set mode in the configuration or override it with --mode all-information / --mode diet-only. Provide the appropriate prepared input table using --input or the configuration input field. No fields or sections are removed, inferred or converted by the inference code. For diet-only, supply dietary information only; for all-information, supply the complete participant profile. Both require n_eid and Combined Text columns. The bundled sample input contains full profiles.

Results are saved to <output_dir>/<mode>/<run_name>/scores.xlsx. Use a new run_name to repeat the same mode. --check validates input structure and prompt loading without model calls.
