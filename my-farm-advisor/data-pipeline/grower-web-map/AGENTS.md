# Grower Web Map Local Instructions

## Purpose

This subskill generates a lightweight, self-contained interactive HTML web map for an individual grower, showing all field polygons across every farm belonging to that grower.

## Safe edit scope

Edits should stay inside `grower-web-map/` unless explicitly requested. Do not change parent `AGENTS.md`, sibling workflows, or the master pipeline runner from this subskill task unless explicitly requested.

## Runtime contract

- The script runs from the **runtime copy** at `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/src/scripts/reporting/generate_grower_web_map.py`.
- Output is written to `growers/<grower-slug>/derived/grower_web_map/grower_web_map.html`.
- The script is idempotent: it skips regeneration when input boundaries are unchanged unless `AG_FORCE=1`.
- Required environment variable: `AG_GROWER_SLUG`.
- Uses only the Python standard library (`json`, `os`, `pathlib`, `sys`). No extra pip dependencies.

## Command runbook

Run standalone after install:

```bash
export DATA_PIPELINE_DATA_ROOT=/absolute/path/to/my-farm-advisor-runtime
cd "${DATA_PIPELINE_DATA_ROOT}/data-pipeline/src"
"${DATA_PIPELINE_DATA_ROOT}/data-pipeline/.venv/bin/python" \
  scripts/reporting/generate_grower_web_map.py
```

Force regeneration:

```bash
AG_FORCE=1 "${DATA_PIPELINE_DATA_ROOT}/data-pipeline/.venv/bin/python" \
  scripts/reporting/generate_grower_web_map.py
```

When wired into the master pipeline, it runs automatically as a reporting step.

## Local validation

After changing the script, run it against an existing grower and open the resulting HTML in a browser. Verify:
- All farms and fields appear.
- Basemap loads from the internet.
- Zoom and pan work.
- Clicking a polygon shows a popup with grower, farm, and field metadata.
- The sidebar field list zooms to the selected field.

## Local-delta-only reminder

This nested AGENTS.md only records instructions that differ from the parent or root files. Do not duplicate root-wide asset, vendor, or validation policy here except this pointer to `../../AGENTS.md`.
