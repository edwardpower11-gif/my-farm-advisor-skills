---
name: grower-web-map
description: Generate a lightweight interactive HTML web map for a single grower, showing all field polygons across every farm.version: "1.0.0"
author: Assignment 1
tags: [map, leaflet, geojson, grower, reporting]
---

# Grower Web Map

Generate a single-page, self-contained interactive HTML map for a grower. The map renders every field polygon from every farm that belongs to the grower, using the actual downloaded field boundary GeoJSON produced by the data pipeline.

## What it does

1. Scans `growers/<grower-slug>/farms/` for all farms.
2. Reads each farm's `boundary/field_boundaries.geojson`.
3. Injects `grower_name` and `farm_name` into every GeoJSON feature.
4. Builds a single Leaflet.js HTML file with:
   - OpenStreetMap basemap (internet tiles).
   - All field polygons.
   - Click-to-popup metadata: grower, farm, field name, crop, county, acres.
   - Sidebar field list; clicking a field zooms to it.
   - Zoom and pan controls.
5. Writes the output to `growers/<grower-slug>/derived/grower_web_map/grower_web_map.html`.

## Output

| File | Path relative to runtime root |
|------|------------------------------|
| Grower web map | `growers/<grower-slug>/derived/grower_web_map/grower_web_map.html` |
| Manifest | `growers/<grower-slug>/derived/grower_web_map/manifest.json` |

## Dependencies

None beyond the Python standard library. Leaflet CSS and JS are loaded from a CDN inside the generated HTML.

## Usage

### Standalone

```bash
export DATA_PIPELINE_DATA_ROOT=/home/coder/my-farm-advisor-runtime
cd "${DATA_PIPELINE_DATA_ROOT}/data-pipeline/src"
"${DATA_PIPELINE_DATA_ROOT}/data-pipeline/.venv/bin/python" \
  scripts/reporting/generate_grower_web_map.py
```

### Inside the farm pipeline

The step is registered in `run_farm_pipeline.py` as `reporting/generate_grower_web_map.py`. It runs automatically after the farm HTML report.

### Force refresh

```bash
AG_FORCE=1 python scripts/reporting/generate_grower_web_map.py
```

## Design notes

- The HTML is small because it only embeds the GeoJSON feature collection as JSON. No imagery, rasters, or data bundles are inlined.
- The script is idempotent: it compares input file mtimes against the output and skips when nothing has changed.
- If a grower has multiple farms, all farms are combined into a single map.
