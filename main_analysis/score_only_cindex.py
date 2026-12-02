from __future__ import annotations

import argparse
from math import erfc, hypot, sqrt
from pathlib import Path

import numpy as np
import pandas as pd
from lifelines.utils import concordance_index
from sklearn.model_selection import StratifiedKFold


def calculate(scores_path, master_path, output_path, id_col, score_cols, outcomes, folds, seed, lower_is_better=(), reference=None):
    if reference is not None and (reference not in score_cols or len(set(score_cols)) != len(score_cols)):
        raise ValueError("Specify a reference in a list of distinct score columns")
    scores = pd.read_csv(scores_path, encoding="utf-8-sig")
    master = pd.read_parquet(master_path)
    required_scores = [id_col, *score_cols]
    if missing := set(required_scores) - set(scores.columns):
        raise ValueError(f"评分表缺少列: {sorted(missing)}")
    if id_col not in master:
        raise ValueError(f"结局表缺少 ID 列: {id_col}")
    for frame in (scores, master):
        frame[id_col] = pd.to_numeric(frame[id_col], errors="raise").astype("int64")
    if scores[id_col].duplicated().any() or master[id_col].duplicated().any():
        raise ValueError(f"{id_col} 必须在两张表中唯一")
    scores[score_cols] = scores[score_cols].apply(pd.to_numeric, errors="raise")
    frame = scores[required_scores].merge(
        master, on=id_col, how="inner", validate="one_to_one"
    )

    rows = []
    for outcome in outcomes:
        time_col, event_col, baseline_col = (
            f"{outcome}_time", f"{outcome}_incident", f"{outcome}_baseline"
        )
        needed = [time_col, event_col, *score_cols]
        if baseline_col in frame:
            needed.append(baseline_col)
        if missing := set(needed) - set(frame.columns):
            raise ValueError(f"{outcome} 缺少列: {sorted(missing)}")

        data = frame[needed].replace([np.inf, -np.inf], np.nan).dropna().copy()
        if baseline_col in data:
            data = data[data[baseline_col].eq(0)]
        data = data[data[time_col].gt(0) & data[event_col].isin([0, 1])]
        if data.empty or data[event_col].nunique() < 2:
            raise ValueError(f"{outcome} 筛选后没有同时包含事件和删失的可用样本")
        if data[event_col].value_counts().min() < folds:
            raise ValueError(f"{outcome} 的事件/删失较少，无法进行 {folds} 折分层")

        splitter = StratifiedKFold(n_splits=folds, shuffle=True, random_state=seed)
        split_indices = list(splitter.split(data, data[event_col].astype(int)))
        outcome_rows = []
        for score_col in score_cols:
            values = data[score_col].to_numpy(dtype=float)
            if score_col in lower_is_better:
                values = -values
            event_times = data[time_col].to_numpy(dtype=float)
            events = data[event_col].to_numpy(dtype=int)
            full_c = concordance_index(event_times, values, events)
            fold_c = [
                concordance_index(event_times[test], values[test], events[test])
                for _, test in split_indices
            ]
            se = float(np.std(fold_c, ddof=1) / np.sqrt(folds))
            outcome_rows.append(({
                "outcome": outcome,
                "score": score_col,
                "n": len(data),
                "events": int(events.sum()),
                "cindex": float(full_c),
                "cv_mean": float(np.mean(fold_c)),
                "cv_sd": float(np.std(fold_c, ddof=1)),
                "ci_lower": float(np.mean(fold_c) - 1.96 * se),
                "ci_upper": float(np.mean(fold_c) + 1.96 * se),
            }, se))
        if reference is not None:
            ref, ref_se = next((r, se) for r, se in outcome_rows if r["score"] == reference)
            for row, se in outcome_rows:
                row["reference"] = reference
                row["p_unadjusted"] = np.nan
                if row["score"] != reference:
                    combined_se = hypot(ref_se, se)
                    if combined_se > 0:
                        z = abs(row["cv_mean"] - ref["cv_mean"]) / combined_se
                        row["p_unadjusted"] = erfc(z / sqrt(2))
        rows.extend(row for row, _ in outcome_rows)

    result = pd.DataFrame(rows)
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output_path, index=False, encoding="utf-8-sig")
    print(result.to_string(index=False, float_format=lambda x: f"{x:.6f}"))
    print(f"\nSaved: {output_path}")


def main():
    parser = argparse.ArgumentParser(
        description="Calculate score-only Harrell C-index and stratified K-fold C-index."
    )
    parser.add_argument("--scores", required=True, help="CSV with ID and score columns")
    parser.add_argument("--master", required=True, help="Parquet with outcome columns")
    parser.add_argument("--out", required=True, help="Output CSV path")
    parser.add_argument("--id-col", default="eid")
    parser.add_argument("--score-cols", required=True, help="Comma-separated score columns")
    parser.add_argument("--outcomes", required=True, help="Comma-separated outcome prefixes")
    parser.add_argument("--lower-is-better", default="", help="Comma-separated raw scores such as E-DII")
    parser.add_argument("--reference", help="Reference score column for independent two-sided z tests of fold means")
    parser.add_argument("--folds", type=int, default=10)
    parser.add_argument("--seed", type=int, default=2024)
    args = parser.parse_args()
    if args.folds < 2:
        parser.error("--folds must be at least 2")
    if not any(x.strip() for x in args.score_cols.split(",")):
        parser.error("--score-cols must contain at least one column")
    if not any(x.strip() for x in args.outcomes.split(",")):
        parser.error("--outcomes must contain at least one outcome")
    lower_is_better = [x.strip() for x in args.lower_is_better.split(",") if x.strip()]
    if not set(lower_is_better) <= {x.strip() for x in args.score_cols.split(",")}:
        parser.error("--lower-is-better must name columns in --score-cols")
    calculate(
        args.scores,
        args.master,
        args.out,
        args.id_col,
        [x.strip() for x in args.score_cols.split(",") if x.strip()],
        [x.strip() for x in args.outcomes.split(",") if x.strip()],
        args.folds,
        args.seed,
        lower_is_better,
        args.reference,
    )


if __name__ == "__main__":
    main()
