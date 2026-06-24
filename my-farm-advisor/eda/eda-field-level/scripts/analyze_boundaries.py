#!/usr/bin/env python3
"""Analyze field boundaries across growers.

Produces:
- Histogram of area_acres by grower
- Box plot of area_acres by grower
- Kruskal-Wallis + Mann-Whitney U post-hoc tests

Can be imported or run standalone.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from scipy import stats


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


def load_boundary_data() -> pd.DataFrame:
    """Load field boundary GeoJSONs and return a DataFrame with area_acres and grower."""
    growers_root = _data_root() / "growers"
    records: list[dict] = []
    for grower_dir in sorted(growers_root.glob("*")):
        if not grower_dir.is_dir():
            continue
        grower_slug = grower_dir.name
        for farm_dir in sorted((grower_dir / "farms").glob("*")):
            if not farm_dir.is_dir():
                continue
            boundary_path = farm_dir / "boundary" / "field_boundaries.geojson"
            if not boundary_path.exists():
                continue
            with boundary_path.open("r", encoding="utf-8") as fh:
                geojson = json.load(fh)
            for feature in geojson.get("features", []):
                props = feature.get("properties", {})
                records.append(
                    {
                        "grower": grower_slug,
                        "field_id": props.get("field_id"),
                        "county_name": props.get("county_name"),
                        "area_acres": float(props.get("area_acres", 0)),
                    }
                )
    return pd.DataFrame(records)


def plot_histogram(df: pd.DataFrame) -> Path:
    """Histogram of field area by grower."""
    fig, axes = plt.subplots(1, 3, figsize=(15, 5), sharey=True)
    growers = sorted(df["grower"].unique())
    colors = sns.color_palette("Set2", n_colors=len(growers))
    for ax, grower, color in zip(axes, growers, colors):
        subset = df[df["grower"] == grower]
        sns.histplot(subset["area_acres"], bins=8, kde=True, ax=ax, color=color)
        ax.set_title(grower.replace("-", " ").title())
        ax.set_xlabel("Area (acres)")
        ax.set_ylabel("Count")
    fig.suptitle("Field Area Distribution by Grower", fontsize=14, fontweight="bold")
    plt.tight_layout()
    out_path = _plots_dir() / "boundary_histogram.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def plot_boxplot(df: pd.DataFrame) -> Path:
    """Box plot of field area by grower."""
    plt.figure(figsize=(10, 6))
    sns.boxplot(data=df, x="grower", y="area_acres", hue="grower", palette="Set2", legend=False)
    plt.title("Field Area by Grower", fontsize=14, fontweight="bold")
    plt.xlabel("Grower")
    plt.ylabel("Area (acres)")
    # Annotate means
    means = df.groupby("grower")["area_acres"].mean()
    for i, (grower, mean_val) in enumerate(means.items()):
        plt.text(i, mean_val, f"μ={mean_val:.1f}", ha="center", va="bottom", fontsize=9)
    plt.tight_layout()
    out_path = _plots_dir() / "boundary_boxplot.png"
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close()
    return out_path


def run_statistical_tests(df: pd.DataFrame) -> dict:
    """Kruskal-Wallis + Mann-Whitney U post-hoc."""
    growers = sorted(df["grower"].unique())
    groups = [df[df["grower"] == g]["area_acres"].values for g in growers]

    # Kruskal-Wallis
    h_stat, p_kw = stats.kruskal(*groups)

    # Mann-Whitney U pairwise
    pairwise_results = []
    for i in range(len(growers)):
        for j in range(i + 1, len(growers)):
            g1 = df[df["grower"] == growers[i]]["area_acres"]
            g2 = df[df["grower"] == growers[j]]["area_acres"]
            u_stat, p_mw = stats.mannwhitneyu(g1, g2, alternative="two-sided")
            pairwise_results.append(
                {
                    "group1": growers[i],
                    "group2": growers[j],
                    "U_statistic": u_stat,
                    "p_value": p_mw,
                }
            )

    results = {
        "kruskal_h": h_stat,
        "kruskal_p": p_kw,
        "pairwise": pairwise_results,
        "summary": df.groupby("grower")["area_acres"].agg(["count", "mean", "median", "std", "min", "max"]).round(2).to_dict(),
    }

    # Save text summary
    out_path = _tables_dir() / "boundary_stats.txt"
    with out_path.open("w", encoding="utf-8") as fh:
        fh.write("=" * 60 + "\n")
        fh.write("FIELD BOUNDARY STATISTICAL ANALYSIS\n")
        fh.write("=" * 60 + "\n\n")
        fh.write(f"Kruskal-Wallis H = {h_stat:.3f}, p = {p_kw:.4f}\n")
        if p_kw < 0.05:
            fh.write("  => Significant differences between growers (p < 0.05)\n")
        else:
            fh.write("  => No significant differences between growers (p >= 0.05)\n")
        fh.write("\n")
        fh.write("Pairwise Mann-Whitney U Tests:\n")
        fh.write("-" * 60 + "\n")
        for r in pairwise_results:
            sig = "*" if r["p_value"] < 0.05 else ""
            fh.write(
                f"  {r['group1']} vs {r['group2']}: "
                f"U={r['U_statistic']:.1f}, p={r['p_value']:.4f} {sig}\n"
            )
        fh.write("\n")
        fh.write("Descriptive Statistics:\n")
        fh.write("-" * 60 + "\n")
        summary_df = df.groupby("grower")["area_acres"].agg(["count", "mean", "median", "std", "min", "max"]).round(2)
        fh.write(summary_df.to_string())
        fh.write("\n")
    return results


def analyze_boundaries() -> dict:
    """Run full boundary analysis and return paths + stats."""
    df = load_boundary_data()
    if df.empty:
        raise RuntimeError("No boundary data found. Check DATA_PIPELINE_DATA_ROOT.")

    hist_path = plot_histogram(df)
    box_path = plot_boxplot(df)
    stats_results = run_statistical_tests(df)

    return {
        "histogram": str(hist_path),
        "boxplot": str(box_path),
        "stats": stats_results,
    }


if __name__ == "__main__":
    results = analyze_boundaries()
    print(f"Histogram saved to: {results['histogram']}")
    print(f"Box plot saved to: {results['boxplot']}")
    print(f"Stats saved to: {_tables_dir() / 'boundary_stats.txt'}")
    print(f"Kruskal-Wallis H={results['stats']['kruskal_h']:.3f}, p={results['stats']['kruskal_p']:.4f}")
