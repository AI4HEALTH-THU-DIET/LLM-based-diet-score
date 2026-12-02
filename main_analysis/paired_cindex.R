# Paired C-index comparisons on one eligible sample per outcome.
suppressPackageStartupMessages({library(survival); library(data.table)})

paired_cindex <- function(data, outcomes, scores, out_dir, lower_is_better = character(),
                          replicates = 2000L, seed = 20260926L) {
  data <- as.data.table(data)
  stopifnot(length(outcomes) > 0L, length(scores) > 1L, !anyDuplicated(scores),
            "eid" %in% names(data), !anyNA(data$eid), !anyDuplicated(data$eid),
            all(lower_is_better %in% scores), replicates >= 2L)
  fit_one <- function(i) {
    outcome <- outcomes[i]
    columns <- c(paste0(outcome, c("_time", "_incident", "_baseline")), scores)
    stopifnot(all(columns %in% names(data)), all(vapply(data[, ..columns], is.numeric, logical(1))))
    d <- data[, ..columns]
    m <- as.matrix(d)
    keep <- rowSums(!is.finite(m)) == 0L & m[, 1] > 0 & m[, 2] %in% 0:1 & m[, 3] == 0
    m <- m[keep, , drop = FALSE]
    if (!nrow(m) || sum(m[, 2]) == 0L) stop("No eligible events for ", outcome)
    y <- Surv(m[, 1], m[, 2])
    x <- m[, scores, drop = FALSE]
    x[, lower_is_better] <- -x[, lower_is_better, drop = FALSE]
    n <- nrow(x)
    fit <- concordancefit(y, x)
    point <- unname(fit$concordance)
    if (!all(is.finite(point))) stop("No comparable pairs for ", outcome)
    set.seed(seed + i)
    boot <- matrix(NA_real_, replicates, length(scores))
    for (b in seq_len(replicates)) {
      w <- tabulate(sample.int(n, n, replace = TRUE), nbins = n)
      boot[b, ] <- vapply(seq_len(ncol(x)), function(j) {
        concordancefit(y, x[, j], weights = w, std.err = FALSE)$concordance
      }, numeric(1))
    }
    good <- apply(is.finite(boot), 1, all)
    if (!all(good)) stop("Bootstrap produced non-estimable C-index for ", outcome)
    delta <- point[1] - point[-1]
    db <- boot[, 1] - boot[, -1, drop = FALSE]
    ci <- apply(db, 2, quantile, c(0.025, 0.975))
    se <- sqrt(pmax(0, diag(fit$var)[1] + diag(fit$var)[-1] - 2 * fit$var[1, -1]))
    p <- rep(NA_real_, length(se))
    p[se > 0] <- 2 * pnorm(-abs(delta[se > 0] / se[se > 0]))
    data.table(outcome, reference = scores[1], comparator = scores[-1], n,
               events = sum(m[, 2]), c_reference = point[1], c_comparator = point[-1],
               delta_c = delta, ci_lower = ci[1, ], ci_upper = ci[2, ],
               se_paired = se, p_paired = p, replicates = replicates, seed = seed + i)
  }
  result <- rbindlist(lapply(seq_along(outcomes), fit_one))
  result[, q_bh := p.adjust(p_paired, method = "BH")]
  dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)
  fwrite(result, file.path(out_dir, "paired_delta_c.csv"))
  invisible(result)
}

if (sys.nframe() == 0L) {
  args <- commandArgs(trailingOnly = TRUE)
  if (length(args) < 4L || length(args) > 5L) {
    stop("Usage: Rscript paired_cindex.R DATA.parquet OUTPUT_DIR OUTCOMES SCORES [LOWER_IS_BETTER]\n",
         "Use comma-separated outcomes and scores, with the reference score first.")
  }
  split <- function(x) trimws(strsplit(x, ",", fixed = TRUE)[[1]])
  paired_cindex(arrow::read_parquet(args[1]), split(args[3]), split(args[4]), args[2],
                if (length(args) == 5L) split(args[5]) else character())
}
