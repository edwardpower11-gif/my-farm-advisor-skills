---
name: eda-field-level
description: Field-level exploratory data analysis for multi-grower agricultural datasets. Analyze field boundaries, weather, and CDL data across growers with static visualizations and statistical tests.
version: 1.0.0
author: Boreal Bytes
tags: [eda, field-level, multi-grower, boundaries, weather, cdl, visualization]
---

# Workflow: eda-field-level

## Description

Analyze field-level agricultural data across multiple growers using standard Python libraries (pandas, geopandas, matplotlib, seaborn, scipy). This workflow produces static statistical visualizations, comparison tests, correlation analyses, and geospatial maps — all routed through reusable scripts that can be run standalone or orchestrated by a report generator.

## When to Use This Workflow

- **Multi-grower comparisons**: Compare field boundaries, weather, or crop patterns across growers
- **Field-level EDA**: Understand distributions, trends, and relationships at the field scale
- **Assignment reporting**: Generate a single-page HTML report summarizing all analyses
- **Static outputs only**: No interactive dashboards — publication-ready PNG and HTML

## Prerequisites

```bash
pip install pandas geopandas matplotlib seaborn scipy numpy jinja2
```

## Data Requirements

This workflow expects the standard My Farm Advisor runtime tree:

```
${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/
  <grower-slug>/farms/<farm-slug>/
    boundary/field_boundaries.geojson
    derived/tables/<prefix>_weather_2021_2025.csv
    derived/tables/<prefix>_cdl_2021_2025_full_composition.csv
    derived/tables/<prefix>_crop_rotation.csv
```

## Quick Start

### Run the full report generator

```bash
export DATA_PIPELINE_DATA_ROOT="$HOME/my-farm-advisor-runtime"
cd my-farm-advisor/eda/eda-field-level/scripts
python generate_assignment2_report.py
```

Output:
- `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/eda/field-level/report.html`
- `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/eda/field-level/plots/*.png`

### Run individual analysis scripts

```bash
export DATA_PIPELINE_DATA_ROOT="$HOME/my-farm-advisor-runtime"
cd my-farm-advisor/eda/eda-field-level/scripts

# Field boundaries
python analyze_boundaries.py

# Weather
python analyze_weather.py

# CDL / Cropland
python analyze_cdl.py

# Geospatial map
python generate_field_map.py
```

## Analyses by Category

### 1. Field Boundaries

| # | Type | Output |
|---|------|--------|
| 1.1 | Histogram of `area_acres` by grower | `plots/boundary_histogram.png` |
| 1.2 | Box plot of `area_acres` by grower | `plots/boundary_boxplot.png` |
| 1.3 | Kruskal-Wallis + Mann-Whitney U post-hoc | Console + `plots/boundary_stats.txt` |
| 1.4 | Static geospatial map of all fields | `plots/field_map.png` |

### 2. Weather (2021–2025)

| # | Type | Output |
|---|------|--------|
| 2.1 | 30-day rolling mean temperature by grower | `plots/weather_rolling_temp.png` |
| 2.2 | Growing-season cumulative precipitation by grower/year | `plots/weather_growing_season_precip.png` |
| 2.3 | Pooled correlation matrix (all fields, grower-labeled) | `plots/weather_correlation_matrix.png` |

### 3. CDL / Cropland Data Layer

| # | Type | Output |
|---|------|--------|
| 3.1 | Stacked bar chart of 5-year crop composition per field | `plots/cdl_stacked_bars.png` |
| 3.2 | Heatmap of crop diversity (Shannon H') by field | `plots/cdl_diversity_heatmap.png` |
| 3.3 | Chi-square test: rotation pattern × grower state | Console + `plots/cdl_chi2_results.txt` |

## Complete Example

### Full Assignment 2 EDA Workflow

```bash
export DATA_PIPELINE_DATA_ROOT="$HOME/my-farm-advisor-runtime"
cd my-farm-advisor/eda/eda-field-level/scripts

# Run all analyses and generate HTML report
python generate_assignment2_report.py

# View report
echo "Report saved to: ${DATA_PIPELINE_DATA_ROOT}/data-pipeline/eda/field-level/report.html"
```

## Output Directory Structure

```
${DATA_PIPELINE_DATA_ROOT}/data-pipeline/eda/field-level/
├── report.html              # Single-page HTML report (Jinja2)
├── plots/
│   ├── boundary_histogram.png
│   ├── boundary_boxplot.png
│   ├── field_map.png
│   ├── weather_rolling_temp.png
│   ├── weather_growing_season_precip.png
│   ├── weather_correlation_matrix.png
│   ├── cdl_stacked_bars.png
│   └── cdl_diversity_heatmap.png
└── tables/
    ├── boundary_stats.txt
    └── cdl_chi2_results.txt
```

## Best Practices

- Always set `DATA_PIPELINE_DATA_ROOT` before running scripts
- Run `generate_assignment2_report.py` for the full workflow; use individual scripts for iterative exploration
- All plots use `dpi=300` and `bbox_inches='tight'` for publication quality
- The report HTML is self-contained with embedded base64 images; no external dependencies to view it

## Resources

- [Pandas Documentation](https://pandas.pydata.org/docs/)
- [GeoPandas Documentation](https://geopandas.org/)
- [Seaborn Documentation](https://seaborn.pydata.org/)
- [SciPy Statistics](https://docs.scipy.org/doc/scipy/reference/stats.html)
- [Jinja2 Documentation](https://jinja.palletsprojects.com/)
