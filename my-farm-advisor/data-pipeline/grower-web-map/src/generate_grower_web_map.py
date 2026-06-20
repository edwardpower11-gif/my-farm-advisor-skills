#!/usr/bin/env python3
"""Generate a lightweight, self-contained interactive HTML web map for a single grower.

Usage:
    python scripts/reporting/generate_grower_web_map.py

Environment:
    AG_GROWER_SLUG  – required grower slug.
    AG_FORCE        – set to "1" to force regeneration even when inputs are unchanged.

Output:
    growers/<grower>/derived/grower_web_map/grower_web_map.html
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# Bootstrap runtime paths
_LOCAL_LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(_LOCAL_LIB))

from runtime_paths import resolve_runtime_paths  # noqa: E402

_RUNTIME_PATHS = resolve_runtime_paths()
_REPO = _RUNTIME_PATHS.runtime_base
_GROWERS_ROOT = _REPO / "growers"

_STEP_NAME = "grower_web_map"
_SCRIPT = Path(__file__)


def _load_json(path: Path) -> dict:
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def _gather_grower_boundaries(grower_slug: str) -> tuple[list[Path], dict]:
    """Return (list of boundary paths, merged GeoJSON FeatureCollection)."""
    grower_dir = _GROWERS_ROOT / grower_slug
    grower_json_path = grower_dir / "grower.json"
    grower_meta = _load_json(grower_json_path)
    grower_name = grower_meta.get("display_name", grower_slug)

    farms_dir = grower_dir / "farms"
    if not farms_dir.exists():
        return [], {"type": "FeatureCollection", "features": []}

    all_features: list[dict] = []
    boundary_paths: list[Path] = []

    for farm_dir in sorted(farms_dir.iterdir()):
        if not farm_dir.is_dir():
            continue
        farm_slug = farm_dir.name
        farm_json_path = farm_dir / "farm.json"
        farm_meta = _load_json(farm_json_path)
        farm_name = farm_meta.get("display_name", farm_slug)

        boundaries_path = farm_dir / "boundary" / "field_boundaries.geojson"
        if not boundaries_path.exists():
            continue

        boundary_paths.append(boundaries_path)
        data = _load_json(boundaries_path)
        features = data.get("features", [])
        for feature in features:
            props = feature.setdefault("properties", {})
            props["grower_name"] = grower_name
            props["farm_name"] = farm_name
            # Ensure field_name exists (fallback to field_id)
            if "field_name" not in props:
                props["field_name"] = props.get("field_id", "unknown")
            all_features.append(feature)

    merged = {
        "type": "FeatureCollection",
        "name": f"{grower_slug}_fields",
        "features": all_features,
    }
    return boundary_paths, merged


def _compute_input_fingerprint(boundary_paths: list[Path]) -> str:
    """Simple fingerprint based on file paths and mtimes."""
    parts = []
    for p in boundary_paths:
        parts.append(f"{p}:{p.stat().st_mtime}")
    return "|".join(parts)


def _load_manifest(grower_slug: str) -> dict:
    manifest_path = (
        _GROWERS_ROOT / grower_slug / "derived" / _STEP_NAME / "manifest.json"
    )
    return _load_json(manifest_path)


def _save_manifest(grower_slug: str, payload: dict) -> None:
    manifest_path = (
        _GROWERS_ROOT / grower_slug / "derived" / _STEP_NAME / "manifest.json"
    )
    _write_json(manifest_path, payload)


def _is_stale(
    boundary_paths: list[Path],
    output_path: Path,
    prior_manifest: dict,
) -> bool:
    """Return True if inputs changed or output missing."""
    if not output_path.exists():
        return True
    if not boundary_paths:
        return True
    prior_fingerprint = prior_manifest.get("input_fingerprint", "")
    current_fingerprint = _compute_input_fingerprint(boundary_paths)
    return current_fingerprint != prior_fingerprint


def _generate_html(grower_slug: str, geojson: dict) -> str:
    """Build a self-contained Leaflet HTML string."""
    grower_dir = _GROWERS_ROOT / grower_slug
    grower_meta = _load_json(grower_dir / "grower.json")
    grower_name = grower_meta.get("display_name", grower_slug)

    features = geojson.get("features", [])
    n_farms = len({f["properties"].get("farm_name", "") for f in features})
    n_fields = len(features)

    # Compute a rough center from all features
    all_lats: list[float] = []
    all_lons: list[float] = []
    for f in features:
        geom = f.get("geometry", {})
        coords = _extract_coords(geom)
        for lon, lat in coords:
            all_lons.append(lon)
            all_lats.append(lat)

    if all_lats and all_lons:
        center_lat = sum(all_lats) / len(all_lats)
        center_lon = sum(all_lons) / len(all_lons)
    else:
        center_lat, center_lon = 40.0, -95.0

    geojson_str = json.dumps(geojson, separators=(",", ":"))

    # Escape backticks and dollar signs for the f-string
    html = f'''<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{grower_name} – Field Map</title>
  <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css"
        integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY="
        crossorigin=""/>
  <style>
    *, *::before, *::after {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: system-ui, -apple-system, sans-serif; }}
    #container {{ display: flex; height: 100vh; }}
    #sidebar {{
      width: 300px;
      background: #f8f9fa;
      border-right: 1px solid #dee2e6;
      overflow-y: auto;
      padding: 1rem;
      flex-shrink: 0;
    }}
    #sidebar h2 {{ margin: 0 0 0.5rem; font-size: 1.1rem; color: #1e3a5f; }}
    #sidebar .meta {{ color: #6c757d; font-size: 0.85rem; margin-bottom: 1rem; }}
    #field-list {{ display: flex; flex-direction: column; gap: 0.35rem; }}
    .field-item {{
      padding: 0.5rem 0.65rem;
      background: white;
      border: 1px solid #e9ecef;
      border-radius: 6px;
      cursor: pointer;
      font-size: 0.9rem;
      transition: background 0.15s;
    }}
    .field-item:hover {{ background: #e3f2fd; border-color: #90caf9; }}
    .field-item .farm {{ font-size: 0.75rem; color: #6c757d; }}
    #map {{ flex: 1; min-width: 0; }}
    .leaflet-popup-content-wrapper {{ font-size: 0.9rem; }}
  </style>
</head>
<body>
  <div id="container">
    <div id="sidebar">
      <h2>{grower_name}</h2>
      <div class="meta">{n_farms} farm(s) &middot; {n_fields} field(s)</div>
      <div id="field-list"></div>
    </div>
    <div id="map"></div>
  </div>
  <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"
          integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo="
          crossorigin=""></script>
  <script>
    const geojsonData = {geojson_str};
    const map = L.map('map').setView([{center_lat:.6f}, {center_lon:.6f}], 10);
    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
      maxZoom: 19,
      attribution: 'Tiles &copy; Esri &mdash; Source: Esri, Maxar, Earthstar Geographics, and the GIS User Community'
    }}).addTo(map);

    L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
      maxZoom: 19,
      attribution: 'Labels &copy; Esri',
      opacity: 1
    }}).addTo(map);

    const layerGroup = L.geoJSON(geojsonData, {{
      style: function() {{
        return {{ color: '#fbbf24', weight: 2.5, fillColor: '#fbbf24', fillOpacity: 0.2 }};
      }},
      onEachFeature: function(feature, layer) {{
        const p = feature.properties;
        const popup = `
          <b>Grower:</b> ${{p.grower_name || '—'}}<br>
          <b>Farm:</b> ${{p.farm_name || '—'}}<br>
          <b>Field:</b> ${{p.field_name || p.field_id || '—'}}<br>
          <b>Crop:</b> ${{p.crop_name || '—'}}<br>
          <b>County:</b> ${{p.county_name || '—'}}<br>
          <b>Acres:</b> ${{p.area_acres ? Number(p.area_acres).toFixed(1) : '—'}}
        `;
        layer.bindPopup(popup);
      }}
    }}).addTo(map);

    // Sidebar list
    const list = document.getElementById('field-list');
    geojsonData.features.forEach((feature, index) => {{
      const p = feature.properties;
      const div = document.createElement('div');
      div.className = 'field-item';
      div.innerHTML = `<div>${{p.field_name || p.field_id || 'Field ' + index}}</div><div class="farm">${{p.farm_name || ''}}</div>`;
      div.onclick = () => {{
        const layers = layerGroup.getLayers();
        if (layers[index]) {{
          const target = layers[index];
          if (target.getBounds) {{
            map.fitBounds(target.getBounds(), {{ padding: [40, 40], maxZoom: 16 }});
          }} else if (target.getLatLng) {{
            map.setView(target.getLatLng(), 16);
          }}
          target.openPopup();
        }}
      }};
      list.appendChild(div);
    }});

    // Fit to all fields if we have any
    if (layerGroup.getLayers().length > 0) {{
      map.fitBounds(layerGroup.getBounds(), {{ padding: [40, 40] }});
    }}
  </script>
</body>
</html>
'''
    return html


def _extract_coords(geom: dict) -> list[tuple[float, float]]:
    """Extract (lon, lat) coordinate pairs from a GeoJSON geometry."""
    gtype = geom.get("type", "")
    coords = geom.get("coordinates", [])
    result: list[tuple[float, float]] = []
    if gtype == "Point":
        result.append((coords[0], coords[1]))
    elif gtype in ("LineString", "MultiPoint"):
        for c in coords:
            result.append((c[0], c[1]))
    elif gtype in ("Polygon", "MultiLineString"):
        for ring in coords:
            for c in ring:
                result.append((c[0], c[1]))
    elif gtype == "MultiPolygon":
        for polygon in coords:
            for ring in polygon:
                for c in ring:
                    result.append((c[0], c[1]))
    return result


def main() -> None:
    grower_slug = os.environ.get("AG_GROWER_SLUG", "")
    if not grower_slug:
        print("ERROR: AG_GROWER_SLUG is required")
        sys.exit(1)

    print("=" * 60)
    print("Grower Web Map")
    print("=" * 60)

    boundary_paths, geojson = _gather_grower_boundaries(grower_slug)
    n_features = len(geojson.get("features", []))
    print(f"  Grower: {grower_slug}")
    print(f"  Farms found: {len(boundary_paths)}")
    print(f"  Total fields: {n_features}")

    if not boundary_paths:
        print("  No boundary files found; nothing to generate.")
        sys.exit(0)

    output_dir = _GROWERS_ROOT / grower_slug / "derived" / _STEP_NAME
    output_path = output_dir / "grower_web_map.html"
    prior_manifest = _load_manifest(grower_slug)

    force = os.environ.get("AG_FORCE") == "1"
    stale = _is_stale(boundary_paths, output_path, prior_manifest)

    if not force and not stale:
        print("  skip  Grower web map (current)")
        return

    print("  Generating HTML map...")
    html = _generate_html(grower_slug, geojson)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html, encoding="utf-8")

    _save_manifest(
        grower_slug,
        {
            "step_name": _STEP_NAME,
            "input_fingerprint": _compute_input_fingerprint(boundary_paths),
            "output_path": str(output_path.relative_to(_REPO)),
            "status": "complete",
            "field_count": n_features,
            "farm_count": len(boundary_paths),
        },
    )

    size_kb = output_path.stat().st_size / 1024
    print(f"  ✓ Grower web map saved → {output_path}")
    print(f"    Size: {size_kb:.1f} KB")


if __name__ == "__main__":
    main()
