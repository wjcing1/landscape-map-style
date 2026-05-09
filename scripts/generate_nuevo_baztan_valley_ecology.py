#!/usr/bin/env python3
"""Generate a standalone vegetation-led valley ecology SVG for Nuevo Baztan."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import requests
import shapefile
from contourpy import contour_generator
from pyproj import Transformer
from shapely.geometry import GeometryCollection, LineString, MultiLineString, MultiPolygon, Polygon, box, shape


ROOT = Path(__file__).resolve().parents[1]
INPUT_JSON = ROOT / "out/site-analysis/structured_result.json"
OUTPUT_SVG = ROOT / "nuevo-baztan-valley-ecology-a1-center-40_362702-w3_237520.svg"

VEGETATION_URL = "https://idem.comunidad.madrid/recursos_cat_geo/Catalogo/recursos/UsoDelSuelo/IDEM_MA_VEGETACION.zip"
VEGETATION_ZIP = ROOT / "out/official-data/IDEM_MA_VEGETACION.zip"
VEGETATION_DIR = ROOT / "out/official-data/IDEM_MA_VEGETACION"
VEGETATION_SHP = VEGETATION_DIR / "SIGI_MA_VEGETACIONPolygon.shp"

TERRAIN_ASC = ROOT / "out/nuevo-baztan-valley-ecology-terrain-5m-center-40_362702-w3_237520.asc"
HYDRO_GML = ROOT / "out/nuevo-baztan-valley-ecology-hydro-center-40_362702-w3_237520.gml"

DEFAULT_CENTER_LAT = 40.362702
DEFAULT_CENTER_LON = -3.237520
WEST_CONTEXT_M = 250
EAST_VALLEY_M = 2400
SOUTH_EXTENT_M = 1800
NORTH_EXTENT_M = 1600

CANVAS_W = 8410
CANVAS_H = 11890
PRINT_SCALE = 5000
TERRAIN_BUFFER_M = 120
CONTOUR_INTERVAL_M = 10
MAJOR_CONTOUR_INTERVAL_M = 50

TRANSFORM_TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:25830", always_xy=True)
TRANSFORM_4258_TO_UTM = Transformer.from_crs("EPSG:4258", "EPSG:25830", always_xy=True)
TRANSFORM_TO_WGS84 = Transformer.from_crs("EPSG:25830", "EPSG:4326", always_xy=True)

CENTER_LAT = DEFAULT_CENTER_LAT
CENTER_LON = DEFAULT_CENTER_LON


def degrees_per_meter(lat: float) -> tuple[float, float]:
    lat_deg = 1.0 / 111320.0
    lon_deg = 1.0 / (111320.0 * math.cos(math.radians(lat)))
    return lat_deg, lon_deg


def crop_bbox_utm() -> dict[str, float]:
    center_x, center_y = TRANSFORM_TO_UTM.transform(CENTER_LON, CENTER_LAT)
    return {
        "minx": center_x - WEST_CONTEXT_M,
        "maxx": center_x + EAST_VALLEY_M,
        "miny": center_y - SOUTH_EXTENT_M,
        "maxy": center_y + NORTH_EXTENT_M,
        "center_x": center_x,
        "center_y": center_y,
    }


def crop_bbox_wgs84() -> dict[str, float]:
    bbox = crop_bbox_utm()
    west, south = TRANSFORM_TO_WGS84.transform(bbox["minx"], bbox["miny"])
    east, north = TRANSFORM_TO_WGS84.transform(bbox["maxx"], bbox["maxy"])
    return {
        "west": west,
        "south": south,
        "east": east,
        "north": north,
    }


def terrain_bbox_utm() -> dict[str, float]:
    bbox = crop_bbox_utm()
    return {
        "minx": bbox["minx"] - TERRAIN_BUFFER_M,
        "maxx": bbox["maxx"] + TERRAIN_BUFFER_M,
        "miny": bbox["miny"] - TERRAIN_BUFFER_M,
        "maxy": bbox["maxy"] + TERRAIN_BUFFER_M,
    }


def bbox_intersects_utm_crop(bbox: tuple[float, float, float, float], crop: dict[str, float]) -> bool:
    return not (
        bbox[2] < crop["minx"]
        or bbox[0] > crop["maxx"]
        or bbox[3] < crop["miny"]
        or bbox[1] > crop["maxy"]
    )


def iter_coords(geometry: dict) -> list[list[float]]:
    geom_type = geometry.get("type")
    coords = geometry.get("coordinates")
    if not coords:
        return []
    if geom_type == "Point":
        return [coords]
    if geom_type == "LineString":
        return coords
    if geom_type == "Polygon":
        points: list[list[float]] = []
        for ring in coords:
            points.extend(ring)
        return points
    if geom_type == "MultiLineString":
        points = []
        for line in coords:
            points.extend(line)
        return points
    if geom_type == "MultiPolygon":
        points = []
        for polygon in coords:
            for ring in polygon:
                points.extend(ring)
        return points
    return []


def bbox_intersects_wgs84(geometry: dict, bbox: dict[str, float]) -> bool:
    points = iter_coords(geometry)
    if not points:
        return False
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return not (
        max(xs) < bbox["west"]
        or min(xs) > bbox["east"]
        or max(ys) < bbox["south"]
        or min(ys) > bbox["north"]
    )


def download_file(url: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=180) as response:
        response.raise_for_status()
        with destination.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if chunk:
                    handle.write(chunk)


def ensure_vegetation_dataset() -> Path:
    if VEGETATION_SHP.exists():
        return VEGETATION_SHP
    if not VEGETATION_ZIP.exists():
        download_file(VEGETATION_URL, VEGETATION_ZIP)
    VEGETATION_DIR.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(VEGETATION_ZIP) as archive:
        for name in archive.namelist():
            if name.startswith("SIGI_MA_VEGETACIONPolygon.") or name.startswith("Campos_Veget"):
                archive.extract(name, path=VEGETATION_DIR)
    return VEGETATION_SHP


def classify_vegetation_record(record: dict[str, object]) -> str:
    type_code = str(record.get("CD_TIPO") or "").upper()
    label_code = str(record.get("CD_ETIQUET") or "").upper()
    species = " ".join(
        str(record.get(field) or "")
        for field in ("DS_SP_1", "DS_SP_2", "DS_SP_3")
    ).upper()

    if label_code.startswith("RIA") or any(key in species for key in ("POPULUS", "SALIX", "TAMARIX")):
        return "riparian"
    if type_code in {"ARFRO", "ARCON"}:
        return "woodland"
    if type_code == "MATOR":
        return "scrub"
    if type_code == "HERBA":
        return "grassland"
    if type_code in {"OLIVA", "CULTI"}:
        return "agriculture"
    if type_code in {"ARTIF", "AFLOR"}:
        return "artificial"
    return "other"


def ensure_terrain_file() -> Path:
    if TERRAIN_ASC.exists():
        return TERRAIN_ASC
    bbox = terrain_bbox_utm()
    params = [
        ("service", "WCS"),
        ("version", "2.0.1"),
        ("request", "GetCoverage"),
        ("coverageId", "Elevacion25830_5"),
        ("format", "application/asc"),
        ("subset", f"x({bbox['minx']:.3f},{bbox['maxx']:.3f})"),
        ("subset", f"y({bbox['miny']:.3f},{bbox['maxy']:.3f})"),
    ]
    response = requests.get("https://servicios.idee.es/wcs-inspire/mdt", params=params, timeout=120)
    response.raise_for_status()
    TERRAIN_ASC.parent.mkdir(parents=True, exist_ok=True)
    TERRAIN_ASC.write_text(extract_asc_text(response.text), encoding="utf-8")
    return TERRAIN_ASC


def ensure_hydro_file() -> Path:
    if HYDRO_GML.exists():
        return HYDRO_GML
    bbox = crop_bbox_wgs84()
    params = [
        ("service", "WFS"),
        ("version", "2.0.0"),
        ("request", "GetFeature"),
        ("typeNames", "hy-p:Watercourse"),
        (
            "bbox",
            f"{bbox['west']:.12f},{bbox['south']:.12f},{bbox['east']:.12f},{bbox['north']:.12f},EPSG:4326",
        ),
        ("count", "300"),
    ]
    response = requests.get("https://servicios.idee.es/wfs-inspire/hidrografia", params=params, timeout=120)
    response.raise_for_status()
    HYDRO_GML.parent.mkdir(parents=True, exist_ok=True)
    HYDRO_GML.write_text(response.text, encoding="utf-8")
    return HYDRO_GML


def extract_asc_text(response_text: str) -> str:
    start = response_text.find("ncols")
    if start == -1:
        raise ValueError("IGN WCS response did not contain an ASCII grid payload.")
    end = response_text.rfind("--wcs")
    if end == -1 or end <= start:
        return response_text[start:].strip()
    return response_text[start:end].strip()


def parse_asc(path: Path) -> dict[str, object]:
    lines = [line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    header: dict[str, float] = {}
    index = 0
    known_keys = {"ncols", "nrows", "xllcorner", "yllcorner", "cellsize", "nodata_value"}
    while index < len(lines):
        parts = lines[index].split()
        key = parts[0].lower()
        if key not in known_keys:
            break
        header[key] = float(parts[-1])
        index += 1

    ncols = int(header["ncols"])
    nrows = int(header["nrows"])
    rows = []
    for row_line in lines[index : index + nrows]:
        row = [float(value) for value in row_line.split()]
        if len(row) != ncols:
            raise ValueError("ASC row width does not match ncols.")
        rows.append(row)

    data_top_to_bottom = np.array(rows, dtype=float)
    nodata = header.get("nodata_value")
    if nodata is not None:
        data_top_to_bottom[data_top_to_bottom == nodata] = np.nan

    return {
        "x": header["xllcorner"] + header["cellsize"] * (np.arange(ncols) + 0.5),
        "y": header["yllcorner"] + header["cellsize"] * (np.arange(nrows) + 0.5),
        "z": np.flipud(data_top_to_bottom),
        "cellsize": header["cellsize"],
    }


def parse_hydro_gml(path: Path, crop_bbox: dict[str, float]) -> list[list[tuple[float, float]]]:
    ns = {
        "gml": "http://www.opengis.net/gml/3.2",
        "wfs": "http://www.opengis.net/wfs/2.0",
        "hy-p": "http://inspire.ec.europa.eu/schemas/hy-p/4.0",
        "gn": "http://inspire.ec.europa.eu/schemas/gn/4.0",
    }
    root = ET.fromstring(path.read_text(encoding="utf-8"))
    crop_geom = box(crop_bbox["minx"], crop_bbox["miny"], crop_bbox["maxx"], crop_bbox["maxy"])
    lines: list[list[tuple[float, float]]] = []
    for member in root.findall("wfs:member", ns):
        watercourse = member.find("hy-p:Watercourse", ns)
        if watercourse is None:
            continue
        pos_list = watercourse.find(".//gml:posList", ns)
        if pos_list is None or not pos_list.text:
            continue
        values = [float(value) for value in pos_list.text.split()]
        coords = []
        for idx in range(0, len(values), 2):
            lat = values[idx]
            lon = values[idx + 1]
            coords.append(TRANSFORM_4258_TO_UTM.transform(lon, lat))
        if len(coords) < 2:
            continue
        line = LineString(coords)
        if not line.intersects(crop_geom):
            continue
        clipped = line.intersection(crop_geom)
        for segment in flatten_lines(clipped):
            if len(segment) >= 2:
                lines.append(segment)
    return lines


def flatten_lines(geometry) -> list[list[tuple[float, float]]]:
    if geometry.is_empty:
        return []
    if isinstance(geometry, LineString):
        return [[(float(x), float(y)) for x, y in geometry.coords]]
    if isinstance(geometry, MultiLineString):
        return [[(float(x), float(y)) for x, y in line.coords] for line in geometry.geoms]
    if isinstance(geometry, GeometryCollection):
        lines: list[list[tuple[float, float]]] = []
        for item in geometry.geoms:
            lines.extend(flatten_lines(item))
        return lines
    return []


def load_settlement_context(crop_bbox: dict[str, float]) -> list[list[tuple[float, float]]]:
    payload = json.loads(INPUT_JSON.read_text(encoding="utf-8"))
    features = (payload.get("feature_collection") or payload).get("features", [])
    crop_wgs = crop_bbox_wgs84()
    polygons: list[list[tuple[float, float]]] = []
    for feature in features:
        props = feature.get("properties") or {}
        if props.get("layer") != "buildings":
            continue
        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "Polygon":
            continue
        if not bbox_intersects_wgs84(geometry, crop_wgs):
            continue
        for ring in geometry.get("coordinates") or []:
            projected = [TRANSFORM_TO_UTM.transform(point[0], point[1]) for point in ring]
            polygons.append([(float(x), float(y)) for x, y in projected])
    return polygons


def load_vegetation_features(crop_bbox: dict[str, float]) -> list[dict[str, object]]:
    vegetation_path = ensure_vegetation_dataset()
    reader = shapefile.Reader(str(vegetation_path), encoding="latin1")
    crop_geom = box(crop_bbox["minx"], crop_bbox["miny"], crop_bbox["maxx"], crop_bbox["maxy"])
    features: list[dict[str, object]] = []
    for shape_record in reader.iterShapeRecords():
        if not bbox_intersects_utm_crop(shape_record.shape.bbox, crop_bbox):
            continue
        record = shape_record.record.as_dict()
        group = classify_vegetation_record(record)
        if group in {"artificial", "other"}:
            continue
        geometry = shape(shape_record.shape.__geo_interface__)
        if not geometry.is_valid:
            geometry = geometry.buffer(0)
        geometry = geometry.intersection(crop_geom)
        if geometry.is_empty:
            continue
        features.append(
            {
                "group": group,
                "record": record,
                "geometry": geometry,
                "bbox": geometry.bounds,
            }
        )
    return features


def project_to_frame(point: tuple[float, float], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> tuple[float, float]:
    x0, y0, width, height = frame
    px = x0 + ((point[0] - bbox["minx"]) / (bbox["maxx"] - bbox["minx"])) * width
    py = y0 + height - ((point[1] - bbox["miny"]) / (bbox["maxy"] - bbox["miny"])) * height
    return round(px, 2), round(py, 2)


def path_data_from_ring(ring: list[tuple[float, float]], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    if len(ring) < 3:
        return ""
    mapped = [project_to_frame((float(x), float(y)), bbox, frame) for x, y in ring]
    start = mapped[0]
    rest = " ".join(f"L {x},{y}" for x, y in mapped[1:])
    return f"M {start[0]},{start[1]} {rest} Z"


def path_data_from_geometry(geometry, bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    if geometry.is_empty:
        return ""
    if isinstance(geometry, Polygon):
        parts = [path_data_from_ring(list(geometry.exterior.coords), bbox, frame)]
        parts.extend(path_data_from_ring(list(interior.coords), bbox, frame) for interior in geometry.interiors)
        return " ".join(part for part in parts if part)
    if isinstance(geometry, MultiPolygon):
        return " ".join(path_data_from_geometry(poly, bbox, frame) for poly in geometry.geoms if not poly.is_empty)
    if isinstance(geometry, GeometryCollection):
        return " ".join(path_data_from_geometry(item, bbox, frame) for item in geometry.geoms if hasattr(item, "is_empty"))
    return ""


def path_data_from_parts(parts: list[list[tuple[float, float]]], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    return " ".join(path_data_from_ring(ring, bbox, frame) for ring in parts if ring)


def feature_area(feature: dict[str, object]) -> float:
    geometry = feature.get("geometry")
    if geometry is not None and hasattr(geometry, "area"):
        return float(geometry.area)
    bbox = feature.get("bbox")
    if bbox:
        return float((bbox[2] - bbox[0]) * (bbox[3] - bbox[1]))
    return 0.0


def representative_point(feature: dict[str, object]) -> tuple[float, float]:
    geometry = feature.get("geometry")
    if geometry is not None and hasattr(geometry, "representative_point"):
        point = geometry.representative_point()
        return float(point.x), float(point.y)
    bbox = feature.get("bbox")
    if bbox:
        return (float((bbox[0] + bbox[2]) * 0.5), float((bbox[1] + bbox[3]) * 0.5))
    parts = feature.get("parts") or []
    if parts and parts[0]:
        xs = [point[0] for point in parts[0]]
        ys = [point[1] for point in parts[0]]
        return (sum(xs) / len(xs), sum(ys) / len(ys))
    return (0.0, 0.0)


def dominant_species_caption(feature: dict[str, object]) -> str:
    record = feature.get("record") or {}
    values = [str(record.get("DS_SP_1") or "").strip(), str(record.get("DS_SP_2") or "").strip()]
    species = [value for value in values if value and value != "0"]
    if species:
        return " + ".join(species[:2])
    label = str(record.get("DS_ETIQUET") or "").strip()
    return label if label else "official vegetation polygon"


def contour_svg_groups(terrain: dict[str, object], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> tuple[str, str]:
    x = terrain["x"]
    y = terrain["y"]
    z = terrain["z"]
    min_value = float(np.nanmin(z))
    max_value = float(np.nanmax(z))
    min_level = int(math.ceil(min_value / CONTOUR_INTERVAL_M) * CONTOUR_INTERVAL_M)
    max_level = int(math.floor(max_value / CONTOUR_INTERVAL_M) * CONTOUR_INTERVAL_M)
    if max_level < min_level:
        return "", ""

    generator = contour_generator(x=x, y=y, z=z, name="serial")
    minor_parts: list[str] = []
    major_parts: list[str] = []
    for level in range(min_level, max_level + CONTOUR_INTERVAL_M, CONTOUR_INTERVAL_M):
        target = major_parts if level % MAJOR_CONTOUR_INTERVAL_M == 0 else minor_parts
        for line in generator.lines(level):
            if len(line) < 2:
                continue
            points = " ".join(
                f"{px},{py}"
                for px, py in (
                    project_to_frame((float(point[0]), float(point[1])), bbox, frame)
                    for point in line
                )
            )
            target.append(f'<polyline points="{points}" fill="none" />')
    return "".join(minor_parts), "".join(major_parts)


def render_settlement_context(settlement_polygons: list[list[tuple[float, float]]], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    parts = []
    for ring in settlement_polygons:
        path = path_data_from_parts([ring], bbox, frame)
        if path:
            parts.append(
                f'<path d="{path}" fill="#e4dfd6" stroke="#c7beb1" stroke-width="1.6" fill-rule="evenodd" />'
            )
    return "".join(parts)


def render_hydro_lines(hydro_lines: list[list[tuple[float, float]]], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    parts = []
    for line in hydro_lines:
        if len(line) < 2:
            continue
        mapped = " ".join(f"{px},{py}" for px, py in (project_to_frame(point, bbox, frame) for point in line))
        parts.append(
            '<polyline points="{points}" fill="none" stroke="#ffffff" stroke-width="11" '
            'stroke-linecap="round" stroke-linejoin="round" />'.format(points=mapped)
        )
        parts.append(
            '<polyline points="{points}" fill="none" stroke="#6dbbd9" stroke-width="6.2" '
            'stroke-linecap="round" stroke-linejoin="round" />'.format(points=mapped)
        )
    return "".join(parts)


def render_vegetation_groups(vegetation_features: list[dict[str, object]], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    style_map = {
        "agriculture": ('#e8dfbf', '#d1c49a', 1.0),
        "grassland": ('#dfe8be', '#b9c88a', 0.96),
        "scrub": ('#b7c88f', '#7c9363', 0.96),
        "woodland": ('#6f8e57', '#47623a', 0.98),
        "riparian": ('#4f8f73', '#2f624e', 1.0),
    }
    grouped = {key: [] for key in style_map}
    for feature in vegetation_features:
        group = feature["group"]
        fill, stroke, opacity = style_map[group]
        if feature.get("geometry") is not None:
            path = path_data_from_geometry(feature["geometry"], bbox, frame)
        else:
            path = path_data_from_parts(feature.get("parts") or [], bbox, frame)
        if not path:
            continue
        grouped[group].append(
            f'<path d="{path}" fill="{fill}" stroke="{stroke}" stroke-width="2.2" fill-opacity="{opacity}" fill-rule="evenodd" />'
        )

    order = ("agriculture", "grassland", "scrub", "woodland", "riparian")
    return "".join(f'<g id="vegetation-{group}">{"".join(grouped[group])}</g>' for group in order)


def group_anchor(vegetation_features: list[dict[str, object]], groups: tuple[str, ...]) -> tuple[dict[str, object], tuple[float, float]] | None:
    candidates = [feature for feature in vegetation_features if feature["group"] in groups]
    if not candidates:
        return None
    feature = max(candidates, key=feature_area)
    return feature, representative_point(feature)


def render_direct_labels(vegetation_features: list[dict[str, object]], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    specs = [
        ("riparian", ("riparian",), (210, -130), "Riparian corridor"),
        ("woodland", ("woodland",), (-360, -180), "Woodland patches"),
        ("scrub", ("scrub", "grassland"), (180, 150), "Scrub and herbaceous slopes"),
        ("agriculture", ("agriculture",), (-360, 230), "Cultivated valley floor"),
    ]
    parts = ['<g id="direct-labels">']
    for group_name, group_keys, offset, title in specs:
        anchor = group_anchor(vegetation_features, group_keys)
        if anchor is None:
            continue
        feature, point = anchor
        px, py = project_to_frame(point, bbox, frame)
        text_x = px + offset[0]
        text_y = py + offset[1]
        caption = dominant_species_caption(feature)
        parts.append(
            f'<line x1="{px}" y1="{py}" x2="{text_x - 22}" y2="{text_y - 16}" '
            'stroke="#444444" stroke-width="2.5" />'
        )
        parts.append(f'<circle cx="{px}" cy="{py}" r="8" fill="#ffffff" stroke="#444444" stroke-width="2.5" />')
        parts.append(
            f'<text class="label-title" x="{text_x}" y="{text_y}">{title}</text>'
            f'<text class="label-note" x="{text_x}" y="{text_y + 42}">{caption}</text>'
        )
        if group_name == "riparian":
            parts.append(
                f'<text class="label-note" x="{text_x}" y="{text_y + 78}">water-linked vegetation continuity</text>'
            )
    parts.append("</g>")
    return "".join(parts)


def render_scale_bar(x: float, y: float) -> str:
    step = 500
    return "".join(
        [
            f'<text class="meta" x="{x}" y="{y - 42}">Scale 1:{PRINT_SCALE}</text>',
            f'<rect x="{x}" y="{y}" width="{step}" height="54" fill="#111111" />',
            f'<rect x="{x + step}" y="{y}" width="{step}" height="54" fill="#ffffff" stroke="#111111" stroke-width="5" />',
            f'<line x1="{x}" y1="{y}" x2="{x + step * 2}" y2="{y}" stroke="#111111" stroke-width="5" />',
            f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + 78}" stroke="#111111" stroke-width="5" />',
            f'<line x1="{x + step}" y1="{y}" x2="{x + step}" y2="{y + 78}" stroke="#111111" stroke-width="5" />',
            f'<line x1="{x + step * 2}" y1="{y}" x2="{x + step * 2}" y2="{y + 78}" stroke="#111111" stroke-width="5" />',
            f'<text class="meta" x="{x - 8}" y="{y + 118}">0</text>',
            f'<text class="meta" x="{x + step - 26}" y="{y + 118}">500</text>',
            f'<text class="meta" x="{x + step * 2 - 78}" y="{y + 118}">1000 m</text>',
        ]
    )


def render_legend(x: float, y: float) -> str:
    return f"""
  <g id="legend">
    <rect x="{x}" y="{y}" width="1840" height="1220" fill="#fbf8f0" fill-opacity="0.95" stroke="#222222" stroke-width="4" />
    <text class="legend-title" x="{x + 64}" y="{y + 86}">Valley Ecology</text>
    <text class="legend-note" x="{x + 64}" y="{y + 134}">official vegetation polygons + hydrography + terrain</text>

    <line x1="{x + 64}" y1="{y + 226}" x2="{x + 166}" y2="{y + 226}" stroke="#6dbbd9" stroke-width="8" stroke-linecap="round" />
    <text class="legend-item" x="{x + 204}" y="{y + 238}">Watercourse structure</text>

    <rect x="{x + 64}" y="{y + 292}" width="96" height="54" fill="#4f8f73" stroke="#2f624e" stroke-width="3" />
    <text class="legend-item" x="{x + 204}" y="{y + 330}">Riparian corridor</text>

    <rect x="{x + 64}" y="{y + 380}" width="96" height="54" fill="#6f8e57" stroke="#47623a" stroke-width="3" />
    <text class="legend-item" x="{x + 204}" y="{y + 418}">Woodland patches</text>

    <rect x="{x + 64}" y="{y + 468}" width="96" height="54" fill="#b7c88f" stroke="#7c9363" stroke-width="3" />
    <text class="legend-item" x="{x + 204}" y="{y + 506}">Scrub and herbaceous slopes</text>

    <rect x="{x + 64}" y="{y + 556}" width="96" height="54" fill="#e8dfbf" stroke="#d1c49a" stroke-width="3" />
    <text class="legend-item" x="{x + 204}" y="{y + 594}">Cultivated valley floor</text>

    <rect x="{x + 64}" y="{y + 644}" width="96" height="54" fill="#e4dfd6" stroke="#c7beb1" stroke-width="3" />
    <text class="legend-item" x="{x + 204}" y="{y + 682}">Settlement edge</text>

    <text class="legend-note" x="{x + 64}" y="{y + 792}">Reading</text>
    <text class="legend-note" x="{x + 64}" y="{y + 834}">The east side of Nuevo Baztan shifts from urban edge</text>
    <text class="legend-note" x="{x + 64}" y="{y + 872}">into an ecologically structured valley with riparian</text>
    <text class="legend-note" x="{x + 64}" y="{y + 910}">vegetation, holm-oak woodland patches, scrub slopes,</text>
    <text class="legend-note" x="{x + 64}" y="{y + 948}">and cultivated surfaces in the valley floor.</text>

    <text class="legend-note" x="{x + 64}" y="{y + 1046}">Primary source</text>
    <text class="legend-note" x="{x + 64}" y="{y + 1088}">Comunidad de Madrid: Mapa Digital Continuo de Vegetacion (2006)</text>
  </g>
""".strip()


def generate_svg(
    crop_bbox: dict[str, float],
    vegetation_features: list[dict[str, object]],
    hydro_lines: list[list[tuple[float, float]]],
    settlement_polygons: list[list[tuple[float, float]]],
    contour_minor_svg: str,
    contour_major_svg: str,
) -> str:
    crop_w = crop_bbox["maxx"] - crop_bbox["minx"]
    crop_h = crop_bbox["maxy"] - crop_bbox["miny"]
    map_w = round(crop_w * 1000.0 / PRINT_SCALE * 10.0)
    map_h = round(crop_h * 1000.0 / PRINT_SCALE * 10.0)
    frame = (round((CANVAS_W - map_w) / 2), 1580, map_w, map_h)

    legend_x = frame[0] + frame[2] - 1900
    legend_y = frame[1] + frame[3] - 1380
    footer_y = frame[1] + frame[3] + 560
    meta_x = frame[0]

    vegetation_svg = render_vegetation_groups(vegetation_features, crop_bbox, frame)
    hydro_svg = render_hydro_lines(hydro_lines, crop_bbox, frame)
    settlement_svg = render_settlement_context(settlement_polygons, crop_bbox, frame)
    labels_svg = render_direct_labels(vegetation_features, crop_bbox, frame)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="841mm" height="1189mm" viewBox="0 0 {CANVAS_W} {CANVAS_H}" role="img" aria-labelledby="title desc">
  <title id="title">Nuevo Baztan valley ecology</title>
  <desc id="desc">Standalone east-valley ecology board showing official vegetation polygons, hydrography, terrain contours, and the settlement edge of Nuevo Baztan.</desc>
  <defs>
    <style>
      .paper {{ fill: #f6f1e7; }}
      .frame {{ fill: #fbf8f0; stroke: #1c1c1c; stroke-width: 8; }}
      .title {{ font: 700 184px/1 "Helvetica Neue", Arial, sans-serif; letter-spacing: -0.05em; fill: #151515; }}
      .subtitle {{ font: 600 54px/1 "Helvetica Neue", Arial, sans-serif; letter-spacing: 0.14em; text-transform: uppercase; fill: #58624a; }}
      .meta {{ font: 400 30px/1.2 "Helvetica Neue", Arial, sans-serif; fill: #252525; }}
      .note {{ font: 400 28px/1.25 "Helvetica Neue", Arial, sans-serif; fill: #626262; }}
      .legend-title {{ font: 700 52px/1 "Helvetica Neue", Arial, sans-serif; fill: #151515; }}
      .legend-item {{ font: 500 30px/1.2 "Helvetica Neue", Arial, sans-serif; fill: #252525; }}
      .legend-note {{ font: 400 27px/1.2 "Helvetica Neue", Arial, sans-serif; fill: #666666; }}
      .label-title {{ font: 700 34px/1 "Helvetica Neue", Arial, sans-serif; fill: #202020; }}
      .label-note {{ font: 400 27px/1.15 "Helvetica Neue", Arial, sans-serif; fill: #4d4d4d; }}
    </style>
    <clipPath id="map-clip">
      <rect x="{frame[0]}" y="{frame[1]}" width="{frame[2]}" height="{frame[3]}" />
    </clipPath>
  </defs>
  <rect class="paper" width="{CANVAS_W}" height="{CANVAS_H}" />
  <text class="title" x="{meta_x}" y="620">NUEVO BAZTAN</text>
  <text class="subtitle" x="{meta_x + 6}" y="724">Valley Ecology</text>
  <text class="note" x="{meta_x + 6}" y="790">east valley ecological corridor / center {CENTER_LAT:.6f}, {CENTER_LON:.6f}</text>
  <text class="note" x="{meta_x + 6}" y="840">plant structure from official Comunidad de Madrid vegetation polygons</text>
  <rect class="frame" x="{frame[0]}" y="{frame[1]}" width="{frame[2]}" height="{frame[3]}" />
  <g clip-path="url(#map-clip)">
    <g id="terrain-minor" stroke="#ddd7cb" stroke-width="1.9">{contour_minor_svg}</g>
    <g id="terrain-major" stroke="#c4bcad" stroke-width="3.4">{contour_major_svg}</g>
    <g id="settlement-edge">{settlement_svg}</g>
    {vegetation_svg}
    <g id="hydro-network">{hydro_svg}</g>
    {labels_svg}
    {render_legend(legend_x, legend_y)}
  </g>
  {render_scale_bar(meta_x, footer_y)}
  <text class="note" x="{frame[0]}" y="{footer_y + 220}">Sources: Comunidad de Madrid vegetation polygons (2006), IGN MDT05 terrain, IGN hydrography, local OSM buildings.</text>
  <text class="note" x="{frame[0]}" y="{footer_y + 262}">Crop: {int(crop_w)} m x {int(crop_h)} m / contours {CONTOUR_INTERVAL_M} m minor, {MAJOR_CONTOUR_INTERVAL_M} m major.</text>
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--center-lat", type=float, default=DEFAULT_CENTER_LAT)
    parser.add_argument("--center-lon", type=float, default=DEFAULT_CENTER_LON)
    parser.add_argument("--output-svg", type=Path, default=OUTPUT_SVG)
    args = parser.parse_args()

    global CENTER_LAT, CENTER_LON
    CENTER_LAT = args.center_lat
    CENTER_LON = args.center_lon

    crop_bbox = crop_bbox_utm()
    vegetation = load_vegetation_features(crop_bbox)
    terrain = parse_asc(ensure_terrain_file())
    hydro_lines = parse_hydro_gml(ensure_hydro_file(), crop_bbox)
    settlement = load_settlement_context(crop_bbox)
    contour_minor, contour_major = contour_svg_groups(terrain, crop_bbox, (round((CANVAS_W - round((crop_bbox["maxx"] - crop_bbox["minx"]) * 1000.0 / PRINT_SCALE * 10.0)) / 2), 1580, round((crop_bbox["maxx"] - crop_bbox["minx"]) * 1000.0 / PRINT_SCALE * 10.0), round((crop_bbox["maxy"] - crop_bbox["miny"]) * 1000.0 / PRINT_SCALE * 10.0)))
    svg = generate_svg(
        crop_bbox=crop_bbox,
        vegetation_features=vegetation,
        hydro_lines=hydro_lines,
        settlement_polygons=settlement,
        contour_minor_svg=contour_minor,
        contour_major_svg=contour_major,
    )
    args.output_svg.write_text(svg, encoding="utf-8")
    print(f"Wrote {args.output_svg}")
    print(f"Vegetation polygons: {len(vegetation)}")
    print(f"Hydro lines: {len(hydro_lines)}")
    print(f"Settlement polygons: {len(settlement)}")


if __name__ == "__main__":
    main()
