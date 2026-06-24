#!/usr/bin/env python3
"""Analyze weather data across growers.

Produces:
- 30-day rolling mean temperature by grower
- Growing-season cumulative precipitation by grower/year
- Pooled correlation matrix across all fields with grower label

Can be imported or run standalone.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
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


def load_weather_data() -> pd.DataFrame:
    """Load all aggregated weather CSVs and tag with grower."""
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
            for weather_csv in sorted(tables_dir.glob("*weather_2021_2025.csv")):
                df = pd.read_csv(weather_csv)
                df["grower"] = grower_slug
                df["date"] = pd.to_datetime(df["date"])
                frames.append(df)
    if not frames:
        raise RuntimeError("No weather data found. Check DATA_PIPELINE_DATA_ROOT.")
    return pd.concat(frames, ignore_index=True)


def compute_gdd(df: pd.DataFrame, base_c: float = 10.0) -> pd.DataFrame:
    """Add GDD column: max(0, (T2M_MAX + T2M_MIN)/2 - base)."""
    df = df.copy()
    df["GDD"] = np.maximum(0, (df["T2M_MAX"] + df["T2M_MIN"]) / 2 - base_c)
    return df


def plot_rolling_temperature(df: pd.DataFrame, window: int = 30) -> Path:
    """30-day rolling mean temperature by grower with ±1 SD shaded."""
    df = df.sort_values(["grower", "field_id", "date"]).copy()
    df["rolling_T2M"] = df.groupby(["grower", "field_id"])["T2M"].transform(
        lambda x: x.rolling(window=window, min_periods=1).mean()
    )

    daily = df.groupby(["grower", "date"]).agg(
        mean_T2M=("rolling_T2M", "mean"),
        std_T2M=("rolling_T2M", "std")
    ).reset_index()

    plt.figure(figsize=(14, 6))
    growers = sorted(daily["grower"].unique())
    colors = sns.color_palette("Set2", n_colors=len(growers))
    for grower, color in zip(growers, colors):
        subset = daily[daily["grower"] == grower].sort_values("date")
        plt.plot(subset["date"], subset["mean_T2M"], label=grower, color=color, linewidth=1.5)
        plt.fill_between(
            subset["date"],
            subset["mean_T2M"] - subset["std_T2M"],
            subset["mean_T2M"] + subset["std_T2M"],
            color=color,
            alpha=0.2,
        )
    plt.title(f"{window}-Day Rolling Mean Temperature by Grower", fontsize=14, fontweight="bold")
    plt.xlabel("Date")
    plt.ylabel("Temperature (°C)")
    plt.legend(title="Grower")
    plt.tight_layout()
    out_path = _plots_dir() / "weather_rolling_temp.png"
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close()
    return out_path


def plot_growing_season_precip(df: pd.DataFrame) -> Path:
    """Annual growing-season (Apr–Sep) cumulative precipitation by grower and year."""
    df = df.copy()
    df["year"] = df["date"].dt.year
    df["month"] = df["date"].dt.month
    gs = df[(df["month"] >= 4) & (df["month"] <= 9)]
    annual = gs.groupby(["grower", "year"])["PRECTOTCORR"].sum().reset_index()
    annual.rename(columns={"PRECTOTCORR": "cumulative_precip_mm"}, inplace=True)

    plt.figure(figsize=(12, 6))
    growers = sorted(annual["grower"].unique())
    colors = sns.color_palette("Set2", n_colors=len(growers))
    x = np.arange(len(annual["year"].unique()))
    width = 0.25
    for i, (grower, color) in enumerate(zip(growers, colors)):
        subset = annual[annual["grower"] == grower].sort_values("year")
        plt.bar(x + i * width, subset["cumulative_precip_mm"], width, label=grower, color=color)
    plt.xticks(x + width, sorted(annual["year"].unique()))
    plt.title("Growing Season (Apr–Sep) Cumulative Precipitation", fontsize=14, fontweight="bold")
    plt.xlabel("Year")
    plt.ylabel("Cumulative Precipitation (mm)")
    plt.legend(title="Grower")
    plt.tight_layout()
    out_path = _plots_dir() / "weather_growing_season_precip.png"
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close()
    return out_path


def plot_correlation_matrix(df: pd.DataFrame) -> Path:
    """Pooled correlation matrix across all fields with grower label."""
    weather_vars = ["T2M", "T2M_MAX", "T2M_MIN", "PRECTOTCORR", "ALLSKY_SFC_SW_DWN", "RH2M", "WS10M"]
    corr_df = df[weather_vars + ["grower"]].copy()
    corr_matrix = corr_df[weather_vars].corr(method="pearson")

    plt.figure(figsize=(10, 8))
    sns.heatmap(
        corr_matrix,
        annot=True,
        fmt=".2f",
        cmap="coolwarm",
        center=0,
        square=True,
        linewidths=0.5,
        cbar_kws={"shrink": 0.8},
    )
    plt.title("Pooled Weather Variable Correlations (All Fields)", fontsize=14, fontweight="bold")
    plt.tight_layout()
    out_path = _plots_dir() / "weather_correlation_matrix.png"
    plt.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close()
    return out_path


def run_anova_gdd(df: pd.DataFrame) -> dict:
    """ANOVA comparing annual GDD across growers."""
    df = compute_gdd(df)
    df["year"] = df["date"].dt.year
    annual_gdd = df.groupby(["grower", "field_id", "year"])["GDD"].sum().reset_index()

    growers = sorted(annual_gdd["grower"].unique())
    groups = [annual_gdd[annual_gdd["grower"] == g]["GDD"].values for g in growers]
    f_stat, p_val = stats.f_oneway(*groups)

    return {
        "gdd_anova_f": f_stat,
        "gdd_anova_p": p_val,
        "gdd_summary": annual_gdd.groupby("grower")["GDD"].agg(["mean", "std", "min", "max"]).round(2).to_dict(),
    }


def analyze_weather() -> dict:
    """Run full weather analysis and return paths + stats."""
    df = load_weather_data()

    rolling_path = plot_rolling_temperature(df)
    precip_path = plot_growing_season_precip(df)
    corr_path = plot_correlation_matrix(df)
    gdd_stats = run_anova_gdd(df)

    return {
        "rolling_temp": str(rolling_path),
        "growing_season_precip": str(precip_path),
        "correlation_matrix": str(corr_path),
        "gdd_stats": gdd_stats,
    }


if __name__ == "__main__":
    results = analyze_weather()
    print(f"Rolling temp saved to: {results['rolling_temp']}")
    print(f"Growing season precip saved to: {results['growing_season_precip']}")
    print(f"Correlation matrix saved to: {results['correlation_matrix']}")
    print(
        f"GDD ANOVA: F={results['gdd_stats']['gdd_anova_f']:.3f}, "
        f"p={results['gdd_stats']['gdd_anova_p']:.4f}"
    )
