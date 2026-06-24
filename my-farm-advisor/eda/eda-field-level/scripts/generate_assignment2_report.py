#!/usr/bin/env python3
"""Generate a single-page HTML report for Assignment 2 field-level EDA.

Orchestrates all analysis scripts and renders a self-contained HTML file
with embedded base64 images.
"""
from __future__ import annotations

import base64
import os
import sys
from datetime import datetime
from pathlib import Path

# Add sibling scripts to path for import
_SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(_SCRIPT_DIR))

import analyze_boundaries
import analyze_cdl
import analyze_weather
import generate_field_map


def _data_root() -> Path:
    raw = os.environ.get("DATA_PIPELINE_DATA_ROOT", str(Path.home() / "my-farm-advisor-runtime"))
    return Path(raw) / "data-pipeline"


def _output_dir() -> Path:
    out = _data_root() / "eda" / "field-level"
    out.mkdir(parents=True, exist_ok=True)
    return out


def _img_to_base64(path: Path) -> str:
    with path.open("rb") as fh:
        data = fh.read()
    ext = path.suffix.lstrip(".")
    if ext == "jpg":
        ext = "jpeg"
    return f"data:image/{ext};base64,{base64.b64encode(data).decode()}"


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Assignment 2 — Field-Level EDA Report</title>
<style>
body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; max-width: 1200px; margin: 0 auto; padding: 20px; line-height: 1.6; color: #333; }
h1 { border-bottom: 3px solid #2c3e50; padding-bottom: 10px; color: #2c3e50; }
h2 { border-bottom: 2px solid #3498db; padding-bottom: 6px; color: #2980b9; margin-top: 40px; }
h3 { color: #555; margin-top: 30px; }
.summary { background: #f8f9fa; border-left: 4px solid #3498db; padding: 15px; margin: 20px 0; }
.figure { margin: 25px 0; text-align: center; }
.figure img { max-width: 100%; height: auto; border: 1px solid #ddd; border-radius: 4px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
.caption { font-size: 0.9em; color: #666; margin-top: 8px; }
table { border-collapse: collapse; width: 100%; margin: 15px 0; }
th, td { border: 1px solid #ddd; padding: 10px; text-align: left; }
th { background: #3498db; color: white; }
tr:nth-child(even) { background: #f2f2f2; }
.stats-box { background: #fff3cd; border-left: 4px solid #ffc107; padding: 12px; margin: 15px 0; }
.footer { margin-top: 60px; padding-top: 20px; border-top: 1px solid #ddd; font-size: 0.85em; color: #888; text-align: center; }
</style>
</head>
<body>
<h1>Assignment 2 — Field-Level Exploratory Data Analysis</h1>

<div class="summary">
<strong>Dataset Summary:</strong>
<ul>
<li><strong>Growers:</strong> {{ growers|join(", ") }}</li>
<li><strong>Fields:</strong> {{ total_fields }} total ({{ fields_per_grower }} per grower)</li>
<li><strong>Time Period:</strong> {{ start_year }}–{{ end_year }}</li>
<li><strong>Weather Variables:</strong> {{ weather_vars|join(", ") }}</li>
<li><strong>CDL Coverage:</strong> {{ cdl_years }} years of crop history</li>
<li><strong>Generated:</strong> {{ generated_at }}</li>
</ul>
</div>

<h2>1. Field Boundaries</h2>

<div class="figure">
<img src="{{ boundary_histogram }}" alt="Field Area Histogram">
<div class="caption">Figure 1.1 — Field area distribution histogram by grower</div>
</div>

<div class="figure">
<img src="{{ boundary_boxplot }}" alt="Field Area Box Plot">
<div class="caption">Figure 1.2 — Field area box plot by grower with mean annotations</div>
</div>

<div class="stats-box">
<strong>Statistical Test — Kruskal-Wallis</strong><br>
H = {{ boundary_stats.kruskal_h|round(3) }}, p = {{ boundary_stats.kruskal_p|round(4) }}
{% if boundary_stats.kruskal_p < 0.05 %}
<br><span style="color:green;">✓ Significant differences between growers (p < 0.05)</span>
{% else %}
<br><span style="color:red;">✗ No significant differences between growers (p ≥ 0.05)</span>
{% endif %}
</div>

<h3>Pairwise Comparisons (Mann-Whitney U)</h3>
<table>
<tr><th>Comparison</th><th>U Statistic</th><th>p-value</th><th>Significant?</th></tr>
{% for pair in boundary_stats.pairwise %}
<tr>
<td>{{ pair.group1 }} vs {{ pair.group2 }}</td>
<td>{{ pair.U_statistic|round(1) }}</td>
<td>{{ pair.p_value|round(4) }}</td>
<td>{% if pair.p_value < 0.05 %}<strong>Yes *</strong>{% else %}No{% endif %}</td>
</tr>
{% endfor %}
</table>

<h2>2. Weather Analysis ({{ start_year }}–{{ end_year }})</h2>

<div class="figure">
<img src="{{ weather_rolling_temp }}" alt="Rolling Temperature">
<div class="caption">Figure 2.1 — 30-day rolling mean temperature by grower (shaded = ±1 SD)</div>
</div>

<div class="figure">
<img src="{{ weather_precip }}" alt="Growing Season Precipitation">
<div class="caption">Figure 2.2 — Growing season (Apr–Sep) cumulative precipitation by grower and year</div>
</div>

<div class="figure">
<img src="{{ weather_corr }}" alt="Weather Correlation Matrix">
<div class="caption">Figure 2.3 — Pooled weather variable correlation matrix across all 30 fields</div>
</div>

<div class="stats-box">
<strong>Growing Degree Days (GDD) ANOVA</strong><br>
Base temperature = 10°C | GDD = max(0, (T2M_MAX + T2M_MIN)/2 − 10)<br>
F = {{ gdd_stats.gdd_anova_f|round(3) }}, p = {{ gdd_stats.gdd_anova_p|round(4) }}
{% if gdd_stats.gdd_anova_p < 0.05 %}
<br><span style="color:green;">✓ Significant differences in annual GDD across growers</span>
{% else %}
<br><span style="color:red;">✗ No significant differences in annual GDD across growers</span>
{% endif %}
</div>

<h2>3. CDL / Cropland Data Layer</h2>

<div class="figure">
<img src="{{ cdl_stacked }}" alt="CDL Stacked Bars">
<div class="caption">Figure 3.1 — Five-year crop composition stacked bar chart per field</div>
</div>

<div class="figure">
<img src="{{ cdl_heatmap }}" alt="CDL Diversity Heatmap">
<div class="caption">Figure 3.2 — Crop diversity (Shannon H') heatmap by field and grower</div>
</div>

<div class="stats-box">
<strong>Rotation Pattern Analysis — Chi-Square Test of Independence</strong><br>
χ² = {{ chi2.chi2|round(3) }}, df = {{ chi2.dof }}, p = {{ chi2.p_value|round(4) }}
{% if chi2.p_value < 0.05 %}
<br><span style="color:green;">✓ Significant association between grower and rotation pattern</span>
{% else %}
<br><span style="color:red;">✗ No significant association between grower and rotation pattern</span>
{% endif %}
</div>

<h2>4. Geospatial Field Maps</h2>

<h3>4.1 Aggregate Map — All Growers</h3>
<div class="figure">
<img src="{{ field_map_aggregate }}" alt="Aggregate Field Map">
<div class="caption">Figure 4.1 — Static map of all 30 field boundaries colored by grower, with county boundaries and field ID labels</div>
</div>

<h3>4.2 Per-Grower Maps</h3>

{% for grower, img in field_maps_per_grower.items() %}
<div class="figure">
<img src="{{ img }}" alt="{{ grower }} Field Map">
<div class="caption">Figure 4.{{ loop.index + 1 }} — {{ grower.replace('-', ' ').title() }} field boundaries</div>
</div>
{% endfor %}

<div class="footer">
Generated by <code>eda-field-level</code> subskill on {{ generated_at }}.<br>
My Farm Advisor — Assignment 2 Field-Level EDA
</div>
</body>
</html>
"""


def generate_report() -> Path:
    """Run all analyses and render the HTML report."""
    try:
        import jinja2
    except ImportError:
        print("ERROR: jinja2 is required. Install with: pip install jinja2")
        sys.exit(1)

    print("Running boundary analysis...")
    boundary_results = analyze_boundaries.analyze_boundaries()

    print("Running weather analysis...")
    weather_results = analyze_weather.analyze_weather()

    print("Running CDL analysis...")
    cdl_results = analyze_cdl.analyze_cdl()

    print("Generating field maps...")
    map_results = generate_field_map.generate_field_map()

    # Embed images as base64
    field_maps_per_grower = {
        grower: _img_to_base64(Path(path))
        for grower, path in map_results["per_grower"].items()
    }

    context = {
        "growers": ["northern-il-grower", "northern-iowa-grower", "central-ne-grower"],
        "total_fields": 30,
        "fields_per_grower": 10,
        "start_year": 2021,
        "end_year": 2025,
        "weather_vars": ["T2M", "T2M_MAX", "T2M_MIN", "PRECTOTCORR", "ALLSKY_SFC_SW_DWN", "RH2M", "WS10M"],
        "cdl_years": 5,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "boundary_histogram": _img_to_base64(Path(boundary_results["histogram"])),
        "boundary_boxplot": _img_to_base64(Path(boundary_results["boxplot"])),
        "boundary_stats": boundary_results["stats"],
        "weather_rolling_temp": _img_to_base64(Path(weather_results["rolling_temp"])),
        "weather_precip": _img_to_base64(Path(weather_results["growing_season_precip"])),
        "weather_corr": _img_to_base64(Path(weather_results["correlation_matrix"])),
        "gdd_stats": weather_results["gdd_stats"],
        "cdl_stacked": _img_to_base64(Path(cdl_results["stacked_bars"])),
        "cdl_heatmap": _img_to_base64(Path(cdl_results["diversity_heatmap"])),
        "chi2": cdl_results["chi2"],
        "field_map_aggregate": _img_to_base64(Path(map_results["aggregate"])),
        "field_maps_per_grower": field_maps_per_grower,
    }

    template = jinja2.Template(HTML_TEMPLATE)
    html = template.render(**context)

    out_path = _output_dir() / "report.html"
    with out_path.open("w", encoding="utf-8") as fh:
        fh.write(html)

    return out_path


if __name__ == "__main__":
    report_path = generate_report()
    print(f"\n✓ Report saved to: {report_path}")
    print(f"  Open in browser: file://{report_path}")
