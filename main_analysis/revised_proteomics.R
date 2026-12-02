# Protein associations: common eligible cohort, limma, and eight-score comparison.
suppressPackageStartupMessages({library(limma); library(data.table)})

fit_revision_proteomics <- function(data, out_dir, hida_col = NULL) {
  scores <- c("X1_score", "ahei", "amed", "edii", "hei", "hpdi", "mind", "phdi")
  covariates <- c("age", "sex", "BMI", "WC", "energy", "income", "ethnicity",
                  "education", "smoking", "alcohol", "Fast_dur")
  proteins <- grep("^p[0-9]+$", names(data), value = TRUE)
  required <- c("eid", scores, covariates, hida_col)
  stopifnot(all(required %in% names(data)), length(proteins) > 0L,
            !anyNA(data$eid), !anyDuplicated(data$eid))
  data <- as.data.frame(data)
  stopifnot(all(vapply(data[c(scores, hida_col, proteins)], is.numeric, logical(1))))
  output <- function(x, name) fwrite(x, file.path(out_dir, name))
  dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)

  # Preserve the established direction of the input E-DII column (raw: higher is worse).
  # Reverse explicitly for a high-healthfulness contrast; membership is direction invariant.
  data$edii <- -data$edii
  prepare <- function(score_columns) {
    columns <- data[c(score_columns, covariates)]
    eligible <- complete.cases(columns) & Reduce(`&`, lapply(columns, function(x) {
      if (is.numeric(x)) is.finite(x) else rep(TRUE, length(x))
    }))
    d <- data[eligible, , drop = FALSE]
    if (nrow(d) < 10L) stop("Insufficient complete observations for proteomics")
    m <- as.matrix(d[proteins])
    m[!is.finite(m)] <- NA_real_
    m <- m[, colMeans(is.na(m)) <= 0.20, drop = FALSE]
    for (j in seq_len(ncol(m))) m[is.na(m[, j]), j] <- median(m[, j], na.rm = TRUE)
    m <- m[, apply(m, 2, sd) > 0, drop = FALSE]
    if (!ncol(m)) stop("No eligible proteins")
    list(data = d, standardized = scale(m))
  }

  fit <- function(cohort, score, threshold, continuous = FALSE) {
    d <- cohort$data
    m <- cohort$standardized
    if (sd(d[[score]]) == 0) stop("Constant exposure: ", score)
    if (continuous) {
      d$effect <- as.numeric(scale(d[[score]]))
    } else {
      # The source analysis breaks ties by original input row order.
      order <- order(d[[score]], seq_len(nrow(d)))
      group_size <- floor(nrow(d) * 0.10)
      keep <- c(head(order, group_size), tail(order, group_size))
      d <- d[keep, , drop = FALSE]
      m <- m[keep, , drop = FALSE]
      d$effect <- rep(0:1, each = group_size)
    }
    design <- model.matrix(reformulate(c("effect", covariates)), data = d)
    if (nrow(design) <= ncol(design) || qr(design)$rank < ncol(design)) {
      stop("Non-estimable proteomics design: ", score)
    }
    model <- eBayes(lmFit(t(m), design))
    tbl <- topTable(model, coef = "effect", adjust.method = "BH", number = Inf)
    tbl <- data.table(protein_id = rownames(tbl), effect_sd = tbl$logFC,
                      moderated_t = tbl$t, p = tbl$P.Value, fdr = tbl$adj.P.Val,
                      selected = tbl$adj.P.Val < 0.05 & abs(tbl$logFC) >= threshold)
    tbl[, `:=`(score = score, eligible_n = nrow(cohort$data), model_n = nrow(d))]
    tbl
  }

  cohort <- prepare(scores)
  results <- rbindlist(lapply(scores, function(score) fit(cohort, score, threshold = 0.10)))
  output(results, "Fig4_common_sample_limma.csv")
  output(results[, .(eligible_n = first(eligible_n), model_n = first(model_n),
                       tested = .N, selected = sum(selected),
                       higher = sum(selected & effect_sd > 0),
                       lower = sum(selected & effect_sd < 0)), by = score],
         "Fig4_common_sample_summary.csv")
  output(fit(cohort, "X1_score", threshold = 0, continuous = TRUE),
         "Fig4_LLM_DOA_per_SD_limma.csv")
  sets <- lapply(scores, function(key) results[score == key & selected == TRUE, protein_id])
  names(sets) <- scores
  universe <- unique(unlist(sets, use.names = FALSE))
  membership <- as.data.table(lapply(sets, function(x) as.integer(universe %in% x)))
  output(cbind(data.table(protein_id = universe), membership), "DOA_limma_protein_membership.csv")
  comparator <- unique(unlist(sets[-1], use.names = FALSE))
  output(data.table(protein_id = setdiff(sets[[1]], comparator)), "DOA_limma_only.csv")
  output(data.table(protein_id = intersect(sets[[1]], comparator)), "DOA_limma_shared.csv")
  if (length(universe)) {
    grDevices::pdf(file.path(out_dir, "DOA_limma_common_sample_upset.pdf"), width = 9, height = 6)
    tryCatch(print(UpSetR::upset(as.data.frame(membership), sets = scores, keep.order = TRUE,
                                nintersects = 30, order.by = "freq")),
             finally = grDevices::dev.off())
  }

  if (!is.null(hida_col)) {
    hida <- fit(prepare(c(scores, hida_col)), hida_col, threshold = 0.20)
    output(hida, "Fig4a_LLM_HIDA_limma.csv")
  }
  invisible(results)
}

if (sys.nframe() == 0L) {
  args <- commandArgs(trailingOnly = TRUE)
  if (length(args) < 2L || length(args) > 3L) {
    stop("Usage: Rscript revised_proteomics.R ANALYSIS.parquet OUTPUT_DIR [HIDA_COLUMN]")
  }
  fit_revision_proteomics(arrow::read_parquet(args[1]), args[2],
                          if (length(args) == 3L) args[3] else NULL)
}
