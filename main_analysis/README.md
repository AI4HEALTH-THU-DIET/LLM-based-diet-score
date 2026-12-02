# Statistical analysis

Run these scripts from the repository root with prepared, authorized cohort inputs. The five inference examples illustrate scoring. The statistical analyses require cohort-level score, outcome, covariate and, where applicable, proteomic tables.

Set `DIET_DATA_ROOT` for the survival and plotting scripts. For scripts that accept input paths, pass the paths as command-line arguments. Dependencies include R packages `data.table`, `survival`, `survminer`, `readxl`, `readr`, `dplyr`, `tidyr`, `purrr`, `tibble`, `future.apply`, `ggplot2`, `arrow`, `limma` and `UpSetR`. The Python scripts use `pandas`, `numpy`, `pyarrow`, `lifelines`, `scikit-learn`, `matplotlib` and `openpyxl`. Install `numba` to accelerate the prediction-model bootstrap at cohort scale.

## Survival and external cohorts

`survival_analysis_and_cohort_validation.R` fits Cox models for overall and disease-specific dietary scores in UK Biobank. The KM function explicitly plots the low and high score deciles. The score is ranked among eligible nonmissing scores with participant ID as the tie-breaker, and outcome exclusions are applied before fitting. It exports the curves and risk tables in one PDF per specified outcome.

For **Fig. 3e**, call `plot_repeated_assessment_cindex("path/to/prepared.csv")`. The CSV columns are `n_assessments,outcome,c_index,ci_lower,ci_upper`. The plot uses the supplied estimates and intervals.

## C-index and prediction

```text
python main_analysis/score_only_cindex.py --scores SCORES.csv --master OUTCOMES.parquet --out results/score_cindex.csv --score-cols pers_A1,ahei,amed,edii,hei,hpdi,mind,phdi --reference pers_A1 --lower-is-better edii --outcomes death,blood,endocrine,mental,nervous,eye,ear,circulatory,respiratory,digestive,skin,musculo,genito,cancer
Rscript main_analysis/paired_cindex.R UKB_ANALYSIS.parquet results death X1_score,ahei,amed,edii,hei,hpdi,mind,phdi edii
python main_analysis/clinical_prediction.py UKB_PREDICTION.parquet results/prediction
python main_analysis/interpretability_and_predictive_modeling.py prediction --input results/prediction/prediction_cindex_95ci.csv --output-dir results/prediction
```

- The direct score evaluation computes Harrell's C in the same 10 event-stratified folds, seed 2024. Use the full-information LLM-HIDA score as the reference (here `pers_A1`). Bars use `cv_mean` with its fold-based 95% interval. Each comparator has an unadjusted two-sided z-test P value assuming independent estimates, using the sum of their squared standard errors. The paired analysis below is a separate comparison.
- The paired comparison uses the common eligible sample for the specified scores. Supply the reference score first. It uses 2,000 participant bootstrap resamples for percentile intervals of the difference and the joint concordance covariance for the paired Wald P values. The output applies BH adjustment to the family of contrasts requested in that run.
- The nested risk models share identical participant rows and 10 event-stratified folds. The prepared prediction table contains unique `eid`, `Age`, `Sex`, the nine input variables listed in `clinical_prediction.py`, `pers_A1`, and the outcome fields. Cox models fit in the training folds and estimate 5- and 10-year absolute risks in the held-out folds. For the 10-year C-index, follow-up is capped at 10 years and events after 10 years are treated as censored; point estimates, bootstrap intervals and paired C-index differences use this same window. The 10-year C-index intervals and 10% net benefit differences use 1,000 participant bootstrap resamples of the out-of-fold predictions. Calibration compares mean prediction and Kaplan–Meier event risk within risk groups. Net benefit uses inverse probability of censoring weights. The script writes the three-model intervals, paired differences, calibration and decision-curve tables.

The outcome schema is `<outcome>_time` in years, `<outcome>_incident` (0/1) and `<outcome>_baseline` (0/1). In these examples `edii` is a raw, higher-is-worse score. Omit its reversal if the input is already oriented toward higher dietary quality.

## Protein associations and overlap

```text
Rscript main_analysis/revised_proteomics.R PROTEOMICS_ANALYSIS.parquet results/proteomics
```

Provide one row per participant with `eid`, `X1_score` (LLM-DOA), `ahei`, `amed`, `edii` (raw), `hei`, `hpdi`, `mind`, `phdi`, the 11 covariates and measured proteins named `p<number>`. The 11 covariates are age, sex, BMI, waist circumference (`WC`), energy intake, income, ethnicity, education, smoking, alcohol and fasting time (`Fast_dur`). Preserve the covariate encoding in the analysis-ready table.

The eight scores share one complete-case eligible sample and protein matrix. Proteins with over 20% missing abundance are excluded. Retained proteins are median-imputed and standardized over the common sample. Each index uses its own highest and lowest tenth within that sample, with original input row order breaking ties. The adjusted limma contrast is expressed in standard deviations of protein abundance. All eight lists use BH FDR < 0.05 and an absolute standardized effect of at least 0.10. Continuous LLM-DOA estimates are also exported per score SD with BH FDR. The overlap table, shared and LLM-DOA-only lists, and UpSet plot are generated from those fitted results.

An optional third argument names the full-information score column. Its extended model uses the same 11 covariates and reports the Fig. 4a threshold of 0.20 standardized units. `proteomics_analysis.R` runs the GSEA, prediction and mediation analyses.

For the elastic-net protein overlap, run `python main_analysis/elastic_net_overlap.py MEMBERSHIP.csv results/proteomics` on the eight fitted elastic-net selections. Supply one row per `protein_id` and binary membership columns `overall_score` (LLM-HIDA), `ahei, amed, edii, hei, hpdi, mind, phdi`. The outputs give all eight set sizes, the ten largest exclusive intersections containing LLM-HIDA, and the proteins unique to LLM-HIDA.

## Visualization

`interpretability_and_predictive_modeling.py` visualizes model scaling (`scaling`) and prediction performance (`prediction`) from prepared tables.

```text
python main_analysis/interpretability_and_predictive_modeling.py scaling --input PATH/TO/scaling_laws_results.csv
```
