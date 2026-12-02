# UKB preprocessing: five cases

Inputs: `personal_5_cases.csv` (personal information and family history), `health_5_cases.csv` (examination and laboratory measurements), and `diet_5_cases.csv` (diet).

Run from the repository root with Python 3; no additional packages are required:

```bash
python3 data_preprocessing/run_preprocessing.py
```

Or run the steps separately:

```bash
python3 data_preprocessing/1_merge_tables.py
python3 data_preprocessing/2_decode_values.py
python3 data_preprocessing/3_create_cases.py
```

1. Join the three tables by `n_eid`, keeping matching participants, and write `1_merged.csv`.
2. Decode personal-information codes using `schema.json` and write `2_decoded.csv`. Dietary values in the supplied inputs are already decoded. For coded dietary inputs, pass `--codebook dictionary.csv` with columns `field_id,Coding,Meaning`. Unmapped values are preserved.
3. Group fields and write `cases.csv` with `n_eid` and `Combined Text` (five cases).
