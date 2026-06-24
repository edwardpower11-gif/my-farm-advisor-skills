#!/usr/bin/env python3
"""Generate static geospatial maps of field boundaries.

Produces:
- Aggregate map with all fields colored by grower
- Individual per-grower maps showing only that grower's fields

Can be imported or run standalone.
"""
from __future__ import annotations

import os
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns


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


def load_field_boundaries() -> gpd.GeoDataFrame:
    """Load all field boundaries into a GeoDataFrame."""
    growers_root = _data_root() / "growers"
    frames: list[gpd.GeoDataFrame] = []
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
            gdf = gpd.read_file(boundary_path)
            gdf["grower"] = grower_slug
            frames.append(gdf)
    if not frames:
        raise RuntimeError("No boundary data found. Check DATA_PIPELINE_DATA_ROOT.")
    return pd.concat(frames, ignore_index=True)


def load_counties() -> gpd.GeoDataFrame | None:
    """Load shared US counties GeoJSON if available."""
    counties_path = _data_root() / "shared" / "geoadmin" / "counties" / "counties_usa.geojson"
    if counties_path.exists():
        return gpd.read_file(counties_path)
    return None


def _plot_map(fields: gpd.GeoDataFrame, title: str, color: str | None = None) -> plt.Figure:
    """Create a map figure for the given fields."""
    counties = load_counties()
    fig, ax = plt.subplots(figsize=(12, 10))

    if counties is not None:
        counties.plot(ax=ax, color="none", edgecolor="gray", linewidth=0.5, alpha=0.6)

    plot_color = color if color else "steelblue"
    fields.plot(
        ax=ax,
        color=plot_color,
        edgecolor="black",
        linewidth=0.5,
        alpha=0.7,
    )

    # Add centroid markers and labels
    for _, row in fields.iterrows():
        centroid = row.geometry.centroid
        ax.plot(centroid.x, centroid.y, "k.", markersize=4)
        label = row["field_id"].replace("osm-", "")
        ax.annotate(
            label,
            (centroid.x, centroid.y),
            fontsize=5,
            ha="center",
            va="bottom",
            xytext=(0, 3),
            textcoords="offset points",
        )

    ax.set_title(title, fontsize=14, fontweight="bold")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    plt.tight_layout()
    return fig


def generate_aggregate_map(fields: gpd.GeoDataFrame) -> Path:
    """Create aggregate map with all growers and return path."""
    fig, ax = plt.subplots(figsize=(16, 10))
    counties = load_counties()

    if counties is not None:
        counties.plot(ax=ax, color="none", edgecolor="gray", linewidth=0.5, alpha=0.6)

    growers = sorted(fields["grower"].unique())
    colors = sns.color_palette("Set2", n_colors=len(growers))
    color_map = dict(zip(growers, colors))

    for grower in growers:
        subset = fields[fields["grower"] == grower]
        subset.plot(
            ax=ax,
            color=color_map[grower],
            edgecolor="black",
            linewidth=0.5,
            alpha=0.7,
            label=grower,
        )

    # Add centroid markers and labels
    for _, row in fields.iterrows():
        centroid = row.geometry.centroid
        ax.plot(centroid.x, centroid.y, "k.", markersize=4)
        label = row["field_id"].replace("osm-", "")
        ax.annotate(
            label,
            (centroid.x, centroid.y),
            fontsize=5,
            ha="center",
            va="bottom",
            xytext=(0, 3),
            textcoords="offset points",
        )

    ax.set_title("Field Boundaries by Grower", fontsize=16, fontweight="bold")
    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")

    handles = [
        plt.Rectangle((0, 0), 1, 1, facecolor=color_map[g], edgecolor="black", alpha=0.7)
        for g in growers
    ]
    ax.legend(handles, growers, title="Grower", loc="upper right")

    plt.tight_layout()
    out_path = _plots_dir() / "field_map.png"
    fig.savefig(out_path, dpi=300, bbox_inches="tight")
    plt.close(fig)
    return out_path


def generate_per_grower_maps(fields: gpd.GeoDataFrame) -> dict[str, Path]:
    """Create individual maps for each grower and return dict of paths."""
    growers = sorted(fields["grower"].unique())
    colors = sns.color_palette("Set2", n_colors=len(growers))
    color_map = dict(zip(growers, colors))

    paths: dict[str, Path] = {}
    for grower in growers:
        subset = fields[fields["grower"] == grower].copy()
        title = f"{grower.replace('-', ' ').title()} — Field Boundaries"
        fig = _plot_map(subset, title, color=color_map[grower])
        out_path = _plots_dir() / f"field_map_{grower}.png"
        fig.savefig(out_path, dpi=300, bbox_inches="tight")
        plt.close(fig)
        paths[grower] = out_path
        print(f"  {grower} map saved to: {out_path}")

    return paths


def generate_field_map() -> dict:
    """Run full map generation and return all paths."""
    fields = load_field_boundaries()

    print("Generating aggregate map...")
    aggregate_path = generate_aggregate_map(fields)
    print(f"  Aggregate map saved to: {aggregate_path}")

    print("Generating per-grower maps...")
    per_grower_paths = generate_per_grower_maps(fields)

    return {
        "aggregate": str(aggregate_path),
        "per_grower": {k: str(v) for k, v in per_grower_paths.items()},
    }


if __name__ == "__main__":
    results = generate_field_map()
    print(f"\nAggregate map: {results['aggregate']}")
    print("Per-grower maps:")
    for grower, path in results["per_grower"].items():
        print(f"  {grower}: {path}")
