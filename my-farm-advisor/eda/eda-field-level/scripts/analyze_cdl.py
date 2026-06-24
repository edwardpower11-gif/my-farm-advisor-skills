#!/usr/bin/env python3
"""Analyze CDL / Cropland Data Layer across growers.

Produces:
- Stacked bar chart of 5-year crop composition per field
- Heatmap of crop diversity (Shannon H') by field
- Chi-square test: rotation pattern × grower state

Can be imported or run standalone.
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from scipy.stats import chi2_contingency


def _data_root() -> Path:
    raw = os.environ.get("DATA_PIPELINE_DATA_ROOT", str(Path.home() / "my-farm-advisor-runtime"))
    return Path(raw) / "data-pipeline"


def _output_dir() -> Path:
    out = _data_root() / "eda" / "field-level"
    out.mkdir(parents=True, exist_ok=True)
    return out


def _plots_dir() -> Path:
    out = _output_dir() / "plots"
    out.mkdir(parents=True, exist_ok=True)
    return out


def _tables_dir() -> Path:
    out = _output_dir() / "tables"
    out.mkdir(parents=True, exist_ok=True)
    return out


def load_cdl_data() -> pd.DataFrame:
    """Load all CDL full composition CSVs and tag with grower."""
    growers_root = _data_root() / "growers"
    frames: list[pd.DataFrame] = []
    for grower_dir in sorted(growers_root.glob("*")):
        if not grower_dir.is_dir():
            continue
        grower_slug = grower_dir.name
        for farm_dir in sorted((grower_dir / "farms").glob("*")):
            if not farm_dir.is_dir():
                continue
            tables_dir = farm_dir / "derived" / "tables"
            for comp_csv in sorted(tables_dir.glob("*cdl_*_full_composition.csv")):
                df = pd.read_csv(comp_csv)
                df["grower"] = grower_slug
                frames.append(df)
    if not frames:
        raise RuntimeError("No CDL data found. Check DATA_PIPELINE_DATA_ROOT.")
    return pd.concat(frames, ignore_index=True)


def load_rotation_data() -> pd.DataFrame:
    """Load crop rotation CSVs and tag with grower."""
    growers_root = _data_root() / "growers"
    frames: list[pd.DataFrame] = []
    for grower_dir in sorted(growers_root.glob("*")):
        if not grower_dir.is_dir():
            continue
        grower_slug = grower_dir.name
        for farm_dir in sorted((grower_dir / "farms").glob("*")):
            if not farm_dir.is_dir():
                continue
            tables_dir = farm_dir / "derived" / "tables"
            for rot_csv in sorted(tables_dir.glob("*crop_rotation.csv")):
                df = pd.read_csv(rot_csv)
                df["grower"] = grower_slug
                frames.append(df)
    if not frames:
        raise RuntimeError("No rotation data found. Check DATA_PIPELINE_DATA_ROOT.")
    return pd.concat(frames, ignore_index=True)


def shannon_diversity(proportions: list[float]) -> float:
    """Calculate Shannon diversity index H'."""
    h = 0.0
    for p in proportions:
        if p > 0:
            h -= p * math.log(p)
    return h


def plot_stacked_bars(df: pd.DataFrame) -> Path:
    """Stacked bar chart of crop composition per field across years."""
    # Aggregate pct by field, crop_name
    pivot = df.groupby(["grower", "field_id", "crop_name"])["pct"].sum().reset_index()
    pivot["total_pct"] = pivot.groupby(["grower", "field_id"])["pct"].transform("sum")
    pivot["norm_pct"] = pivot["pct"] / pivot["total_pct"] * 100

    # Build wide format for stacked bar
    wide = pivot.pivot_table(
        index=["grower", "field_id"],
        columns="crop_name",
        values="norm_pct",
        fill_value=0,
    ).reset_index()

    fig, axes = plt.subplots(1, 3, figsize=(18, 6), sharey=True)
    growers = sorted(wide["grower"].unique())
    for ax, grower in zip(axes, growers):
        subset = wide[wide["grower"] == grower].drop(columns="grower").set_index("field_id")
        subset.plot(kind="barh", stacked=True, ax=ax, legend=False, colormap="Set3")
        ax.set_title(grower.replace("-", " ").title())
        ax.set_xlabel("Composition (%)")
        ax.set_ylabel("Field ID")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="center right", bbox_to_anchor=(1.08, 0.5), title="Crop")
    fig.suptitle("5-Year Crop Composition by Field", fontsize=14, fontweight="bold")
    plt.tight_layout(rect=[0, 0, 0.95, 1])
    out_path = _plots_dir() / "cdl_stacked_bars.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_diversity_heatmap(df: pd.DataFrame) -> Path:
    """Heatmap of Shannon diversity H' per field."""
    # Compute H' per field
    records = []
    for (grower, field_id), group in df.groupby(["grower", "field_id"]):
        total = group["pct"].sum()
        props = (group["pct"] / total).tolist()
        h = shannon_diversity(props)
        records.append({"grower": grower, "field_id": field_id, "shannon_h": h})
    div_df = pd.DataFrame(records)

    # Pivot for heatmap
    pivot = div_df.pivot(index="field_id", columns="grower", values="shannon_h")
    pivot = pivot.reindex(sorted(div_df["field_id"].unique()))

    plt.figure(figsize=(8, 12))
    sns.heatmap(
        pivot,
        annot=True,
        fmt=".2f",
        cmap="YlGnBu",
        linewidths=0.5,
        cbar_kws={"label": "Shannon Diversity H'"},
    )
    plt.title("Crop Diversity by Field and Grower", fontsize=14, fontweight="bold")
    plt.xlabel("Grower")
    plt.ylabel("Field ID")
    plt.tight_layout()
    out_path = _plots_dir() / "cdl_diversity_heatmap.png"
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close()
    return out_path


def classify_rotation(sequence: str) -> str:
    """Classify a rotation sequence into broad categories."""
    seq = sequence.lower()
    corn_count = seq.count("corn")
    soy_count = seq.count("soybean")
    # Simple heuristics
    if corn_count >= 3 and soy_count <= 1:
        return "Continuous Corn"
    if corn_count >= 2 and soy_count >= 2:
        return "Corn-Soy Rotation"
    return "Mixed/Other"


def run_chi_square(rot_df: pd.DataFrame) -> dict:
    """Chi-square test of independence: rotation pattern × grower."""
    rot_df = rot_df.copy()
    rot_df["rotation_pattern"] = rot_df["rotation_sequence"].apply(classify_rotation)
    contingency = pd.crosstab(rot_df["grower"], rot_df["rotation_pattern"])

    chi2, p_val, dof, expected = chi2_contingency(contingency)

    out_path = _tables_dir() / "cdl_chi2_results.txt"
    with out_path.open("w", encoding="utf-8") as fh:
        fh.write("=" * 60 + "\n")
        fh.write("CDL ROTATION PATTERN ANALYSIS\n")
        fh.write("=" * 60 + "\n\n")
        fh.write("Contingency Table (Grower × Rotation Pattern):\n")
        fh.write(contingency.to_string())
        fh.write("\n\n")
        fh.write(f"Chi-square = {chi2:.3f}, df = {dof}, p = {p_val:.4f}\n")
        if p_val < 0.05:
            fh.write("  => Significant association between grower and rotation pattern\n")
        else:
            fh.write("  => No significant association between grower and rotation pattern\n")
        fh.write("\nExpected frequencies:\n")
        fh.write(pd.DataFrame(expected, index=contingency.index, columns=contingency.columns).round(2).to_string())
        fh.write("\n")

    return {
        "chi2": chi2,
        "p_value": p_val,
        "dof": dof,
        "contingency": contingency.to_dict(),
    }


def analyze_cdl() -> dict:
    """Run full CDL analysis and return paths + stats."""
    comp_df = load_cdl_data()
    rot_df = load_rotation_data()

    stacked_path = plot_stacked_bars(comp_df)
    heatmap_path = plot_diversity_heatmap(comp_df)
    chi2_results = run_chi_square(rot_df)

    return {
        "stacked_bars": str(stacked_path),
        "diversity_heatmap": str(heatmap_path),
        "chi2": chi2_results,
    }


if __name__ == "__main__":
    results = analyze_cdl()
    print(f"Stacked bars saved to: {results['stacked_bars']}")
    print(f"Diversity heatmap saved to: {results['diversity_heatmap']}")
    print(f"Chi-square stats saved to: {_tables_dir() / 'cdl_chi2_results.txt'}")
    print(
        f"Chi-square = {results['chi2']['chi2']:.3f}, "
        f"p = {results['chi2']['p_value']:.4f}"
    )
