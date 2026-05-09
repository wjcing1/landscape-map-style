#!/usr/bin/env python3
"""Generate a black-and-white slope SVG for Nuevo Baztan, sharing the runoff extent."""

from __future__ import annotations

import argparse
import base64
import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.append(str(SCRIPT_DIR))

import generate_nuevo_baztan_territorial_analysis as territorial


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_SVG = ROOT / "nuevo-baztan-slope-a1-center-40_362702-w3_237520.svg"
TERRAIN_ASC = territorial.DEFAULT_OUTPUT_ASC
OSM_JSON = territorial.DEFAULT_OUTPUT_OSM

DEFAULT_CENTER_LAT = territorial.DEFAULT_CENTER_LAT
DEFAULT_CENTER_LON = territorial.DEFAULT_CENTER_LON
HALF_WIDTH_M = territorial.DEFAULT_HALF_WIDTH_M
HALF_HEIGHT_M = territorial.DEFAULT_HALF_HEIGHT_M

CANVAS_W = territorial.CANVAS_W
CANVAS_H = territorial.CANVAS_H
PRINT_SCALE = territorial.PRINT_SCALE

SLOPE_LOW_DEG = 7.0
SLOPE_HIGH_DEG = 30.0
SLOPE_LIGHT_GRAY = 232
SLOPE_DARK_GRAY = 34
SLOPE_LEGEND_STOPS_DEG = (0, 7, 15, 20, 25, 30)


def configure_territorial_module(center_lat: float, center_lon: float) -> None:
    territorial.CENTER_LAT = center_lat
    territorial.CENTER_LON = center_lon
    territorial.CROP_HALF_WIDTH_M = HALF_WIDTH_M
    territorial.CROP_HALF_HEIGHT_M = HALF_HEIGHT_M
    territorial.OUTPUT_ASC = TERRAIN_ASC
    territorial.OUTPUT_OSM = OSM_JSON
    territorial.OUTPUT_CADASTRE_ZIP = territorial.DEFAULT_OUTPUT_CADASTRE_ZIP


def compute_slope_degrees(terrain: dict[str, object]) -> np.ndarray:
    z = np.asarray(terrain["z"], dtype=float)
    cellsize = float(terrain["cellsize"])
    valid = np.isfinite(z)
    z_filled = np.where(valid, z, np.nanmean(z[valid]))
    gy, gx = np.gradient(z_filled, cellsize)
    slope_rad = np.arctan(np.hypot(gx, gy))
    slope_deg = np.degrees(slope_rad)
    slope_deg[~valid] = np.nan
    return slope_deg


def crop_grid_indices(
    xs: np.ndarray,
    ys: np.ndarray,
    bbox: dict[str, float],
    cellsize: float,
) -> tuple[int, int, int, int]:
    cols = np.where((xs >= bbox["minx"] - cellsize) & (xs <= bbox["maxx"] + cellsize))[0]
    rows = np.where((ys >= bbox["miny"] - cellsize) & (ys <= bbox["maxy"] + cellsize))[0]
    if cols.size == 0 or rows.size == 0:
        raise RuntimeError("Crop bbox does not overlap terrain extent.")
    return int(cols[0]), int(cols[-1]) + 1, int(rows[0]), int(rows[-1]) + 1


def slope_grayscale_png(slope_crop: np.ndarray) -> bytes:
    span = max(SLOPE_HIGH_DEG - SLOPE_LOW_DEG, 1e-6)
    ramp = np.clip((slope_crop - SLOPE_LOW_DEG) / span, 0.0, 1.0)
    grayscale = (SLOPE_LIGHT_GRAY - (SLOPE_LIGHT_GRAY - SLOPE_DARK_GRAY) * ramp).astype(np.uint8)
    grayscale = np.flipud(grayscale)
    image = Image.fromarray(grayscale, mode="L")
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    return buffer.getvalue()


def slope_image_data_uri(payload: bytes) -> str:
    encoded = base64.b64encode(payload).decode("ascii")
    return f"data:image/png;base64,{encoded}"


def render_slope_image(
    terrain: dict[str, object],
    crop_bbox: dict[str, float],
    frame: tuple[float, float, float, float],
) -> tuple[str, dict[str, float]]:
    xs = np.asarray(terrain["x"], dtype=float)
    ys = np.asarray(terrain["y"], dtype=float)
    cellsize = float(terrain["cellsize"])
    slope_deg = compute_slope_degrees(terrain)

    col_start, col_end, row_start, row_end = crop_grid_indices(xs, ys, crop_bbox, cellsize)
    slope_crop = slope_deg[row_start:row_end, col_start:col_end]
    slope_clean = np.where(np.isnan(slope_crop), 0.0, slope_crop)

    img_minx = float(xs[col_start]) - cellsize / 2.0
    img_maxx = float(xs[col_end - 1]) + cellsize / 2.0
    img_miny = float(ys[row_start]) - cellsize / 2.0
    img_maxy = float(ys[row_end - 1]) + cellsize / 2.0

    x_left, y_top = territorial.project_to_frame((img_minx, img_maxy), crop_bbox, frame)
    x_right, y_bottom = territorial.project_to_frame((img_maxx, img_miny), crop_bbox, frame)
    width = x_right - x_left
    height = y_bottom - y_top

    payload = slope_grayscale_png(slope_clean)
    data_uri = slope_image_data_uri(payload)

    valid_slope = slope_crop[np.isfinite(slope_crop)]
    stats = {
        "min": float(valid_slope.min()) if valid_slope.size else 0.0,
        "max": float(valid_slope.max()) if valid_slope.size else 0.0,
        "mean": float(valid_slope.mean()) if valid_slope.size else 0.0,
        "p95": float(np.percentile(valid_slope, 95)) if valid_slope.size else 0.0,
    }

    svg = (
        f'<g id="slope-raster">'
        f'<image href="{data_uri}" x="{x_left}" y="{y_top}" '
        f'width="{width}" height="{height}" preserveAspectRatio="none" '
        f'image-rendering="optimizeQuality" />'
        f'</g>'
    )
    return svg, stats


def render_legend(x: float, y: float, stats: dict[str, float]) -> str:
    bar_x = x + 62
    bar_y = y + 168
    bar_width = 1240
    bar_height = 48
    label_y = bar_y + bar_height + 56

    tick_lines: list[str] = []
    label_texts: list[str] = []
    max_stop = float(SLOPE_LEGEND_STOPS_DEG[-1])
    for stop in SLOPE_LEGEND_STOPS_DEG:
        ratio = min(1.0, float(stop) / max_stop)
        tick_x = bar_x + ratio * bar_width
        tick_lines.append(
            f'<line x1="{tick_x:.2f}" y1="{bar_y + bar_height}" '
            f'x2="{tick_x:.2f}" y2="{bar_y + bar_height + 14}" '
            f'stroke="#111111" stroke-width="3" />'
        )
        label = f"{stop}°+" if stop == SLOPE_LEGEND_STOPS_DEG[-1] else f"{stop}°"
        anchor = "middle"
        if stop == SLOPE_LEGEND_STOPS_DEG[0]:
            anchor = "start"
        elif stop == SLOPE_LEGEND_STOPS_DEG[-1]:
            anchor = "end"
        label_texts.append(
            f'<text class="legend-item" x="{tick_x:.2f}" y="{label_y}" '
            f'text-anchor="{anchor}">{label}</text>'
        )

    return f"""
  <g id="slope-legend">
    <rect x="{x}" y="{y}" width="1380" height="430" fill="#ffffff" fill-opacity="0.95" stroke="#111111" stroke-width="4" />
    <text class="legend-title" x="{x + 62}" y="{y + 78}">Terrain slope</text>
    <text class="legend-note" x="{x + 62}" y="{y + 122}">5 m DEM, central-difference gradient, in degrees</text>
    <rect x="{bar_x}" y="{bar_y}" width="{bar_width}" height="{bar_height}" fill="url(#slope-gradient)" stroke="#111111" stroke-width="2" />
    {''.join(tick_lines)}
    {''.join(label_texts)}
    <text class="legend-note" x="{x + 62}" y="{y + 348}">light gray below {SLOPE_LOW_DEG:.0f}°, dark gray at {SLOPE_HIGH_DEG:.0f}° and above (linear ramp in between)</text>
    <text class="legend-note" x="{x + 62}" y="{y + 388}">extent stats / mean {stats['mean']:.1f}° / 95th percentile {stats['p95']:.1f}° / max {stats['max']:.1f}°</text>
  </g>
""".strip()


def render_map_border(frame: tuple[float, float, float, float]) -> str:
    return (
        f'<g id="map-border"><rect x="{frame[0]}" y="{frame[1]}" width="{frame[2]}" height="{frame[3]}" '
        'fill="none" stroke="#111111" stroke-width="10" /></g>'
    )


def generate_svg(
    features: list[dict[str, object]],
    terrain: dict[str, object],
    building_features: list[dict[str, object]],
    crop_bbox: dict[str, float],
    center_lat: float,
    center_lon: float,
) -> str:
    crop_w = crop_bbox["maxx"] - crop_bbox["minx"]
    crop_h = crop_bbox["maxy"] - crop_bbox["miny"]
    map_w = round(crop_w * 1000.0 / PRINT_SCALE * 10.0)
    map_h = round(crop_h * 1000.0 / PRINT_SCALE * 10.0)
    frame = (round((CANVAS_W - map_w) / 2), 1580, map_w, map_h)

    slope_svg, stats = render_slope_image(terrain, crop_bbox, frame)
    roads = territorial.render_roads(features, crop_bbox, frame)
    buildings = territorial.render_buildings(building_features, crop_bbox, frame) if building_features else ""

    legend_x = frame[0] + frame[2] - 1440
    legend_y = frame[1] + frame[3] - 490
    footer_y = frame[1] + frame[3] + 620
    meta_x = frame[0]

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1189mm" height="841mm" viewBox="0 0 {CANVAS_W} {CANVAS_H}" role="img" aria-labelledby="title desc">
  <title id="title">Nuevo Baztan terrain slope</title>
  <desc id="desc">Black-and-white slope map for Nuevo Baztan, sharing the territorial extent of the runoff and flow accumulation board.</desc>
  <defs>
    <style>
      .paper {{ fill: #ffffff; }}
      .title {{ font: 700 210px/1 "Helvetica Neue", Arial, sans-serif; letter-spacing: -0.05em; fill: #111111; }}
      .subtitle {{ font: 600 58px/1 "Helvetica Neue", Arial, sans-serif; letter-spacing: 0.12em; text-transform: uppercase; fill: #56616a; }}
      .meta {{ font: 400 34px/1.25 "Helvetica Neue", Arial, sans-serif; fill: #222222; }}
      .note {{ font: 400 30px/1.25 "Helvetica Neue", Arial, sans-serif; fill: #666666; }}
      .legend-title {{ font: 600 42px/1 "Helvetica Neue", Arial, sans-serif; fill: #111111; }}
      .legend-item {{ font: 400 30px/1.25 "Helvetica Neue", Arial, sans-serif; fill: #222222; }}
      .legend-note {{ font: 400 28px/1.25 "Helvetica Neue", Arial, sans-serif; fill: #666666; }}
    </style>
    <clipPath id="map-clip">
      <rect x="{frame[0]}" y="{frame[1]}" width="{frame[2]}" height="{frame[3]}" />
    </clipPath>
    <linearGradient id="slope-gradient" x1="0" x2="1" y1="0" y2="0">
      <stop offset="0%" stop-color="rgb({SLOPE_LIGHT_GRAY},{SLOPE_LIGHT_GRAY},{SLOPE_LIGHT_GRAY})" />
      <stop offset="{SLOPE_LOW_DEG / SLOPE_HIGH_DEG * 100:.1f}%" stop-color="rgb({SLOPE_LIGHT_GRAY},{SLOPE_LIGHT_GRAY},{SLOPE_LIGHT_GRAY})" />
      <stop offset="100%" stop-color="rgb({SLOPE_DARK_GRAY},{SLOPE_DARK_GRAY},{SLOPE_DARK_GRAY})" />
    </linearGradient>
  </defs>
  <rect class="paper" width="{CANVAS_W}" height="{CANVAS_H}" />
  <text class="title" x="{meta_x}" y="640">NUEVO BAZTAN</text>
  <text class="subtitle" x="{meta_x + 10}" y="760">TERRAIN SLOPE</text>
  <text class="note" x="{meta_x + 10}" y="840">same territorial extent as the runoff &amp; flow accumulation board / center {center_lat:.6f}, {center_lon:.6f}</text>
  <text class="note" x="{meta_x + 10}" y="890">5 m DEM gradient in degrees / black = steep / designed to overlay the runoff network</text>
  <rect x="{frame[0]}" y="{frame[1]}" width="{frame[2]}" height="{frame[3]}" fill="#ffffff" />
  <g clip-path="url(#map-clip)">
    {slope_svg}
    <g id="roads" opacity="0.32">{roads}</g>
    <g id="buildings" opacity="1">{buildings}</g>
    {render_legend(legend_x, legend_y, stats)}
  </g>
  {territorial.render_scale_bar(meta_x, footer_y)}
  {territorial.render_north_arrow(meta_x + 1520, footer_y + 10)}
  <text class="note" x="{frame[0] + frame[2] - 3040}" y="{footer_y - 40}">Sources: IGN MDT05 5 m DEM, OSM roads / buildings, IGN cadastre buildings.</text>
  <text class="note" x="{frame[0] + frame[2] - 3040}" y="{footer_y + 10}">Extent: {int(crop_w)} m x {int(crop_h)} m / tonal range {SLOPE_LOW_DEG:.0f}–{SLOPE_HIGH_DEG:.0f}° / mean {stats['mean']:.1f}° / max {stats['max']:.1f}°</text>
  <text class="note" x="{frame[0] + frame[2] - 3040}" y="{footer_y + 60}">Pair with the runoff &amp; flow accumulation board to read where steep terrain channels and concentrates surface water.</text>
  {render_map_border(frame)}
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--center-lat", type=float, default=DEFAULT_CENTER_LAT)
    parser.add_argument("--center-lon", type=float, default=DEFAULT_CENTER_LON)
    parser.add_argument("--output-svg", type=Path, default=OUTPUT_SVG)
    args = parser.parse_args()

    configure_territorial_module(args.center_lat, args.center_lon)

    terrain_path = TERRAIN_ASC if TERRAIN_ASC.exists() else territorial.ensure_terrain_file()
    terrain = territorial.parse_asc(terrain_path)
    crop_bbox = territorial.crop_bbox_utm()
    features = territorial.load_cropped_features()
    building_features = territorial.load_building_features(features)

    svg = generate_svg(
        features=features,
        terrain=terrain,
        building_features=building_features,
        crop_bbox=crop_bbox,
        center_lat=args.center_lat,
        center_lon=args.center_lon,
    )
    args.output_svg.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output_svg}")


if __name__ == "__main__":
    main()
