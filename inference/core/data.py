from pathlib import Path
import pandas as pd

def normalize_eid(value) -> str:
    return str(value).removesuffix(".0")

def read_cohort(path: Path, limit: int | None) -> pd.DataFrame:
    if limit is not None and limit < 1:
        raise ValueError("--limit must be positive")
    columns = ["n_eid", "Combined Text"]
    suffix = path.suffix.lower()
    if suffix in {".xlsx", ".xls", ".xlsm"}:
        cohort = pd.read_excel(path, usecols=columns, nrows=limit)
    elif suffix == ".csv":
        cohort = pd.read_csv(path, usecols=columns, nrows=limit)
    elif suffix == ".tsv":
        cohort = pd.read_csv(path, sep="\t", usecols=columns, nrows=limit)
    else:
        raise ValueError("--input must be .xlsx, .xls, .xlsm, .csv, or .tsv")

    if cohort["n_eid"].isna().any() or cohort["n_eid"].duplicated().any():
        raise ValueError("input n_eid must be non-missing and unique")
    if cohort["Combined Text"].isna().any():
        raise ValueError("input Combined Text must be non-missing")
    cohort = cohort[columns].copy()
    cohort['n_eid'] = cohort['n_eid'].map(normalize_eid)
    if cohort.empty or cohort['n_eid'].duplicated().any():
        raise ValueError('input must be nonempty with unique normalized IDs')
    if not cohort['Combined Text'].map(lambda x: isinstance(x, str) and bool(x.strip())).all():
        raise ValueError('input text must be nonblank strings')
    return cohort
