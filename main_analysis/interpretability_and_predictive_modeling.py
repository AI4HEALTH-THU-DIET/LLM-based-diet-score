#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Visualize model scaling, prediction performance, hazard ratios and mediation."""

import os, re, warnings
import numpy as np
import pandas as pd
import matplotlib as mpl
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator
from pathlib import Path

warnings.filterwarnings("ignore")

# ========================= Global Config =========================
DATA_ROOT  = os.environ.get("DIET_DATA_ROOT", os.path.join("your", "data", "root", "path"))
FIG2_DIR   = os.path.join(DATA_ROOT, "results", "Figure2")
FIG4_DIR   = os.path.join(DATA_ROOT, "results", "Figure4")
SCALING_DIR   = os.path.join(DATA_ROOT, "results", "scaling")
PREDICTION_DIR   = os.path.join(DATA_ROOT, "results", "prediction")

mpl.rcParams.update({
    "pdf.fonttype": 42,
    "ps.fonttype":  42,
    "font.family":  "Arial",
    "axes.edgecolor": "black",
    "axes.linewidth": 1.2,
})

# ========================= Utilities =========================
def norm_str(x):
    return " ".join(str(x).lower().split())

# 13 physiological system order
SYSTEMS_ORDER = [
    ("blood", "Blood & immune system disorders"),
    ("endocrine", "Endocrine & metabolic disorders"),
    ("mental", "Mental and behavioral disorders"),
    ("nervous", "Nervous system disorders"),
    ("Cataract", "Eye disorders"),
    ("ear", "Ear disorders"),
    ("circulatory", "Circulatory system disorders"),
    ("respiratory", "Respiratory disorders"),
    ("digestive", "Digestive system disorders"),
    ("skin", "Skin disorders"),
    ("musculo", "Musculoskeletal disorders"),
    ("genito", "Genitourinary disorders"),
    ("cancer", "Cancer"),
]

DISEASE_SYSTEMS = [name for _, name in SYSTEMS_ORDER]

PRED_MODELS = [
    {"prefix": "Model1_age_sex", "label": "Age + sex",
     "color": "#4E79A7"},
    {"prefix": "Model2_age_sex_health", "label": "Age + sex + health information",
     "color": "#59A14F"},
    {"prefix": "Model3_age_sex_health_LLM_HIDA", "label": "Age + sex + health information + LLM-HIDA",
     "color": "#9B8DBE"},
]


################################################################################
###### Part 3: Scaling Laws (Model scaling) ------
################################################################################

def plot_scaling_laws(input_file=None, output_pdf=None):
    """
    Model scaling: Model size vs C-index (Qwen and Llama families).
    input_file: CSV/XLSX with model, param_count, c_index, ci_lower, ci_upper, model_family.
    """
    if input_file is None:
        input_file = os.path.join(SCALING_DIR, "scaling_laws_results.csv")
    if output_pdf is None:
        output_pdf = os.path.join(SCALING_DIR, "scaling_laws.pdf")

    try:
        data = pd.read_excel(input_file)
    except Exception:
        data = pd.read_csv(input_file)

    family_colors = {"Qwen": "#E64B35", "Llama": "#4DBBD5"}
    families = data['model_family'].unique()

    fig, ax = plt.subplots(figsize=(7, 5))

    for fam in families:
        sub = data[data['model_family'] == fam].sort_values('param_count')
        color = family_colors.get(fam, '#333333')
        ax.errorbar(sub['param_count'], sub['c_index'],
                    yerr=[sub['c_index'] - sub['ci_lower'],
                          sub['ci_upper'] - sub['c_index']],
                    fmt='o-', color=color, linewidth=2, markersize=10,
                    capsize=5, capthick=1.5, elinewidth=1.5, label=fam)
        for _, row in sub.iterrows():
            ax.annotate(row['model'],
                        (row['param_count'], row['c_index']),
                        textcoords="offset points", xytext=(8, -14),
                        fontsize=9, color=color)

    ax.set_xscale('log')
    ax.set_xlabel('Model parameters (log scale)', fontsize=13)
    ax.set_ylabel('C-index for mortality prediction', fontsize=13)
    ax.set_title('Scaling law: Model size vs dietary assessment performance',
                 fontsize=14, fontweight='bold')
    ax.legend(frameon=False, fontsize=10)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    ax.grid(axis='y', linestyle='--', alpha=0.3)

    fig.tight_layout()
    fig.savefig(output_pdf, dpi=300, bbox_inches='tight')
    plt.close(fig)
    print(f"[Model scaling] Scaling laws: {output_pdf}")


################################################################################
###### Part 5: Prediction Model Incremental Value (Prediction performance) ------
################################################################################

def _load_prediction_data(xlsx_path, mapping_csv=None):
    df = pd.read_csv(xlsx_path).rename(columns={
        "outcome": "disease", "system": "disease", "ci_low": "ci_lower", "ci_high": "ci_upper",
    })
    df = df[["disease", "model", "cindex", "ci_lower", "ci_upper"]].copy()
    models = {m["prefix"] for m in PRED_MODELS}
    if df.empty or not df.groupby("disease")["model"].agg(set).map(models.__eq__).all():
        raise ValueError("Each outcome must include all three prediction performance models")
    if not np.isfinite(df[["cindex", "ci_lower", "ci_upper"]]).to_numpy().all() or not (
            df["ci_lower"].le(df["cindex"]) & df["cindex"].le(df["ci_upper"])).all():
        raise ValueError("C-index and its bootstrap interval must be finite and ordered")
    df = df.pivot(index="disease", columns="model", values=["cindex", "ci_lower", "ci_upper"])
    df.columns = [f"{model}_{quantity}" for quantity, model in df.columns]
    df = df.reset_index()

    # Disease name mapping
    mapping = {}
    if mapping_csv and os.path.exists(mapping_csv):
        mp = pd.read_csv(mapping_csv)
        mapping = dict(zip(
            mp.iloc[:, 0].astype(str).str.strip(),
            mp.iloc[:, -1].astype(str).str.strip()))
    df["disease_clean"] = df["disease"].astype(str).str.strip().map(mapping)
    fallback = df["disease"].astype(str).str.replace("_", " ", regex=False).str.title()
    df["disease_clean"] = df["disease_clean"].fillna(fallback)
    return df


def _draw_cindex_panel(ax, row):
    pts = []
    for i, m in enumerate(PRED_MODELS):
        mean = float(row[f"{m['prefix']}_cindex"])
        lo = float(row[f"{m['prefix']}_ci_lower"])
        hi = float(row[f"{m['prefix']}_ci_upper"])
        pts.append(dict(x=i, mean=mean, lo=lo, hi=hi, color=m["color"]))
    if not pts:
        ax.axis("off")
        return
    ax.set_xlim(-0.6, len(PRED_MODELS) - 0.4)
    for p in pts:
        ax.hlines(p["mean"], -0.6, p["x"], colors=p["color"],
                  ls="--", lw=0.8, alpha=0.5)
        ax.errorbar(p["x"], p["mean"], yerr=[[p["mean"] - p["lo"]], [p["hi"] - p["mean"]]],
                    fmt="none", ecolor=p["color"], lw=1.2, capsize=3)
        ax.scatter(p["x"], p["mean"], s=60, c=p["color"])
    lo = min(p["lo"] for p in pts)
    hi = max(p["hi"] for p in pts)
    pad = max(0.01, (hi - lo) * 0.12)
    ax.set_ylim(max(0, lo - pad), min(1, hi + pad))
    ax.tick_params(axis="y", labelsize=8, width=1)
    ax.set_xticks(range(len(PRED_MODELS)))
    ax.set_xticklabels([""] * len(PRED_MODELS))
    ax.set_title(row["disease_clean"], fontsize=9, fontweight="bold")


def _make_prediction_figure(df, out_path, layout):
    n = len(df)
    if n == 0:
        print(f"[{out_path}] No data, skipping.")
        return
    ncols = layout["ncols"]
    nrows = int(np.ceil(n / ncols))
    fig, axs = plt.subplots(nrows, ncols,
                            figsize=(layout["fw"] * ncols, layout["fh"] * nrows))
    if n == 1:
        axs = np.array([axs])
    axs = np.array(axs).reshape(-1)
    for i, ax in enumerate(axs):
        if i < n:
            _draw_cindex_panel(ax, df.iloc[i])
        else:
            ax.axis("off")
    fig.text(0.01, 0.5, "C-index", rotation=90,
             fontsize=12, fontweight="bold", va="center")
    handles = [Line2D([0], [0], marker='o', color='w',
                      markerfacecolor=m["color"], label=m["label"])
               for m in PRED_MODELS]
    fig.legend(handles=handles, loc="lower center", ncol=3,
               frameon=False, fontsize=10)
    plt.subplots_adjust(left=0.05, right=0.995, top=0.97,
                        bottom=layout["bp"],
                        wspace=layout["ws"], hspace=layout["hs"])
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)


def run_prediction_model_plots(input_xlsx=None, mapping_csv=None, output_dir=None):
    """
    prediction performance: three nested models with participant bootstrap intervals.
    Outputs: All / System diseases / Non-system diseases (3 PDFs).
    """
    if input_xlsx is None:
        input_xlsx = os.path.join(PREDICTION_DIR, "prediction_cindex_95ci.csv")
    if mapping_csv is None:
        mapping_csv = os.path.join(DATA_ROOT, "disease_mapping.csv")
    if output_dir is None:
        output_dir = PREDICTION_DIR

    print("=" * 60)
    print("[Prediction performance] Prediction Model Incremental Value")

    df = _load_prediction_data(input_xlsx, mapping_csv)

    sys_order = {norm_str(name): i for i, name in enumerate(DISEASE_SYSTEMS)}
    mask_sys = df["disease_clean"].apply(lambda x: norm_str(x) in sys_order)
    df_sys = df[mask_sys].copy()
    df_non = df[~mask_sys].copy()
    df_sys["sort_key"] = df_sys["disease_clean"].apply(
        lambda x: sys_order.get(norm_str(x), 999))
    df_sys = df_sys.sort_values("sort_key").drop(columns=["sort_key"])

    layout_all = dict(ncols=6, fw=2.0, fh=1.5, ws=0.30, hs=0.25, bp=0.05)
    layout_sys = dict(ncols=5, fw=2.3, fh=2.0, ws=0.28, hs=0.30, bp=0.08)
    layout_non = dict(ncols=6, fw=2.0, fh=1.5, ws=0.30, hs=0.25, bp=0.05)

    _make_prediction_figure(df, os.path.join(output_dir, "prediction_all.pdf"), layout_all)
    _make_prediction_figure(df_sys, os.path.join(output_dir, "prediction_systems.pdf"), layout_sys)
    _make_prediction_figure(df_non, os.path.join(output_dir, "prediction_non_systems.pdf"), layout_non)

    print(f"  Saved to {output_dir}/prediction_*.pdf")


################################################################################
###### Part 6: HR Summary Table (Fig 2a supplement) ------
################################################################################

def summarize_hr_results(folder_path=None, output_file=None):
    """Cross-score HR results -> multi-sheet Excel summary."""
    import glob

    if folder_path is None:
        folder_path = os.path.join(FIG2_DIR, "HR_results")
    if output_file is None:
        output_file = os.path.join(FIG2_DIR, "Fig2a_HR_summary.xlsx")

    print("=" * 60)
    print("[Fig 2a] HR Summary Table")

    files = (glob.glob(os.path.join(folder_path, "*.xlsx")) +
             glob.glob(os.path.join(folder_path, "*.csv")))
    if not files:
        print(f"  No files found: {folder_path}")
        return

    all_data = []
    for f in files:
        try:
            df = pd.read_csv(f) if f.endswith('.csv') else pd.read_excel(f)
            df.columns = [c.strip() for c in df.columns]

            target_cols = ['disease', 'HR', 'CI95_low', 'CI95_high', 'p_value', 'FDR_P']
            if all(col in df.columns for col in target_cols):
                extracted = df[target_cols].copy()
            else:
                extracted = df.iloc[:, [1, 8, 9, 10, 11, 12]].copy()
            extracted.columns = ['Disease', 'HR', 'CI_low', 'CI_high', 'P_value', 'FDRp']
            extracted['Source'] = os.path.basename(f)
            all_data.append(extracted)
        except Exception as e:
            print(f"  Error processing {f}: {e}")

    if not all_data:
        return

    combined = pd.concat(all_data, ignore_index=True)
    for c in ['HR', 'CI_low', 'CI_high', 'P_value', 'FDRp']:
        combined[c] = pd.to_numeric(combined[c], errors='coerce')
    combined = combined.dropna(subset=['Disease', 'HR'])

    hr_pivot = combined.pivot_table(index='Disease', columns='Source', values='HR')
    ci_low  = combined.pivot_table(index='Disease', columns='Source', values='CI_low')
    ci_high = combined.pivot_table(index='Disease', columns='Source', values='CI_high')
    fdr_pivot = combined.pivot_table(index='Disease', columns='Source', values='FDRp')

    ci_fmt = hr_pivot.apply(lambda row: pd.Series({
        col: f"({ci_low.loc[row.name, col]:.2f}-{ci_high.loc[row.name, col]:.2f})"
        if pd.notna(ci_low.loc[row.name, col]) else ""
        for col in hr_pivot.columns}), axis=1)

    hr_fdr_fmt = hr_pivot.apply(lambda row: pd.Series({
        col: f"{hr_pivot.loc[row.name, col]:.2f} ({fdr_pivot.loc[row.name, col]:.2e})"
        if pd.notna(hr_pivot.loc[row.name, col]) else ""
        for col in hr_pivot.columns}), axis=1)

    with pd.ExcelWriter(output_file, engine='openpyxl') as writer:
        hr_pivot.to_excel(writer, sheet_name='1_HR_summary')
        ci_fmt.to_excel(writer, sheet_name='2_95%CI_summary')
        fdr_pivot.to_excel(writer, sheet_name='3_FDR_summary')
        hr_fdr_fmt.to_excel(writer, sheet_name='4_HR_FDR_combined')

    print(f"  HR summary -> {output_file}")


################################################################################
###### Part 7: Mediation Bubble Plot (Fig 4d supplement) ------
################################################################################

def plot_mediation_bubble(med_csv=None, cox_csv=None,
                          output_pdf=None, output_png=None, top_n=25):
    """
    Mediation bubble plot (reads from R mediation output).
    med_csv: mediation_weibull_*.csv (Protein, Label, ACME, PropMed)
    cox_csv: cox_screen_*.csv (Protein, HR)
    """
    if med_csv is None:
        med_csv = os.path.join(FIG4_DIR, "mediation_weibull_death.csv")
    if cox_csv is None:
        cox_csv = os.path.join(FIG4_DIR, "cox_screen_death.csv")
    if output_pdf is None:
        output_pdf = os.path.join(FIG4_DIR, "Fig4d_mediation_bubble.pdf")
    if output_png is None:
        output_png = os.path.join(FIG4_DIR, "Fig4d_mediation_bubble.png")

    print("[Fig 4d] Mediation Bubble Plot")

    med = pd.read_csv(med_csv)
    cox = pd.read_csv(cox_csv)

    med["_rank"] = pd.to_numeric(med["PropMed"], errors="coerce").abs()
    top = med.sort_values("_rank", ascending=False).head(top_n).copy()
    df = top.merge(cox[["Protein", "HR"]], on="Protein", how="left")
    df = df.dropna(subset=["HR", "ACME", "PropMed", "Label"])
    df = df.sort_values("HR", ascending=False).copy()

    hr = df["HR"].to_numpy()
    acme = pd.to_numeric(df["ACME"], errors="coerce").to_numpy()
    pm_raw = pd.to_numeric(df["PropMed"], errors="coerce").abs().to_numpy()

    def _winsorize(x, q_low=0.05, q_high=0.95):
        x = np.asarray(x, dtype=float)
        lo = np.nanquantile(x, q_low)
        hi = np.nanquantile(x, q_high)
        return np.clip(x, lo, hi), lo, hi

    def _scale_sizes(v, out_min=70, out_max=500, power=1.7):
        v = np.asarray(v, dtype=float); v = np.clip(v, 0, None)
        if np.nanmax(v) == np.nanmin(v):
            return np.full_like(v, (out_min + out_max) / 2.0, dtype=float)
        vmin, vmax = np.nanmin(v), np.nanmax(v)
        z = np.power((v - vmin) / (vmax - vmin + 1e-12), power)
        return out_min + z * (out_max - out_min)

    pm_clip, pm_lo, pm_hi = _winsorize(pm_raw)
    sizes = _scale_sizes(pm_clip)
    colors = np.where(acme >= 0, "#D64B3B", "#2E6FBB")

    XMIN, XMAX = 0.9, 2.5
    fig, ax = plt.subplots(figsize=(5.0, max(5, top_n * 0.28)), dpi=300)
    ax.axvline(1.0, linestyle="--", linewidth=1.6, color="#666666", alpha=0.95, zorder=1)

    y = np.arange(len(df))
    for yi, xi, c in zip(y, hr, colors):
        xi_plot = min(max(xi, XMIN), XMAX)
        ax.hlines(yi, XMIN, xi_plot, color=c, linewidth=2.0, alpha=0.70, zorder=2)

    hr_plot = np.clip(hr, XMIN, XMAX)
    ax.scatter(hr_plot, y, s=sizes, c=colors, edgecolor="white",
               linewidth=1.0, alpha=0.95, zorder=3)

    ax.set_yticks(y)
    ax.set_yticklabels(df["Label"].to_list(), fontsize=11)
    ax.invert_yaxis()
    ax.set_xlim(XMIN, XMAX)
    ax.xaxis.set_major_locator(FixedLocator([1.0, 1.5, 2.0, 2.5]))
    ax.set_xlabel("Hazard Ratio (HR)", fontsize=12)
    ax.set_title("Mediation: LLM dietary score -> all-cause mortality",
                 fontsize=14, fontweight="bold", pad=10)

    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_linewidth(1.6)
    ax.spines["bottom"].set_linewidth(1.6)
    ax.tick_params(direction="out", length=6, width=1.4, labelsize=11)
    ax.grid(False)

    # Size legend
    PM_LEGEND = [0.15, 0.20, 0.25]
    pm_leg = np.clip(np.array(PM_LEGEND, dtype=float), pm_lo, pm_hi)
    pm_leg_sizes = _scale_sizes(pm_leg)
    size_handles = [
        Line2D([0], [0], marker="o", color="none",
               markerfacecolor="#9E9E9E", markeredgecolor="white",
               markeredgewidth=1.0, markersize=np.sqrt(s),
               label=f"{int(v*100)}%")
        for v, s in zip(PM_LEGEND, pm_leg_sizes)]
    ax.legend(handles=size_handles, title="Proportion mediated",
              frameon=False, loc="center right")

    plt.tight_layout()
    fig.savefig(output_pdf, bbox_inches="tight")
    fig.savefig(output_png, bbox_inches="tight")
    plt.close(fig)
    print(f"[Fig 4d] {output_pdf}")


################################################################################
###### Main Entry ------
################################################################################

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    visualizations = {
        "scaling": plot_scaling_laws,
        "prediction": run_prediction_model_plots,
    }
    parser.add_argument("visualization", choices=visualizations)
    parser.add_argument("--input", help="Prepared input table (defaults to the visualization-specific file)")
    parser.add_argument("--output-dir", type=Path,
                        help="Output folder for prediction performance")
    args = parser.parse_args()
    if args.visualization == "prediction":
        output_dir = args.output_dir or Path(PREDICTION_DIR)
        output_dir.mkdir(parents=True, exist_ok=True)
        run_prediction_model_plots(args.input, output_dir=output_dir)
    else:
        if args.output_dir:
            parser.error("--output-dir applies to prediction performance")
        Path(SCALING_DIR).mkdir(parents=True, exist_ok=True)
        visualizations[args.visualization](args.input)
