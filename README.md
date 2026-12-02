# LLM-based diet score framework and inference sample

This repository provides all-information and diet-only dietary scoring samples using Llama 3 70B, a five-case UKB preprocessing example, downstream analysis code, and demonstration data.

## Repository structure

```text
llm-based-diet-score/
├── README.md
├── inference/          # Inference code, prompts, configuration, deployment, dependencies
├── data/               # Sample inputs and recorded outputs
├── assets/             # Project figures
├── data_preprocessing/ # UKB CSV-to-text example (five cases)
└── main_analysis/      # Statistical analysis scripts
```

## Run the sample

From the repository root:

```bash
cd inference
python3 -m pip install -r requirements.txt
bash run.sh --check
bash run.sh --mode all-information
bash run.sh --mode diet-only --input /path/to/prepared_diet_only.csv
```

Set the API endpoint and model alias in [inference/config.example.json](inference/config.example.json). The default input is the five-participant CSV in data/. See [inference/README.md](inference/README.md) for scoring, deployment, configuration and output details.

The demonstration calls all 13 experts to show every system score, for 15 model calls per participant before retries. To compute only the overall score, run the experts selected for that participant by the router. With k selected experts, this takes k + 2 calls (one routing call, k expert calls and one aggregation call). The CSV and JSONL files in `data/result/` contain scores for the five sample cases.

## Framework illustrations and sample data

[![Main Picture](assets/Main%20Picture.png)](assets/Main%20Picture.pdf)

Sample inputs: [English CSV](data/sample_cases_en.csv) and [Chinese CSV](data/sample_cases_zh.csv). Compact English and Chinese JSONL results are under [data/result/](data/result/).



Use `--mode all-information` with complete participant profiles, or `--mode diet-only --input /path/to/prepared_diet_only.csv` with an already prepared dietary-only table. Input text is passed through without section filtering. Shared expert templates are composed with the selected mode plugin; scoring and aggregation use the same pipeline. Results are saved separately under `inference/results/<mode>/<run_name>/scores.xlsx`.
