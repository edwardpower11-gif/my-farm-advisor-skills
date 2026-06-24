# Local Instructions

## Purpose

This folder owns field-level exploratory data analysis workflows for multi-grower agricultural datasets. It provides reusable Python scripts for analyzing field boundaries, weather, and CDL/cropland data across growers, farms, and fields.

## Safe edit scope

Edits should stay in this folder and its children unless the user explicitly asks for a broader skill change. Do not change parent `SKILL.md`, sibling EDA workflows, or root policy from a subskill task unless explicitly requested.

## Read nearby docs first

Read `GUIDE.md` first. If routing context is needed, read `../INDEX.md` and `../../SKILL.md`.

## Local workflow notes

- All scripts accept `DATA_PIPELINE_DATA_ROOT` as an environment variable or infer from the default `~/my-farm-advisor-runtime`.
- Scripts write outputs to `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/eda/field-level/` by default.
- The report generator (`generate_assignment2_report.py`) orchestrates all analysis scripts and produces a single-page HTML report via Jinja2 templating.
- Static outputs only — no interactive dashboards or web maps.
- Soil analysis is intentionally excluded from this subskill.

## Local validation

Run `./scripts/validate.sh` from the repository root after structural changes. If the guide names a local analysis command, run that command against the smallest available sample when dependencies are available.

## Local-delta-only reminder

This nested AGENTS.md only records instructions that differ from the parent or root files. Do not duplicate root-wide asset, vendor, or validation policy here except this pointer to `../../../AGENTS.md`.
