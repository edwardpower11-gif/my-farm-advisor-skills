#!/usr/bin/env python3
# pyright: reportAttributeAccessIssue=false
"""
eda_field_season_dashboard.py - Field-season weather & NDVI storyline dashboard.

Creates a 4-panel stacked figure for a single field-year:
  - NDVI time series (Sentinel-2)
  - Daily precipitation
  - Temperature extremes + mean
  - Cumulative GDD (base 10°C)

Input:  per-field weather CSV, CDL year table, Sentinel NDVI rasters, field boundary
Output: field_reports_dir / field_season_dashboard_{YEAR}.png
        field_reports_dir / field_season_events_{YEAR}.json
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import geopandas as gpd
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import rasterio
from rasterio.mask import mask as rio_mask

_SCRIPTS_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_SCRIPTS_DIR))
sys.path.insert(0, str(_SCRIPTS_DIR / "lib"))

from lib.paths import (  # noqa: E402
    farm_cdl_year_table_path,
    field_boundary_path,
    field_reports_dir,
    field_satellite_dir,
    field_weather_path,
)

GROWER = "central-ne-grower"
FARM = "central-ne-farm"
FIELD_SLUG = "osm-1275755429"
YEAR = 2023


def calc_gdd(temp_min: float, temp_max: float, base: float = 10.0) -> float:
    """Calculate daily Growing Degree Days."""
    t_avg = (temp_min + temp_max) / 2
    return max(0.0, t_avg - base)


def load_weather(year: int) -> pd.DataFrame:
    """Load per-field daily weather and filter to the target year."""
    path = field_weather_path(GROWER, FARM, FIELD_SLUG)
    df = pd.read_csv(path, parse_dates=["date"])
    df = df[df["date"].dt.year == year].copy()
    df = df.sort_values("date").reset_index(drop=True)
    return df


def load_crop_name(year: int) -> str:
    """Load the dominant CDL crop name for this field-year."""
    path = farm_cdl_year_table_path(GROWER, FARM, year)
    df = pd.read_csv(path)
    # field_id values in CDL tables are lowercase-ish; match case-insensitively
    row = df[df["field_id"].str.lower() == FIELD_SLUG.lower()]
    if row.empty:
        return "Unknown"
    # Prefer the row with the highest percentage when multiple crops exist
    row = row.sort_values("pct", ascending=False).iloc[0]
    return str(row["crop_name"])


def build_ndvi_series(year: int) -> pd.DataFrame:
    """Build a chronological (date, mean_ndvi) DataFrame from Sentinel-2 NDVI rasters."""
    sentinel_year_dir = field_satellite_dir(GROWER, FARM, FIELD_SLUG) / "sentinel" / str(year)
    if not sentinel_year_dir.exists():
        print(f"  Warning: Sentinel directory not found: {sentinel_year_dir}")
        return pd.DataFrame(columns=["date", "mean_ndvi"])

    boundary_gdf = gpd.read_file(field_boundary_path(GROWER, FARM, FIELD_SLUG))

    records = []
    pattern = re.compile(r"^sentinel_(\d{8})$")
    for folder in sorted(sentinel_year_dir.iterdir()):
        if not folder.is_dir():
            continue
        m = pattern.match(folder.name)
        if not m:
            continue
        date_str = m.group(1)
        scene_date = pd.to_datetime(date_str, format="%Y%m%d")
        ndvi_path = folder / f"{folder.name}_ndvi.tif"
        if not ndvi_path.exists():
            continue

        with rasterio.open(ndvi_path) as src:
            # Reproject boundary to raster CRS
            boundary_proj = boundary_gdf.to_crs(src.crs)
            geom = [boundary_proj.geometry.iloc[0].__geo_interface__]
            try:
                out_image, out_transform = rio_mask(src, geom, crop=True, all_touched=True)
            except Exception as exc:
                print(f"  Warning: Could not mask {ndvi_path}: {exc}")
                continue

            data = out_image[0]
            nodata = src.nodata
            valid_mask = np.isfinite(data)
            if nodata is not None and not np.isnan(nodata):
                valid_mask &= data != nodata
            valid = data[valid_mask]

            if valid.size == 0:
                continue

            mean_ndvi = float(np.mean(valid))
            records.append({"date": scene_date, "mean_ndvi": mean_ndvi})

    df = pd.DataFrame(records)
    if not df.empty:
        df = df.sort_values("date").reset_index(drop=True)
    return df


def detect_events(weather_df: pd.DataFrame, ndvi_df: pd.DataFrame) -> dict:
    """Detect heavy rain, hot streaks, and NDVI jump/drop."""
    events = {
        "heavy_rain_days": [],
        "hot_streaks": [],
        "ndvi_biggest_jump": None,
        "ndvi_biggest_drop": None,
    }

    # Heavy rain: > 90th percentile OR > 20 mm
    if not weather_df.empty and "PRECTOTCORR" in weather_df.columns:
        precip = weather_df["PRECTOTCORR"]
        threshold = max(precip.quantile(0.90), 20.0)
        heavy = weather_df[precip > threshold].copy()
        for _, row in heavy.iterrows():
            events["heavy_rain_days"].append(
                {
                    "date": row["date"].strftime("%Y-%m-%d"),
                    "precip_mm": round(float(row["PRECTOTCORR"]), 1),
                    "threshold_mm": round(float(threshold), 1),
                }
            )

    # Hot streaks: T2M_MAX > 32°C for 3+ consecutive days
    if not weather_df.empty and "T2M_MAX" in weather_df.columns:
        df = weather_df.copy()
        df["hot"] = df["T2M_MAX"] > 32.0
        streak_start = None
        streak_len = 0
        for idx, row in df.iterrows():
            if row["hot"]:
                if streak_start is None:
                    streak_start = row["date"]
                streak_len += 1
            else:
                if streak_len >= 3:
                    events["hot_streaks"].append(
                        {
                            "start": streak_start.strftime("%Y-%m-%d"),
                            "end": df.loc[idx - 1, "date"].strftime("%Y-%m-%d"),
                            "length_days": int(streak_len),
                            "max_temp_c": round(float(df.loc[idx - 1, "T2M_MAX"]), 1),
                        }
                    )
                streak_start = None
                streak_len = 0
        # trailing streak
        if streak_len >= 3:
            events["hot_streaks"].append(
                {
                    "start": streak_start.strftime("%Y-%m-%d"),
                    "end": df.iloc[-1]["date"].strftime("%Y-%m-%d"),
                    "length_days": int(streak_len),
                    "max_temp_c": round(float(df.iloc[-1]["T2M_MAX"]), 1),
                }
            )

    # NDVI biggest jump/drop between consecutive scenes
    if not ndvi_df.empty and len(ndvi_df) >= 2:
        ndvi_df = ndvi_df.copy()
        ndvi_df["delta"] = ndvi_df["mean_ndvi"].diff()
        max_jump_idx = ndvi_df["delta"].idxmax()
        max_drop_idx = ndvi_df["delta"].idxmin()
        if pd.notna(max_jump_idx):
            row = ndvi_df.loc[max_jump_idx]
            prev = ndvi_df.loc[max_jump_idx - 1]
            events["ndvi_biggest_jump"] = {
                "date": row["date"].strftime("%Y-%m-%d"),
                "mean_ndvi": round(float(row["mean_ndvi"]), 3),
                "delta": round(float(row["delta"]), 3),
                "previous_date": prev["date"].strftime("%Y-%m-%d"),
            }
        if pd.notna(max_drop_idx):
            row = ndvi_df.loc[max_drop_idx]
            prev = ndvi_df.loc[max_drop_idx - 1]
            events["ndvi_biggest_drop"] = {
                "date": row["date"].strftime("%Y-%m-%d"),
                "mean_ndvi": round(float(row["mean_ndvi"]), 3),
                "delta": round(float(row["delta"]), 3),
                "previous_date": prev["date"].strftime("%Y-%m-%d"),
            }

    return events


def add_annotations(ax, events: dict, weather_df: pd.DataFrame, ndvi_df: pd.DataFrame):
    """Add 2–4 short text callouts to the relevant panels."""
    # 1. Heavy rain on precip panel (ax index 1)
    precip_ax = ax[1]
    if events["heavy_rain_days"]:
        # Annotate each heavy rain day, alternating text position to avoid overlap
        for i, day in enumerate(events["heavy_rain_days"]):
            rain_date = pd.to_datetime(day["date"])
            rain_val = day["precip_mm"]
            # Alternate: first above, second below (or offset vertically)
            if i % 2 == 0:
                y_text = rain_val + 10
                va = "bottom"
            else:
                y_text = max(rain_val - 10, 2)
                va = "top"
            precip_ax.annotate(
                f"Heavy rain: {rain_val:.1f} mm",
                xy=(rain_date, rain_val),
                xytext=(rain_date, y_text),
                fontsize=8,
                color="darkblue",
                arrowprops=dict(arrowstyle="->", color="darkblue", lw=1),
                ha="center",
                va=va,
            )

    # 2. Hot streak on temperature panel (ax index 2)
    temp_ax = ax[2]
    # Add headroom so annotations don't get clipped at the top border
    if not weather_df.empty and "T2M_MAX" in weather_df.columns:
        current_top = temp_ax.get_ylim()[1]
        temp_ax.set_ylim(top=max(current_top, weather_df["T2M_MAX"].max() + 8))
    if events["hot_streaks"]:
        longest = max(events["hot_streaks"], key=lambda x: x["length_days"])
        start_dt = pd.to_datetime(longest["start"])
        # Find a date in the middle of the streak for annotation
        end_dt = pd.to_datetime(longest["end"])
        mid_dt = start_dt + (end_dt - start_dt) / 2
        temp_ax.annotate(
            f"Hot streak: {longest['length_days']} days >32°C",
            xy=(mid_dt, 34),
            xytext=(mid_dt, 40),
            fontsize=8,
            color="darkred",
            arrowprops=dict(arrowstyle="->", color="darkred", lw=1),
            ha="center",
        )

    # 3. NDVI biggest jump on NDVI panel (ax index 0)
    ndvi_ax = ax[0]
    if events["ndvi_biggest_jump"]:
        jump = events["ndvi_biggest_jump"]
        jump_date = pd.to_datetime(jump["date"])
        jump_val = jump["mean_ndvi"]
        ndvi_ax.annotate(
            f"NDVI jump: +{jump['delta']:.3f}",
            xy=(jump_date, jump_val),
            xytext=(jump_date, jump_val + 0.08),
            fontsize=8,
            color="green",
            arrowprops=dict(arrowstyle="->", color="green", lw=1),
            ha="center",
        )

    # 4. NDVI biggest drop on NDVI panel
    if events["ndvi_biggest_drop"]:
        drop = events["ndvi_biggest_drop"]
        drop_date = pd.to_datetime(drop["date"])
        drop_val = drop["mean_ndvi"]
        ndvi_ax.annotate(
            f"NDVI drop: {drop['delta']:.3f}",
            xy=(drop_date, drop_val),
            xytext=(drop_date, drop_val - 0.08),
            fontsize=8,
            color="brown",
            arrowprops=dict(arrowstyle="->", color="brown", lw=1),
            ha="center",
        )


def main():
    print("=" * 60)
    print("Field-Season Weather & NDVI Dashboard")
    print("=" * 60)

    # ------------------------------------------------------------------
    # Paths
    # ------------------------------------------------------------------
    reports_dir = field_reports_dir(GROWER, FARM, FIELD_SLUG)
    reports_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Load weather
    # ------------------------------------------------------------------
    print(f"\nLoading weather for {FIELD_SLUG} — {YEAR} ...")
    weather = load_weather(YEAR)
    print(f"  {len(weather)} daily records")

    # Growing season: April–October
    gs = weather[(weather["date"].dt.month >= 4) & (weather["date"].dt.month <= 10)].copy()
    print(f"  Growing season (Apr–Oct): {len(gs)} records")

    # ------------------------------------------------------------------
    # Load crop name
    # ------------------------------------------------------------------
    crop_name = load_crop_name(YEAR)
    print(f"  CDL crop: {crop_name}")

    # ------------------------------------------------------------------
    # Compute GDD
    # ------------------------------------------------------------------
    gs["GDD"] = gs.apply(
        lambda row: calc_gdd(row["T2M_MIN"], row["T2M_MAX"]), axis=1
    )
    gs["GDD_cumsum"] = gs["GDD"].cumsum()

    # ------------------------------------------------------------------
    # Build NDVI series
    # ------------------------------------------------------------------
    print(f"\nBuilding NDVI time series from Sentinel-2 ...")
    ndvi = build_ndvi_series(YEAR)
    print(f"  {len(ndvi)} valid NDVI scenes")

    # ------------------------------------------------------------------
    # Detect events
    # ------------------------------------------------------------------
    print("\nDetecting notable events ...")
    events = detect_events(gs, ndvi)
    print(f"  Heavy rain days: {len(events['heavy_rain_days'])}")
    print(f"  Hot streaks: {len(events['hot_streaks'])}")
    if events["ndvi_biggest_jump"]:
        print(f"  NDVI biggest jump: {events['ndvi_biggest_jump']['delta']:+.3f} on {events['ndvi_biggest_jump']['date']}")
    if events["ndvi_biggest_drop"]:
        print(f"  NDVI biggest drop: {events['ndvi_biggest_drop']['delta']:+.3f} on {events['ndvi_biggest_drop']['date']}")

    # ------------------------------------------------------------------
    # Build 4-panel figure
    # ------------------------------------------------------------------
    print("\nBuilding figure ...")
    fig, axes = plt.subplots(
        4, 1, figsize=(14, 14), sharex=True, gridspec_kw={"hspace": 0.08}
    )

    date_min = pd.Timestamp(f"{YEAR}-04-01")
    date_max = pd.Timestamp(f"{YEAR}-10-31")

    # ---- Panel 1: NDVI ----
    ax_ndvi = axes[0]
    if not ndvi.empty:
        ax_ndvi.plot(
            ndvi["date"],
            ndvi["mean_ndvi"],
            color="forestgreen",
            linewidth=1.5,
            marker="o",
            markersize=4,
            label="Mean NDVI",
        )
    ax_ndvi.set_ylabel("NDVI")
    ax_ndvi.set_ylim(-0.1, 1.0)
    ax_ndvi.set_title(
        f"Field {FIELD_SLUG} — {YEAR} — {crop_name}: Field-Season Weather & NDVI Storyline",
        fontsize=14,
        fontweight="bold",
        pad=10,
    )
    ax_ndvi.legend(loc="upper left")
    ax_ndvi.grid(True, alpha=0.3)
    ax_ndvi.set_xlim(date_min, date_max)
    # Sparsity caption
    scene_count = len(ndvi) if not ndvi.empty else 0
    ax_ndvi.text(
        0.02,
        0.02,
        f"NDVI shown at {scene_count} available Sentinel-2 acquisition dates; lines are linear interpolation between scenes, not daily measurements.",
        transform=ax_ndvi.transAxes,
        fontsize=7,
        color="gray",
        ha="left",
        va="bottom",
    )

    # ---- Panel 2: Precipitation ----
    ax_precip = axes[1]
    ax_precip.bar(
        gs["date"],
        gs["PRECTOTCORR"],
        color="steelblue",
        width=1.0,
        label="Daily precip",
    )
    ax_precip.set_ylabel("Precipitation (mm)")
    ax_precip.legend(loc="upper left")
    ax_precip.grid(True, alpha=0.3, axis="y")

    # ---- Panel 3: Temperature ----
    ax_temp = axes[2]
    ax_temp.fill_between(
        gs["date"],
        gs["T2M_MIN"],
        gs["T2M_MAX"],
        alpha=0.3,
        color="orange",
        label="Temp range",
    )
    ax_temp.plot(
        gs["date"], gs["T2M"], color="black", linewidth=1, label="Mean temp"
    )
    ax_temp.plot(
        gs["date"], gs["T2M_MAX"], color="red", alpha=0.5, linewidth=0.5, label="Max temp"
    )
    ax_temp.plot(
        gs["date"], gs["T2M_MIN"], color="blue", alpha=0.5, linewidth=0.5, label="Min temp"
    )
    ax_temp.axhline(y=32, color="darkred", linestyle="--", alpha=0.4, label="32°C")
    ax_temp.set_ylabel("Temperature (°C)")
    ax_temp.legend(loc="upper left", ncol=2, fontsize=8)
    ax_temp.grid(True, alpha=0.3)

    # ---- Panel 4: Cumulative GDD ----
    ax_gdd = axes[3]
    ax_gdd.plot(
        gs["date"], gs["GDD_cumsum"], color="green", linewidth=2, label="Cumulative GDD"
    )
    ax_gdd.set_ylabel("GDD (base 10°C)")
    ax_gdd.set_xlabel("Date")
    ax_gdd.legend(loc="upper left")
    ax_gdd.grid(True, alpha=0.3)
    ax_gdd.xaxis.set_major_locator(mdates.MonthLocator())
    ax_gdd.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    plt.setp(ax_gdd.xaxis.get_majorticklabels(), rotation=45)

    # ---- Annotations ----
    add_annotations(axes, events, gs, ndvi)

    plt.tight_layout()

    # ------------------------------------------------------------------
    # Save outputs
    # ------------------------------------------------------------------
    png_path = reports_dir / f"field_season_dashboard_{YEAR}.png"
    plt.savefig(png_path, dpi=150, bbox_inches="tight")
    plt.close()
    print(f"\n✓ Saved: {png_path}")

    json_path = reports_dir / f"field_season_events_{YEAR}.json"
    with open(json_path, "w") as jf:
        json.dump(events, jf, indent=2)
    print(f"✓ Saved: {json_path}")

    # ------------------------------------------------------------------
    # Printed summary
    # ------------------------------------------------------------------
    print("\n" + "=" * 60)
    print("Detected Events Summary")
    print("=" * 60)
    for day in events["heavy_rain_days"]:
        print(f"  Heavy rain  – {day['date']}: {day['precip_mm']:.1f} mm")
    for streak in events["hot_streaks"]:
        print(
            f"  Hot streak  – {streak['start']} to {streak['end']} "
            f"({streak['length_days']} days, max {streak['max_temp_c']:.1f}°C)"
        )
    if events["ndvi_biggest_jump"]:
        j = events["ndvi_biggest_jump"]
        print(f"  NDVI jump   – {j['date']}: +{j['delta']:.3f}")
    if events["ndvi_biggest_drop"]:
        d = events["ndvi_biggest_drop"]
        print(f"  NDVI drop   – {d['date']}: {d['delta']:.3f}")
    print("=" * 60)

    return png_path, json_path


if __name__ == "__main__":
    main()
