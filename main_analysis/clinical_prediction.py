"""Generate prediction evaluation tables from the prepared UKB evaluation cohort."""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from lifelines import CoxPHFitter
from lifelines.utils import concordance_index
from sklearn.model_selection import StratifiedKFold

try:
    from numba import njit
except ImportError:
    njit = None

OUTCOMES = ("death", "cancer", "circulatory", "endocrine", "digestive", "musculo",
            "nervous", "mental", "respiratory", "genito", "blood", "skin", "eye", "ear")
HEALTH = ["Smoking status", "Summed MET minutes per week for all activity",
          "Diastolic blood pressure", "Systolic blood pressure", "Albumin",
          "Glucose", "Triglycerides", "Urate", "Vitamin D"]
BASE = ["Age", "Sex"]
MODELS = {
    "Model1_age_sex": BASE,
    "Model2_age_sex_health": BASE + HEALTH,
    "Model3_age_sex_health_LLM_HIDA": BASE + HEALTH + ["pers_A1"],
}
HORIZONS = (5.0, 10.0)
THRESHOLDS = np.arange(1, 91) / 200
SEED = 2024


def km_curve(times, events):
    order = np.argsort(times, kind="stable")
    unique, first = np.unique(times[order], return_index=True)
    deaths = np.add.reduceat(events[order], first)
    return unique, np.cumprod(1.0 - deaths / (len(times) - first))


def km_at(curve, t):
    times, survival = curve
    index = np.searchsorted(times, t, side="right") - 1
    return np.where(index < 0, 1., survival[np.maximum(index, 0)])


def ipcw(times, events, horizon):
    censor = km_curve(times, 1 - events)
    case = (times <= horizon) & (events == 1)
    control = times > horizon
    g_case = km_at(censor, times[case])
    g_horizon = km_at(censor, horizon)
    if np.any(g_case <= 0) or (control.any() and g_horizon <= 0):
        raise ValueError(f"IPCW undefined at {horizon:g} years")
    case_weight = np.zeros(len(times))
    control_weight = np.zeros(len(times))
    case_weight[case] = 1. / g_case
    if control.any():
        control_weight[control] = 1. / g_horizon
    return case_weight, control_weight


def net_benefit(risk, weights, thresholds):
    case, control = weights
    order = np.argsort(risk, kind="stable")
    pos = np.searchsorted(risk[order], thresholds, side="left")
    tp = np.r_[np.cumsum(case[order][::-1])[::-1], 0.][pos]
    fp = np.r_[np.cumsum(control[order][::-1])[::-1], 0.][pos]
    return (tp - fp * thresholds / (1 - thresholds)) / len(risk)


def _weighted_c(times, events, rank, counts):
    tree = np.zeros(int(rank.max()) + 2)
    numerator = denominator = total = 0.
    i = 0
    while i < len(times):
        j = i + 1
        while j < len(times) and times[j] == times[i]:
            j += 1
        for k in range(i, j):
            if events[k] == 0:
                a = rank[k] + 1
                while a < len(tree):
                    tree[a] += counts[k]
                    a += a & -a
                total += counts[k]
        for k in range(i, j):
            if events[k] == 1 and counts[k] > 0:
                a = rank[k]
                lower = 0.
                while a > 0:
                    lower += tree[a]
                    a -= a & -a
                a = rank[k] + 1
                lower_equal = 0.
                while a > 0:
                    lower_equal += tree[a]
                    a -= a & -a
                numerator += counts[k] * (lower + .5 * (lower_equal - lower))
                denominator += counts[k] * total
        for k in range(i, j):
            if events[k] == 1:
                a = rank[k] + 1
                while a < len(tree):
                    tree[a] += counts[k]
                    a += a & -a
                total += counts[k]
        i = j
    return numerator / denominator if denominator > 0 else np.nan


weighted_c = njit(_weighted_c) if njit else None


def evaluate(data, outcome, replicates=1000, folds=10):
    time_col, event_col, baseline_col = (f"{outcome}_{suffix}" for suffix in
                                         ("time", "incident", "baseline"))
    columns = [time_col, event_col, baseline_col, *MODELS[next(reversed(MODELS))]]
    cohort = data[columns].apply(pd.to_numeric, errors="raise")
    cohort = cohort.replace([np.inf, -np.inf], np.nan).dropna()
    cohort = cohort[cohort[baseline_col].eq(0) & cohort[time_col].gt(0)].reset_index(drop=True)
    if not cohort[event_col].isin([0, 1]).all():
        raise ValueError(f"Nonbinary event status for {outcome}")
    time = cohort[time_col].to_numpy(float)
    event = cohort[event_col].to_numpy(int)
    if np.bincount(event, minlength=2).min() < folds:
        raise ValueError(f"Insufficient events or censorings for {outcome} in {folds} folds")
    splits = list(StratifiedKFold(folds, shuffle=True, random_state=SEED).split(cohort, event))
    risks = np.full((len(time), len(MODELS), len(HORIZONS)), np.nan)
    for j, features in enumerate(MODELS.values()):
        for train, test in splits:
            train_x = cohort.loc[train, features].assign(_time=time[train], _event=event[train])
            cox = CoxPHFitter()
            cox.fit(train_x, duration_col="_time", event_col="_event")
            survival = cox.predict_survival_function(cohort.loc[test, features], times=HORIZONS)
            risks[test, j] = 1. - survival.to_numpy().T
    if not np.isfinite(risks).all() or np.any((risks < 0) | (risks > 1)):
        raise ValueError(f"Invalid out-of-fold risks for {outcome}")

    # Administrative censoring for the 10-year C-index only.
    time10 = np.minimum(time, 10.)
    event10 = event * (time <= 10.)

    curve, calibration, metrics = [], [], []
    for h, horizon in enumerate(HORIZONS):
        weights = ipcw(time, event, horizon)
        case, control = weights
        observed = km_curve(time, event)
        treat_all = case.mean() - control.mean() * THRESHOLDS / (1 - THRESHOLDS)
        curve.extend(dict(outcome=outcome, model="Treat all", horizon=horizon,
                          threshold=p, net_benefit=n) for p, n in zip(THRESHOLDS, treat_all))
        curve.extend(dict(outcome=outcome, model="Treat none", horizon=horizon,
                          threshold=p, net_benefit=0.) for p in THRESHOLDS)
        for j, model in enumerate(MODELS):
            risk = risks[:, j, h]
            nb = net_benefit(risk, weights, THRESHOLDS)
            curve.extend(dict(outcome=outcome, model=model, horizon=horizon,
                              threshold=p, net_benefit=n) for p, n in zip(THRESHOLDS, nb))
            metrics.append(dict(outcome=outcome, model=model, horizon=horizon,
                                n=len(time), events=int((event10 if horizon == 10. else event).sum()),
                                observed_risk=float(1. - km_at(observed, horizon)),
                                cindex=concordance_index(
                                    time10 if horizon == 10. else time, -risk,
                                    event10 if horizon == 10. else event),
                                brier=float(np.mean(case * (1 - risk) ** 2 + control * risk ** 2))))
            groups = pd.qcut(risk, 10, labels=False, duplicates="drop")
            for decile in np.unique(groups[np.isfinite(groups)]):
                take = groups == decile
                km = km_curve(time[take], event[take])
                calibration.append(dict(outcome=outcome, model=model, horizon=horizon,
                                        decile=int(decile) + 1, n=int(take.sum()),
                                        mean_pred=risk[take].mean(),
                                        observed_km=float(1 - km_at(km, horizon))))

    # Conditional participant bootstrap on one common set of out-of-fold predictions.
    risk10 = risks[:, :, HORIZONS.index(10.)]
    order = np.argsort(-time10, kind="stable")
    rank = [np.unique(risk10[:, j], return_inverse=True)[1][order] for j in range(len(MODELS))]
    boot_c = np.empty((replicates, len(MODELS)))
    boot_nb = np.empty_like(boot_c)
    rng = np.random.default_rng(SEED)
    for b in range(replicates):
        draw = rng.integers(0, len(time), len(time))
        counts = np.bincount(draw, minlength=len(time))[order]
        weights = ipcw(time[draw], event[draw], 10.)
        for j in range(len(MODELS)):
            prediction = risk10[draw, j]
            if weighted_c is None:
                boot_c[b, j] = concordance_index(time10[draw], -prediction, event10[draw])
            else:
                boot_c[b, j] = weighted_c(time10[order], event10[order], rank[j], counts)
                if b == 0:
                    np.testing.assert_allclose(boot_c[b, j],
                                               concordance_index(time10[draw], -prediction, event10[draw]))
            boot_nb[b, j] = net_benefit(prediction, weights, np.array([.10]))[0]
    if not (np.isfinite(boot_c).all() and np.isfinite(boot_nb).all()):
        raise ValueError(f"Non-estimable bootstrap replicate for {outcome}")

    summary = pd.DataFrame(metrics).query("horizon == 10").copy()
    summary["ci_lower"], summary["ci_upper"] = np.quantile(boot_c, [.025, .975], axis=0)
    summary["replicates"], summary["seed"] = replicates, SEED
    point_nb = [net_benefit(risk10[:, j], ipcw(time, event, 10.), np.array([.10]))[0]
                for j in range(len(MODELS))]
    differences = []
    for a, b in ((1, 0), (2, 1)):
        dc = np.quantile(boot_c[:, a] - boot_c[:, b], [.025, .975])
        dn = np.quantile(boot_nb[:, a] - boot_nb[:, b], [.025, .975])
        differences.append(dict(outcome=outcome, model=list(MODELS)[a], reference=list(MODELS)[b],
                                horizon=10, threshold=.10,
                                delta_c=summary.cindex.iloc[a] - summary.cindex.iloc[b],
                                c_lower=dc[0], c_upper=dc[1], delta_nb=point_nb[a] - point_nb[b],
                                nb_lower=dn[0], nb_upper=dn[1], replicates=replicates))
    return summary, pd.DataFrame(differences), pd.DataFrame(calibration), pd.DataFrame(curve)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cohort", type=Path, help="Prepared participant-level Parquet")
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--outcomes", default=",".join(OUTCOMES))
    parser.add_argument("--replicates", type=int, default=1000)
    args = parser.parse_args()
    if args.replicates < 2:
        parser.error("--replicates must be at least 2")
    data = pd.read_parquet(args.cohort)
    if data["eid"].isna().any() or not data["eid"].is_unique:
        raise ValueError("One nonmissing eid per participant is required")
    outcomes = [x.strip() for x in args.outcomes.split(",")]
    if not all(outcomes) or len(outcomes) != len(set(outcomes)):
        parser.error("Provide unique, non-empty outcome prefixes")
    results = [evaluate(data, outcome, args.replicates) for outcome in outcomes]
    args.out_dir.mkdir(parents=True, exist_ok=True)
    files = ("prediction_cindex_95ci.csv", "prediction_paired_differences_10pct.csv",
             "prediction_calibration.csv", "prediction_decision_curves.csv")
    for tables, file in zip(zip(*results), files):
        pd.concat(tables, ignore_index=True).to_csv(args.out_dir / file, index=False)


if __name__ == "__main__":
    main()
