#!/usr/bin/env python3
"""Generate a static geospatial map of all field boundaries.

Produces:
- Static matplotlib map with county boundaries, field polygons colored by grower,
  and centroid markers labeled with field_id.

Can be imported or run standalone.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from shapely.geometry import Point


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


def generate_field_map() -> Path:
    """Create static map and return output path."""
    fields = load_field_boundaries()
    counties = load_counties()

    fig, ax = plt.subplots(figsize=(16, 10))

    # Plot county boundaries if available
    if counties is not None:
        counties.plot(ax=ax, color="none", edgecolor="gray", linewidth=0.5, alpha=0.6)

    # Plot fields colored by grower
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
        # Shorten label for readability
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

    # Legend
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


if __name__ == "__main__":
    path = generate_field_map()
    print(f"Field map saved to: {path}")
