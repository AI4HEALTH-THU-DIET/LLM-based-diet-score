"""Summarize the protein sets selected by elastic net for eight dietary scores."""
import argparse
from pathlib import Path

import pandas as pd


SCORES = ["overall_score", "ahei", "amed", "edii", "hei", "hpdi", "mind", "phdi"]


def summarize(input_csv, output_dir):
    data = pd.read_csv(input_csv, dtype={"protein_id": "string"})
    ids = data["protein_id"]
    members = data[SCORES]
    if ids.isna().any() or ids.str.strip().eq("").any() or ids.duplicated().any():
        raise ValueError("Each protein must have one unique ID")
    if data.empty or not members.isin([0, 1]).all().all():
        raise ValueError("Provide protein membership coded as 0 or 1 for each score")

    sizes = members.sum().rename_axis("set").reset_index(name="n_proteins")
    hida = members.loc[members["overall_score"].eq(1)]
    intersections = (hida.groupby(SCORES).size().rename("n_proteins").reset_index()
                     .sort_values(["n_proteins", *SCORES], ascending=[False, *([True] * len(SCORES))]))
    output_dir.mkdir(parents=True, exist_ok=True)
    sizes.to_csv(output_dir / "elastic_net_set_sizes.csv", index=False)
    intersections.head(10).to_csv(output_dir / "elastic_net_hida_top_intersections.csv", index=False)
    unique = members["overall_score"].eq(1) & members[SCORES[1:]].sum(axis=1).eq(0)
    data.loc[unique, ["protein_id"]].to_csv(output_dir / "elastic_net_hida_only.csv", index=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("membership_csv", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    summarize(args.membership_csv, args.output_dir)
