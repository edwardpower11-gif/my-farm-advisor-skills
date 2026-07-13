# Workflow: eda-field-season-dashboard

## Description

This script creates a 4-panel stacked figure for a single field-year, combining Sentinel-2 NDVI time series, daily precipitation, temperature extremes with mean, and cumulative growing degree days (GDD, base 10°C). It also detects notable events—heavy rain days, hot streaks, and NDVI jump/drop between consecutive scenes—and annotates them directly on the dashboard. This is a standalone, field-season aligned storyline visualization that requires no time-series coding.

## Requirements

- Python 3.9+
- pandas
- matplotlib
- rasterio
- geopandas

## Installation

```bash
pip install pandas matplotlib rasterio geopandas
```

## Usage

The script is located at `../../data-pipeline/src/scripts/eda/eda_field_season_dashboard.py` and is designed to be run directly:

```bash
python ../../data-pipeline/src/scripts/eda/eda_field_season_dashboard.py
```

### Changing the target field-year

At the top of the script, four constants are hardcoded:

```python
GROWER = "central-ne-grower"
FARM = "central-ne-farm"
FIELD_SLUG = "osm-1275755429"
YEAR = 2023
```

To generate a dashboard for a different grower, farm, field, or year, edit these constants before running. For example, to analyze field `osm-1234567890` on `acme-farm` for 2024:

```python
GROWER = "acme-grower"
FARM = "acme-farm"
FIELD_SLUG = "osm-1234567890"
YEAR = 2024
```

The script will resolve all input and output paths automatically via the `paths.py` helpers.

## Data Source

The script consumes three primary data sources, resolved through `lib.paths` helpers:

- **Weather CSV** — `field_weather_path(GROWER, FARM, FIELD_SLUG)`  
  `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/<grower>/farms/<farm>/fields/<field>/weather/daily_weather.csv`  
  Daily per-field weather records including `date`, `PRECTOTCORR` (precipitation), `T2M` (mean temperature), `T2M_MAX`, and `T2M_MIN`.

- **Sentinel NDVI GeoTIFFs** — `field_satellite_dir(GROWER, FARM, FIELD_SLUG) / "sentinel" / str(YEAR)`  
  `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/<grower>/farms/<farm>/fields/<field>/satellite/sentinel/<year>/sentinel_YYYYMMDD/sentinel_YYYYMMDD_ndvi.tif`  
  Per-scene NDVI rasters. The script masks each raster to the field boundary and computes the mean NDVI inside the boundary.

- **CDL Crop Table** — `farm_cdl_year_table_path(GROWER, FARM, YEAR)`  
  `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/<grower>/farms/<farm>/derived/tables/<farm_prefix>_<year>_cdl.csv`  
  Cropland Data Layer table containing `field_id`, `crop_name`, and `pct` for the dominant crop in each field. The script matches against `FIELD_SLUG` case-insensitively and uses the highest-percentage row.

- **Field Boundary** — `field_boundary_path(GROWER, FARM, FIELD_SLUG)`  
  `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/<grower>/farms/<farm>/fields/<field>/boundary/field_boundary.geojson`  
  Used to mask Sentinel NDVI rasters to the exact field geometry.

## Output Files

Both outputs are written to `field_reports_dir(GROWER, FARM, FIELD_SLUG)`:

- `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/<grower>/farms/<farm>/fields/<field>/derived/reports/field_season_dashboard_{YEAR}.png`  
  The 4-panel PNG dashboard (NDVI, precipitation, temperature, cumulative GDD) with event annotations.

- `${DATA_PIPELINE_DATA_ROOT}/data-pipeline/growers/<grower>/farms/<farm>/fields/<field>/derived/reports/field_season_events_{YEAR}.json`  
  JSON file containing detected events: heavy rain days, hot streaks, and NDVI biggest jump/drop.

## Notes

- NDVI values are only available at Sentinel-2 acquisition dates, not daily. The plot connects scenes with linear interpolation; the actual measurements are sparse.
- The growing season is hardcoded as April–October. Only records within this window are plotted and analyzed.
- Event detection thresholds:
  - **Heavy rain**: daily precipitation exceeds 20 mm or the 90th percentile of the growing-season distribution, whichever is higher.
  - **Hot streaks**: 3 or more consecutive days with maximum temperature above 32°C.
- The script reprojects the field boundary to each raster's CRS before masking; missing or unreadable scenes are skipped with a warning.
- GDD is calculated with a base of 10°C using the daily minimum and maximum temperatures.

## Resources

- [Sentinel-2 NDVI](https://en.wikipedia.org/wiki/Normalized_difference_vegetation_index)
- [Growing Degree Days](https://en.wikipedia.org/wiki/Growing_degree-day)
- [Cropland Data Layer](https://www.nass.usda.gov/Research_and_Science/Cropland/SARS1a.php)
- [NASA POWER](https://power.larc.nasa.gov/)
