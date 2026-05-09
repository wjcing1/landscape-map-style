#!/usr/bin/env python3
"""Generate a larger-scale territorial analysis SVG for Nuevo Baztan."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import requests
from contourpy import contour_generator
from pyproj import Transformer
from shapely.geometry import LineString, mapping
from shapely.ops import polygonize, unary_union


ROOT = Path(__file__).resolve().parents[1]
INPUT_JSON = ROOT / "out/site-analysis/structured_result.json"
DEFAULT_OUTPUT_SVG = ROOT / "nuevo-baztan-territorial-analysis-a1-center-40_362702-w3_237520.svg"
DEFAULT_OUTPUT_ASC = ROOT / "out/nuevo-baztan-territorial-terrain-5m-center-40_362702-w3_237520-zoomout-olmo.asc"
DEFAULT_OUTPUT_HYDRO = ROOT / "out/nuevo-baztan-territorial-hydro-center-40_362702-w3_237520-zoomout-olmo.gml"
DEFAULT_OUTPUT_OSM = ROOT / "out/nuevo-baztan-territorial-osm-center-40_362702-w3_237520-zoomout-olmo.json"
DEFAULT_OUTPUT_CADASTRE_ZIP = ROOT / "out/nuevo-baztan-cadastre-28100-buildings.zip"
LEGACY_CADASTRE_ZIP = ROOT / "out/territorial-preview/cadastre-28100-buildings.zip"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_FALLBACK_URL = "https://overpass.kumi.systems/api/interpreter"
CADASTRE_BUILDINGS_URL = "https://www.catastro.hacienda.gob.es/INSPIRE/Buildings/28/28100-NUEVO%20BAZTAN/A.ES.SDGC.BU.28100.zip"
GML_NS = "http://www.opengis.net/gml/3.2"

DEFAULT_CENTER_LAT = 40.362702
DEFAULT_CENTER_LON = -3.237520
DEFAULT_HALF_WIDTH_M = 5280
DEFAULT_HALF_HEIGHT_M = 3520
PRINT_SCALE = 16000

CANVAS_W = 11890
CANVAS_H = 8410
TERRAIN_BUFFER_M = 120
CONTOUR_INTERVAL_M = 10
MAJOR_CONTOUR_INTERVAL_M = 50

LAND_FILL_COLORS = {
    "farmland": "#f3ecd1",
    "orchard": "#dde7b7",
    "grass": "#eef3d8",
    "woodland": "#b8d99b",
    "water": "#8fd3ff",
}
CONTOUR_STROKE = "#9a7b56"
MINOR_CONTOUR_OPACITY = 0.28
MAJOR_CONTOUR_OPACITY = 0.42
WATERWAY_STROKE = "#56b8ef"
WATERWAY_SECONDARY_STROKE = "#78c9f5"

TRANSFORM_TO_UTM = Transformer.from_crs("EPSG:4326", "EPSG:25830", always_xy=True)
TRANSFORM_FROM_UTM = Transformer.from_crs("EPSG:25830", "EPSG:4326", always_xy=True)
TRANSFORM_4258_TO_UTM = Transformer.from_crs("EPSG:4258", "EPSG:25830", always_xy=True)

CENTER_LAT = DEFAULT_CENTER_LAT
CENTER_LON = DEFAULT_CENTER_LON
OUTPUT_SVG = DEFAULT_OUTPUT_SVG
OUTPUT_ASC = DEFAULT_OUTPUT_ASC
OUTPUT_HYDRO = DEFAULT_OUTPUT_HYDRO
OUTPUT_OSM = DEFAULT_OUTPUT_OSM
OUTPUT_CADASTRE_ZIP = DEFAULT_OUTPUT_CADASTRE_ZIP
CROP_HALF_WIDTH_M = DEFAULT_HALF_WIDTH_M
CROP_HALF_HEIGHT_M = DEFAULT_HALF_HEIGHT_M


def degrees_per_meter(lat: float) -> tuple[float, float]:
    lat_deg = 1.0 / 111320.0
    lon_deg = 1.0 / (111320.0 * math.cos(math.radians(lat)))
    return lat_deg, lon_deg


def crop_bbox_wgs84() -> dict[str, float]:
    lat_deg, lon_deg = degrees_per_meter(CENTER_LAT)
    return {
        "south": CENTER_LAT - CROP_HALF_HEIGHT_M * lat_deg,
        "west": CENTER_LON - CROP_HALF_WIDTH_M * lon_deg,
        "north": CENTER_LAT + CROP_HALF_HEIGHT_M * lat_deg,
        "east": CENTER_LON + CROP_HALF_WIDTH_M * lon_deg,
    }


def crop_bbox_utm() -> dict[str, float]:
    center_x, center_y = TRANSFORM_TO_UTM.transform(CENTER_LON, CENTER_LAT)
    return {
        "minx": center_x - CROP_HALF_WIDTH_M,
        "maxx": center_x + CROP_HALF_WIDTH_M,
        "miny": center_y - CROP_HALF_HEIGHT_M,
        "maxy": center_y + CROP_HALF_HEIGHT_M,
        "center_x": center_x,
        "center_y": center_y,
    }


def terrain_bbox_utm() -> dict[str, float]:
    bbox = crop_bbox_utm()
    return {
        "minx": bbox["minx"] - TERRAIN_BUFFER_M,
        "maxx": bbox["maxx"] + TERRAIN_BUFFER_M,
        "miny": bbox["miny"] - TERRAIN_BUFFER_M,
        "maxy": bbox["maxy"] + TERRAIN_BUFFER_M,
    }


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


def bbox_intersects_utm(bounds: tuple[float, float, float, float], bbox: dict[str, float]) -> bool:
    minx, miny, maxx, maxy = bounds
    return not (
        maxx < bbox["minx"]
        or minx > bbox["maxx"]
        or maxy < bbox["miny"]
        or miny > bbox["maxy"]
    )


def geometry_bounds_wgs84(geometry: dict) -> tuple[float, float, float, float] | None:
    points = iter_coords(geometry)
    if not points:
        return None
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return min(xs), min(ys), max(xs), max(ys)


def bounds_intersect_wgs84(
    first: tuple[float, float, float, float],
    second: tuple[float, float, float, float],
) -> bool:
    return not (
        first[2] < second[0]
        or first[0] > second[2]
        or first[3] < second[1]
        or first[1] > second[3]
    )


def overpass_query(bbox: dict[str, float]) -> str:
    south = bbox["south"]
    west = bbox["west"]
    north = bbox["north"]
    east = bbox["east"]
    return f"""
[out:json][timeout:120];
(
  way["highway"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
  way["building"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
  way["landuse"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
  relation["landuse"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
  way["natural"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
  relation["natural"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
  way["leisure"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
  relation["leisure"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
  way["water"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
  relation["water"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
  way["waterway"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
  relation["waterway"="riverbank"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
  way["waterway"="riverbank"]({south:.7f},{west:.7f},{north:.7f},{east:.7f});
);
out geom;
""".strip()


def close_ring(coords: list[list[float]]) -> list[list[float]]:
    if not coords:
        return coords
    if coords[0] == coords[-1]:
        return coords
    return coords + [coords[0]]


def feature_from_overpass_way(element: dict[str, object]) -> dict[str, object] | None:
    tags = element.get("tags") or {}
    geometry = element.get("geometry") or []
    if not isinstance(tags, dict) or not geometry:
        return None
    coords = [[node["lon"], node["lat"]] for node in geometry if "lon" in node and "lat" in node]
    if len(coords) < 2:
        return None

    layer = None
    geom = None
    if "highway" in tags:
        layer = "roads"
        geom = {"type": "LineString", "coordinates": coords}
    elif "waterway" in tags and tags.get("waterway") != "riverbank":
        layer = "waterway"
        geom = {"type": "LineString", "coordinates": coords}
    elif "building" in tags:
        layer = "buildings"
        geom = {"type": "Polygon", "coordinates": [close_ring(coords)]}
    elif tags.get("natural") == "water" or "water" in tags or tags.get("waterway") == "riverbank":
        layer = "water"
        geom = {"type": "Polygon", "coordinates": [close_ring(coords)]}
    elif any(key in tags for key in ("landuse", "natural", "leisure")):
        layer = "land-use"
        geom = {"type": "Polygon", "coordinates": [close_ring(coords)]}
    else:
        return None

    return {
        "type": "Feature",
        "id": f"way/{element.get('id')}",
        "properties": {
            "osm_type": "way",
            "tags": tags,
            "layer": layer,
        },
        "geometry": geom,
    }


def feature_from_overpass_relation(element: dict[str, object]) -> dict[str, object] | None:
    tags = element.get("tags") or {}
    members = element.get("members") or []
    if not isinstance(tags, dict) or not members:
        return None

    outer_lines = []
    inner_lines = []
    for member in members:
        geometry = member.get("geometry") or []
        coords = [[node["lon"], node["lat"]] for node in geometry if "lon" in node and "lat" in node]
        if len(coords) < 2:
            continue
        line = LineString(coords)
        if member.get("role") == "inner":
            inner_lines.append(line)
        else:
            outer_lines.append(line)

    if not outer_lines:
        return None

    outer_polygons = list(polygonize(outer_lines))
    if not outer_polygons:
        return None
    shape = unary_union(outer_polygons)

    if inner_lines:
        inner_polygons = list(polygonize(inner_lines))
        if inner_polygons:
            shape = shape.difference(unary_union(inner_polygons))

    if shape.is_empty:
        return None

    geometry = mapping(shape)
    if "building" in tags:
        layer = "buildings"
    elif tags.get("natural") == "water" or "water" in tags or tags.get("waterway") == "riverbank":
        layer = "water"
    elif any(key in tags for key in ("landuse", "natural", "leisure")):
        layer = "land-use"
    else:
        return None

    return {
        "type": "Feature",
        "id": f'relation/{element.get("id")}',
        "properties": {
            "osm_type": "relation",
            "tags": tags,
            "layer": layer,
        },
        "geometry": geometry,
    }


def parse_overpass_features(payload: dict[str, object]) -> list[dict]:
    features: list[dict] = []
    for element in payload.get("elements") or []:
        if element.get("type") == "way":
            feature = feature_from_overpass_way(element)
        elif element.get("type") == "relation":
            feature = feature_from_overpass_relation(element)
        else:
            continue
        if feature is not None:
            features.append(feature)
    return features


def load_local_fallback_features() -> list[dict]:
    raw = json.loads(INPUT_JSON.read_text(encoding="utf-8"))
    bbox = crop_bbox_wgs84()
    return [
        feature
        for feature in raw["feature_collection"]["features"]
        if bbox_intersects_wgs84(feature.get("geometry") or {}, bbox)
    ]


def fetch_overpass_payload(query: str) -> dict[str, object]:
    last_error: Exception | None = None
    for url in (OVERPASS_URL, OVERPASS_FALLBACK_URL):
        try:
            response = requests.post(url, data=query.encode("utf-8"), timeout=180)
            response.raise_for_status()
            payload = response.json()
            if payload.get("elements"):
                return payload
        except Exception as exc:
            last_error = exc
    if last_error is not None:
        raise last_error
    raise RuntimeError("Overpass did not return any elements.")


def load_cropped_features() -> list[dict]:
    bbox = crop_bbox_wgs84()
    query = overpass_query(bbox)
    try:
        payload = fetch_overpass_payload(query)
        OUTPUT_OSM.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_OSM.write_text(json.dumps(payload), encoding="utf-8")
        return parse_overpass_features(payload)
    except Exception:
        if OUTPUT_OSM.exists():
            payload = json.loads(OUTPUT_OSM.read_text(encoding="utf-8"))
            return parse_overpass_features(payload)
        return load_local_fallback_features()


def describe_osm_source() -> str:
    if OUTPUT_OSM.exists():
        return f"Cached territorial OSM at {OUTPUT_OSM}"
    return f"Using local structured-result fallback from {INPUT_JSON}"


def ensure_terrain_file() -> Path:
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
    try:
        response = requests.get(
            "https://servicios.idee.es/wcs-inspire/mdt",
            params=params,
            timeout=120,
        )
        response.raise_for_status()
        asc_text = extract_asc_text(response.text)
        OUTPUT_ASC.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_ASC.write_text(asc_text, encoding="utf-8")
        return OUTPUT_ASC
    except Exception:
        if OUTPUT_ASC.exists():
            return OUTPUT_ASC
        raise


def ensure_hydro_file() -> Path:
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
    try:
        response = requests.get(
            "https://servicios.idee.es/wfs-inspire/hidrografia",
            params=params,
            timeout=120,
        )
        response.raise_for_status()
        OUTPUT_HYDRO.parent.mkdir(parents=True, exist_ok=True)
        OUTPUT_HYDRO.write_text(response.text, encoding="utf-8")
        return OUTPUT_HYDRO
    except Exception:
        if OUTPUT_HYDRO.exists():
            return OUTPUT_HYDRO
        raise


def ensure_cadastre_buildings_zip() -> Path:
    if OUTPUT_CADASTRE_ZIP.exists():
        return OUTPUT_CADASTRE_ZIP
    if LEGACY_CADASTRE_ZIP.exists():
        return LEGACY_CADASTRE_ZIP

    response = requests.get(CADASTRE_BUILDINGS_URL, timeout=180)
    response.raise_for_status()
    OUTPUT_CADASTRE_ZIP.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_CADASTRE_ZIP.write_bytes(response.content)
    return OUTPUT_CADASTRE_ZIP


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
    values = []
    for row_line in lines[index : index + nrows]:
        row = [float(value) for value in row_line.split()]
        if len(row) != ncols:
            raise ValueError("ASC row width does not match ncols.")
        values.append(row)

    data_top_to_bottom = np.array(values, dtype=float)
    nodata = header.get("nodata_value")
    if nodata is not None:
        data_top_to_bottom[data_top_to_bottom == nodata] = np.nan

    data = np.flipud(data_top_to_bottom)
    x = header["xllcorner"] + header["cellsize"] * (np.arange(ncols) + 0.5)
    y = header["yllcorner"] + header["cellsize"] * (np.arange(nrows) + 0.5)
    return {"x": x, "y": y, "z": data, "cellsize": header["cellsize"]}


def parse_hydro_gml(path: Path) -> list[dict[str, object]]:
    ns = {
        "gml": "http://www.opengis.net/gml/3.2",
        "wfs": "http://www.opengis.net/wfs/2.0",
        "hy-p": "http://inspire.ec.europa.eu/schemas/hy-p/4.0",
        "gn": "http://inspire.ec.europa.eu/schemas/gn/4.0",
    }
    root = ET.fromstring(path.read_text(encoding="utf-8"))
    features: list[dict[str, object]] = []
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
            coords.append((lon, lat))
        name_node = watercourse.find(".//gn:text", ns)
        width_lower = watercourse.find(".//hy-p:lower", ns)
        width_upper = watercourse.find(".//hy-p:upper", ns)
        features.append(
            {
                "name": name_node.text if name_node is not None else "",
                "width_lower_m": float(width_lower.text) if width_lower is not None and width_lower.text else None,
                "width_upper_m": float(width_upper.text) if width_upper is not None and width_upper.text else None,
                "coords": coords,
            }
        )
    return features


def parse_gml_pos_list(pos_list: ET.Element) -> list[list[float]]:
    if not pos_list.text:
        return []
    values = [float(value) for value in pos_list.text.split()]
    dimension = int(pos_list.attrib.get("srsDimension", "2"))
    coords = []
    for idx in range(0, len(values), dimension):
        if idx + 1 >= len(values):
            break
        coords.append([values[idx], values[idx + 1]])
    return coords


def parse_linear_ring_utm(linear_ring: ET.Element | None) -> list[list[float]]:
    if linear_ring is None:
        return []
    pos_list = linear_ring.find(f"{{{GML_NS}}}posList")
    if pos_list is not None:
        return close_ring(parse_gml_pos_list(pos_list))

    coords = []
    for position in linear_ring.findall(f"{{{GML_NS}}}pos"):
        if not position.text:
            continue
        values = [float(value) for value in position.text.split()]
        if len(values) >= 2:
            coords.append([values[0], values[1]])
    return close_ring(coords)


def parse_building_bounds_utm(building: ET.Element) -> tuple[float, float, float, float] | None:
    envelope = building.find(f".//{{{GML_NS}}}Envelope")
    if envelope is None:
        return None
    lower = envelope.find(f"{{{GML_NS}}}lowerCorner")
    upper = envelope.find(f"{{{GML_NS}}}upperCorner")
    if lower is None or upper is None or not lower.text or not upper.text:
        return None
    lower_values = [float(value) for value in lower.text.split()]
    upper_values = [float(value) for value in upper.text.split()]
    if len(lower_values) < 2 or len(upper_values) < 2:
        return None
    return (lower_values[0], lower_values[1], upper_values[0], upper_values[1])


def extract_building_polygons_utm(building: ET.Element) -> list[list[list[list[float]]]]:
    polygons: list[list[list[list[float]]]] = []
    for patch in building.findall(f".//{{{GML_NS}}}PolygonPatch"):
        exterior = parse_linear_ring_utm(patch.find(f"{{{GML_NS}}}exterior/{{{GML_NS}}}LinearRing"))
        if exterior:
            polygons.append([exterior])

    if polygons:
        return polygons

    for polygon in building.findall(f".//{{{GML_NS}}}Polygon"):
        exterior = parse_linear_ring_utm(polygon.find(f"{{{GML_NS}}}exterior/{{{GML_NS}}}LinearRing"))
        if exterior:
            polygons.append([exterior])

    return polygons


def polygon_from_utm_to_wgs84(polygon: list[list[list[float]]]) -> list[list[list[float]]]:
    converted: list[list[list[float]]] = []
    for ring in polygon:
        converted.append([list(TRANSFORM_FROM_UTM.transform(x, y)) for x, y in ring])
    return converted


def parse_cadastre_buildings_zip(zip_path: Path, bbox: dict[str, float]) -> list[dict]:
    with zipfile.ZipFile(zip_path) as archive:
        gml_name = next((name for name in archive.namelist() if name.lower().endswith(".building.gml")), None)
        if gml_name is None:
            raise FileNotFoundError(f"No building GML found in {zip_path}")
        root = ET.fromstring(archive.read(gml_name))

    features: list[dict] = []
    for member in root:
        if member.tag.rsplit("}", 1)[-1] not in {"featureMember", "member"}:
            continue

        building = next((child for child in member if child.tag.rsplit("}", 1)[-1] == "Building"), None)
        if building is None:
            continue

        bounds = parse_building_bounds_utm(building)
        if bounds is not None and not bbox_intersects_utm(bounds, bbox):
            continue

        polygons_utm = extract_building_polygons_utm(building)
        if not polygons_utm:
            continue

        polygons_wgs84 = [polygon_from_utm_to_wgs84(polygon) for polygon in polygons_utm]
        geometry = (
            {"type": "Polygon", "coordinates": polygons_wgs84[0]}
            if len(polygons_wgs84) == 1
            else {"type": "MultiPolygon", "coordinates": polygons_wgs84}
        )
        if bounds is None and not bbox_intersects_wgs84(geometry, crop_bbox_wgs84()):
            continue

        features.append(
            {
                "type": "Feature",
                "id": building.attrib.get(f"{{{GML_NS}}}id", ""),
                "properties": {
                    "layer": "buildings",
                    "source": "catastro",
                    "cadastre_id": building.attrib.get(f"{{{GML_NS}}}id", ""),
                    "tags": {"building": "yes"},
                },
                "geometry": geometry,
            }
        )

    return features


def merge_building_sources(cadastre_buildings: list[dict], osm_buildings: list[dict]) -> list[dict]:
    if not cadastre_buildings:
        return osm_buildings

    cadastre_bounds = [
        bounds
        for feature in cadastre_buildings
        for bounds in [geometry_bounds_wgs84(feature.get("geometry") or {})]
        if bounds is not None
    ]
    merged = list(cadastre_buildings)

    for feature in osm_buildings:
        bounds = geometry_bounds_wgs84(feature.get("geometry") or {})
        if bounds is None:
            continue
        if any(bounds_intersect_wgs84(bounds, cadastre_bound) for cadastre_bound in cadastre_bounds):
            continue
        properties = dict(feature.get("properties") or {})
        properties["source"] = "osm-edge"
        merged.append({**feature, "properties": properties})

    return merged


def load_building_features(features: list[dict]) -> list[dict]:
    osm_buildings = [
        feature
        for feature in features
        if (feature.get("properties") or {}).get("layer") == "buildings"
    ]
    try:
        cadastre_zip = ensure_cadastre_buildings_zip()
        cadastre_features = parse_cadastre_buildings_zip(cadastre_zip, crop_bbox_utm())
        if cadastre_features:
            return merge_building_sources(cadastre_features, osm_buildings)
    except Exception:
        pass
    return osm_buildings


def projected_point(lon: float, lat: float) -> tuple[float, float]:
    return TRANSFORM_TO_UTM.transform(lon, lat)


def project_to_frame(point: tuple[float, float], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> tuple[float, float]:
    x0, y0, width, height = frame
    px = x0 + ((point[0] - bbox["minx"]) / (bbox["maxx"] - bbox["minx"])) * width
    py = y0 + height - ((point[1] - bbox["miny"]) / (bbox["maxy"] - bbox["miny"])) * height
    return round(px, 2), round(py, 2)


def svg_for_geometry(geometry: dict, bbox: dict[str, float], frame: tuple[float, float, float, float], attrs: str) -> str:
    geom_type = geometry.get("type")
    coords = geometry.get("coordinates")
    if not coords:
        return ""

    def mapped(points: list[list[float]]) -> str:
        projected = [project_to_frame(projected_point(point[0], point[1]), bbox, frame) for point in points]
        return " ".join(f"{px},{py}" for px, py in projected)

    if geom_type == "LineString":
        return f'<polyline points="{mapped(coords)}" {attrs} />'
    if geom_type == "Polygon":
        return "".join(f'<polygon points="{mapped(ring)}" {attrs} />' for ring in coords)
    if geom_type == "MultiLineString":
        return "".join(f'<polyline points="{mapped(line)}" {attrs} />' for line in coords)
    if geom_type == "MultiPolygon":
        return "".join(
            f'<polygon points="{mapped(ring)}" {attrs} />'
            for polygon in coords
            for ring in polygon
        )
    return ""


def line_length(points: np.ndarray) -> float:
    if len(points) < 2:
        return 0.0
    diff = np.diff(points, axis=0)
    return float(np.hypot(diff[:, 0], diff[:, 1]).sum())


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
            if len(line) < 2 or line_length(line) < 60:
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


def land_matrix_category(tags: dict[str, object]) -> str:
    landuse = tags.get("landuse", "")
    natural = tags.get("natural", "")
    leisure = tags.get("leisure", "")

    if landuse in {"orchard", "vineyard"}:
        return "orchard"
    if landuse in {"farmland", "allotments"}:
        return "farmland"
    if leisure in {"park", "garden"} or landuse in {"grass", "meadow", "recreation_ground"} or natural in {"grassland"}:
        return "grass"
    if landuse in {"forest"} or natural in {"wood", "scrub", "heath", "wetland"}:
        return "woodland"
    if landuse in {"residential", "industrial", "commercial"}:
        return "skip"
    return "grass"


def render_land_matrix(features: list[dict], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    styles = {
        "farmland": f'fill="{LAND_FILL_COLORS["farmland"]}" stroke="none"',
        "orchard": f'fill="{LAND_FILL_COLORS["orchard"]}" stroke="none"',
        "grass": f'fill="{LAND_FILL_COLORS["grass"]}" stroke="none"',
        "woodland": f'fill="{LAND_FILL_COLORS["woodland"]}" stroke="none"',
    }
    grouped = {key: [] for key in styles}
    for feature in features:
        props = feature.get("properties") or {}
        if props.get("layer") != "land-use":
            continue
        category = land_matrix_category(props.get("tags") or {})
        if category == "skip":
            continue
        grouped[category].append(svg_for_geometry(feature.get("geometry") or {}, bbox, frame, styles[category]))
    order = ("grass", "farmland", "orchard", "woodland")
    return "".join("".join(grouped[key]) for key in order)


def road_class(tags: dict[str, object]) -> str:
    highway = tags.get("highway", "")
    if highway in {"motorway", "trunk", "primary", "secondary", "secondary_link", "primary_link"}:
        return "arterial"
    if highway in {"tertiary", "tertiary_link", "unclassified"}:
        return "secondary"
    if highway in {"residential", "living_street", "service"}:
        return "local"
    return "rural"


def render_roads(features: list[dict], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    style_map = {
        "arterial": 'fill="none" stroke="#4f4c49" stroke-width="16" stroke-linecap="round" stroke-linejoin="round"',
        "secondary": 'fill="none" stroke="#706b67" stroke-width="10" stroke-linecap="round" stroke-linejoin="round"',
        "local": 'fill="none" stroke="#908983" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"',
        "rural": 'fill="none" stroke="#aaa39d" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="18 12"',
    }
    grouped = {key: [] for key in style_map}
    for feature in features:
        props = feature.get("properties") or {}
        if props.get("layer") != "roads":
            continue
        klass = road_class(props.get("tags") or {})
        grouped[klass].append(svg_for_geometry(feature.get("geometry") or {}, bbox, frame, style_map[klass]))
    return "".join("".join(grouped[key]) for key in ("arterial", "secondary", "local", "rural"))


def render_buildings(features: list[dict], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    attrs = 'fill="#111111" stroke="#111111" stroke-width="0.8" stroke-linejoin="round"'
    return "".join(
        svg_for_geometry(feature.get("geometry") or {}, bbox, frame, attrs)
        for feature in features
        if (feature.get("properties") or {}).get("layer") == "buildings"
    )


def render_water_polygons(features: list[dict], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    attrs = f'fill="{LAND_FILL_COLORS["water"]}" stroke="none"'
    return "".join(
        svg_for_geometry(feature.get("geometry") or {}, bbox, frame, attrs)
        for feature in features
        if (feature.get("properties") or {}).get("layer") == "water"
    )


def render_waterway_features(features: list[dict], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    attrs = f'fill="none" stroke="{WATERWAY_STROKE}" stroke-width="3.5" stroke-linecap="round" stroke-linejoin="round"'
    dashed_attrs = (
        f'fill="none" stroke="{WATERWAY_SECONDARY_STROKE}" stroke-width="2.6" '
        'stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="16 10"'
    )
    parts = []
    for feature in features:
        props = feature.get("properties") or {}
        if props.get("layer") != "waterway":
            continue
        waterway = (props.get("tags") or {}).get("waterway", "")
        attrs_to_use = attrs if waterway in {"river", "canal"} else dashed_attrs
        parts.append(svg_for_geometry(feature.get("geometry") or {}, bbox, frame, attrs_to_use))
    return "".join(parts)


def hydro_length_meters(coords: list[tuple[float, float]]) -> float:
    if len(coords) < 2:
        return 0.0
    utm_points = [TRANSFORM_4258_TO_UTM.transform(lon, lat) for lon, lat in coords]
    total = 0.0
    for first, second in zip(utm_points, utm_points[1:]):
        total += math.hypot(second[0] - first[0], second[1] - first[1])
    return total


def render_hydro_lines(hydro: list[dict[str, object]], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    parts = []
    for feature in hydro:
        coords = feature.get("coords") or []
        if len(coords) < 2:
            continue
        length = hydro_length_meters(coords)
        is_main = bool(feature.get("name")) or length > 1200
        lower = feature.get("width_lower_m")
        upper = feature.get("width_upper_m")
        width_m = (lower + upper) * 0.5 if lower is not None and upper is not None else 2.8
        width_units = max(2.0, width_m * 1000.0 / PRINT_SCALE * 10.0)
        projected = " ".join(
            f"{px},{py}"
            for px, py in (
                project_to_frame(TRANSFORM_4258_TO_UTM.transform(lon, lat), bbox, frame)
                for lon, lat in coords
            )
        )
        stroke = WATERWAY_STROKE if is_main else WATERWAY_SECONDARY_STROKE
        dash_attr = "" if is_main else ' stroke-dasharray="18 12"'
        line = (
            f'<polyline points="{projected}" fill="none" stroke="{stroke}" '
            f'stroke-width="{round(width_units, 2)}" stroke-linecap="round" stroke-linejoin="round"{dash_attr} />'
        )
        parts.append(line)
    return "".join(parts)


def render_hydro_ecology(features: list[dict], hydro: list[dict[str, object]], bbox: dict[str, float], frame: tuple[float, float, float, float]) -> str:
    return (
        render_water_polygons(features, bbox, frame)
        + render_waterway_features(features, bbox, frame)
        + render_hydro_lines(hydro, bbox, frame)
    )


def render_scale_bar(x: float, y: float) -> str:
    step_m = 500 if PRINT_SCALE <= 12000 else 1000
    step = round(step_m * 10000.0 / PRINT_SCALE)
    return "".join(
        [
            f'<text class="meta" x="{x}" y="{y - 42}">Scale 1:{PRINT_SCALE}</text>',
            f'<rect x="{x}" y="{y}" width="{step}" height="56" fill="#111111" />',
            f'<rect x="{x + step}" y="{y}" width="{step}" height="56" fill="#ffffff" stroke="#111111" stroke-width="5" />',
            f'<line x1="{x}" y1="{y}" x2="{x + step * 2}" y2="{y}" stroke="#111111" stroke-width="5" />',
            f'<line x1="{x}" y1="{y}" x2="{x}" y2="{y + 80}" stroke="#111111" stroke-width="5" />',
            f'<line x1="{x + step}" y1="{y}" x2="{x + step}" y2="{y + 80}" stroke="#111111" stroke-width="5" />',
            f'<line x1="{x + step * 2}" y1="{y}" x2="{x + step * 2}" y2="{y + 80}" stroke="#111111" stroke-width="5" />',
            f'<text class="meta" x="{x - 8}" y="{y + 126}">0</text>',
            f'<text class="meta" x="{x + step}" y="{y + 126}" text-anchor="middle">{step_m}</text>',
            f'<text class="meta" x="{x + step * 2}" y="{y + 126}" text-anchor="end">{step_m * 2} m</text>',
        ]
    )


def render_north_arrow(x: float, y: float) -> str:
    return "".join(
        [
            f'<text class="meta" x="{x - 10}" y="{y - 20}">N</text>',
            f'<line x1="{x}" y1="{y + 100}" x2="{x}" y2="{y}" stroke="#111111" stroke-width="8" />',
            f'<polygon points="{x},{y - 36} {x - 24},{y + 14} {x + 24},{y + 14}" fill="#111111" />',
        ]
    )


def render_legend(x: float, y: float) -> str:
    line_y = [y + 120, y + 214, y + 308]
    return f"""
  <g id="territorial-legend">
    <rect x="{x}" y="{y}" width="1690" height="980" fill="#ffffff" fill-opacity="0.94" stroke="#111111" stroke-width="4" />
    <text class="legend-title" x="{x + 58}" y="{y + 74}">Legend</text>
    <rect x="{x + 58}" y="{y + 112}" width="88" height="56" fill="#111111" />
    <text class="legend-item" x="{x + 186}" y="{y + 154}">Settlement</text>
    <line x1="{x + 58}" y1="{line_y[0]}" x2="{x + 146}" y2="{line_y[0]}" stroke="#4f4c49" stroke-width="16" stroke-linecap="round" />
    <text class="legend-item" x="{x + 186}" y="{y + 224}">Primary roads</text>
    <line x1="{x + 58}" y1="{line_y[1]}" x2="{x + 146}" y2="{line_y[1]}" stroke="#706b67" stroke-width="10" stroke-linecap="round" />
    <text class="legend-item" x="{x + 186}" y="{y + 318}">Secondary / local roads</text>
    <line x1="{x + 58}" y1="{line_y[2]}" x2="{x + 146}" y2="{line_y[2]}" stroke="#aaa39d" stroke-width="3.5" stroke-linecap="round" stroke-dasharray="18 12" />
    <text class="legend-item" x="{x + 186}" y="{y + 342}">Tracks / rural paths</text>
    <rect x="{x + 58}" y="{y + 380}" width="88" height="56" fill="{LAND_FILL_COLORS["water"]}" />
    <text class="legend-item" x="{x + 186}" y="{y + 420}">Water system</text>
    <rect x="{x + 58}" y="{y + 474}" width="88" height="56" fill="{LAND_FILL_COLORS["farmland"]}" />
    <text class="legend-item" x="{x + 186}" y="{y + 514}">Farmland</text>
    <rect x="{x + 58}" y="{y + 568}" width="88" height="56" fill="{LAND_FILL_COLORS["orchard"]}" />
    <text class="legend-item" x="{x + 186}" y="{y + 608}">Orchard / vineyard</text>
    <rect x="{x + 58}" y="{y + 662}" width="88" height="56" fill="{LAND_FILL_COLORS["grass"]}" />
    <text class="legend-item" x="{x + 186}" y="{y + 702}">Grass / meadow</text>
    <rect x="{x + 58}" y="{y + 756}" width="88" height="56" fill="{LAND_FILL_COLORS["woodland"]}" />
    <text class="legend-item" x="{x + 186}" y="{y + 796}">Woodland</text>
    <text class="legend-note" x="{x + 58}" y="{y + 892}">Swiss topo-inspired land-use fills,</text>
    <text class="legend-note" x="{x + 58}" y="{y + 930}">bright blue hydrography, and lighter 10 m contours.</text>
  </g>
""".strip()


def render_map_border(frame: tuple[float, float, float, float]) -> str:
    return (
        f'<g id="map-border"><rect x="{frame[0]}" y="{frame[1]}" width="{frame[2]}" height="{frame[3]}" '
        'fill="none" stroke="#111111" stroke-width="10" /></g>'
    )


def generate_svg(
    features: list[dict],
    terrain: dict[str, object],
    hydro: list[dict[str, object]],
    building_features: list[dict] | None = None,
) -> str:
    bbox = crop_bbox_utm()
    crop_w = bbox["maxx"] - bbox["minx"]
    crop_h = bbox["maxy"] - bbox["miny"]
    map_w = round(crop_w * 1000.0 / PRINT_SCALE * 10.0)
    map_h = round(crop_h * 1000.0 / PRINT_SCALE * 10.0)
    frame = (round((CANVAS_W - map_w) / 2), 1580, map_w, map_h)

    minor_contours, major_contours = contour_svg_groups(terrain, bbox, frame)
    land_matrix = render_land_matrix(features, bbox, frame)
    hydro_svg = render_hydro_ecology(features, hydro, bbox, frame)
    roads = render_roads(features, bbox, frame)
    buildings_source = building_features or features
    buildings = render_buildings(buildings_source, bbox, frame)
    buildings_note = (
        "Base: Catastro buildings + OSM land use/roads + IGN MDT05 WCS + IGN hydrografia WFS"
        if any((feature.get("properties") or {}).get("source") == "catastro" for feature in buildings_source)
        else "Base: OSM territorial crop + IGN MDT05 WCS + IGN hydrografia WFS"
    )

    meta_x = frame[0]
    footer_y = frame[1] + frame[3] + 620
    legend_x = frame[0] + frame[2] - 1870
    legend_y = frame[1] + frame[3] - 1110
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1189mm" height="841mm" viewBox="0 0 {CANVAS_W} {CANVAS_H}" role="img" aria-labelledby="title desc">
  <title id="title">Nuevo Baztan territorial analysis</title>
  <desc id="desc">Single-map A1 territorial analysis drawing of Nuevo Baztan with Swiss topo-inspired land-use fills, brighter hydrography, lighter contour lines, road hierarchy, and black building masses using official cadastre buildings when available.</desc>
  <defs>
    <style>
      .paper {{ fill: #ffffff; }}
      .title {{ font: 700 210px/1 "Helvetica Neue", Arial, sans-serif; letter-spacing: -0.05em; fill: #111111; }}
      .subtitle {{ font: 500 62px/1 "Helvetica Neue", Arial, sans-serif; letter-spacing: 0.14em; text-transform: uppercase; fill: #555555; }}
      .meta {{ font: 400 34px/1.25 "Helvetica Neue", Arial, sans-serif; fill: #222222; }}
      .note {{ font: 400 30px/1.25 "Helvetica Neue", Arial, sans-serif; fill: #666666; }}
      .legend-title {{ font: 600 42px/1 "Helvetica Neue", Arial, sans-serif; fill: #111111; }}
      .legend-item {{ font: 400 30px/1.25 "Helvetica Neue", Arial, sans-serif; fill: #222222; }}
      .legend-note {{ font: 400 28px/1.25 "Helvetica Neue", Arial, sans-serif; fill: #666666; }}
    </style>
    <clipPath id="map-clip">
      <rect x="{frame[0]}" y="{frame[1]}" width="{frame[2]}" height="{frame[3]}" />
    </clipPath>
  </defs>
  <rect class="paper" width="{CANVAS_W}" height="{CANVAS_H}" />
  <text class="title" x="{meta_x}" y="640">NUEVO BAZTAN</text>
  <text class="subtitle" x="{meta_x + 10}" y="760">Territorial Analysis</text>
  <text class="note" x="{meta_x + 10}" y="840">center {CENTER_LAT:.6f}, {CENTER_LON:.6f}</text>
  <rect x="{frame[0]}" y="{frame[1]}" width="{frame[2]}" height="{frame[3]}" fill="#ffffff" />
  <g clip-path="url(#map-clip)">
    <g id="land-matrix">{land_matrix}</g>
    <g id="contours-minor" stroke="{CONTOUR_STROKE}" stroke-opacity="{MINOR_CONTOUR_OPACITY}" stroke-width="0.5">{minor_contours}</g>
    <g id="contours-major" stroke="{CONTOUR_STROKE}" stroke-opacity="{MAJOR_CONTOUR_OPACITY}" stroke-width="0.8">{major_contours}</g>
    <g id="hydro-ecology">{hydro_svg}</g>
    <g id="roads">{roads}</g>
    <g id="buildings">{buildings}</g>
    {render_legend(legend_x, legend_y)}
  </g>
  {render_scale_bar(meta_x, footer_y)}
  {render_north_arrow(meta_x + 1520, footer_y + 10)}
  <text class="note" x="{frame[0] + frame[2] - 2620}" y="{footer_y - 40}">{buildings_note}</text>
  <text class="note" x="{frame[0] + frame[2] - 2620}" y="{footer_y + 10}">Extent: {int(crop_w)} m x {int(crop_h)} m</text>
  <text class="note" x="{frame[0] + frame[2] - 2620}" y="{footer_y + 60}">Contours: {CONTOUR_INTERVAL_M} m interval, {MAJOR_CONTOUR_INTERVAL_M} m index</text>
  {render_map_border(frame)}
</svg>
"""


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--center-lat", type=float, default=DEFAULT_CENTER_LAT)
    parser.add_argument("--center-lon", type=float, default=DEFAULT_CENTER_LON)
    parser.add_argument("--half-width-m", type=float, default=DEFAULT_HALF_WIDTH_M)
    parser.add_argument("--half-height-m", type=float, default=DEFAULT_HALF_HEIGHT_M)
    parser.add_argument("--output-svg", type=Path, default=DEFAULT_OUTPUT_SVG)
    parser.add_argument("--output-asc", type=Path, default=DEFAULT_OUTPUT_ASC)
    parser.add_argument("--output-hydro", type=Path, default=DEFAULT_OUTPUT_HYDRO)
    parser.add_argument("--output-osm", type=Path, default=DEFAULT_OUTPUT_OSM)
    parser.add_argument("--output-cadastre-zip", type=Path, default=DEFAULT_OUTPUT_CADASTRE_ZIP)
    args = parser.parse_args()

    global CENTER_LAT, CENTER_LON, CROP_HALF_WIDTH_M, CROP_HALF_HEIGHT_M
    global OUTPUT_SVG, OUTPUT_ASC, OUTPUT_HYDRO, OUTPUT_OSM, OUTPUT_CADASTRE_ZIP
    CENTER_LAT = args.center_lat
    CENTER_LON = args.center_lon
    CROP_HALF_WIDTH_M = args.half_width_m
    CROP_HALF_HEIGHT_M = args.half_height_m
    OUTPUT_SVG = args.output_svg
    OUTPUT_ASC = args.output_asc
    OUTPUT_HYDRO = args.output_hydro
    OUTPUT_OSM = args.output_osm
    OUTPUT_CADASTRE_ZIP = args.output_cadastre_zip

    features = load_cropped_features()
    building_features = load_building_features(features)
    terrain = parse_asc(ensure_terrain_file())
    hydro = parse_hydro_gml(ensure_hydro_file())
    svg = generate_svg(features=features, terrain=terrain, hydro=hydro, building_features=building_features)
    OUTPUT_SVG.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_SVG.write_text(svg, encoding="utf-8")
    print(f"Wrote {OUTPUT_SVG}")
    print(f"Cached terrain grid at {OUTPUT_ASC}")
    print(f"Cached hydrography at {OUTPUT_HYDRO}")
    print(f"Building source: {'Catastro official building.gml' if any((feature.get('properties') or {}).get('source') == 'catastro' for feature in building_features) else 'OSM buildings fallback'}")
    print(describe_osm_source())


if __name__ == "__main__":
    main()
