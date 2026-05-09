#!/usr/bin/env python3
"""Generate a runoff and flow accumulation territorial SVG for Nuevo Baztan."""

from __future__ import annotations

import argparse
from collections import deque
import json
import math
from pathlib import Path
import sys

import numpy as np


SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.append(str(SCRIPT_DIR))

import generate_nuevo_baztan_territorial_analysis as territorial
import generate_nuevo_baztan_valley_ecology as valley


ROOT = Path(__file__).resolve().parents[1]
OUTPUT_SVG = ROOT / "nuevo-baztan-runoff-flow-accumulation-a1-center-40_362702-w3_237520.svg"
TERRAIN_ASC = territorial.DEFAULT_OUTPUT_ASC
HYDRO_GML = territorial.DEFAULT_OUTPUT_HYDRO
OSM_JSON = territorial.DEFAULT_OUTPUT_OSM

DEFAULT_CENTER_LAT = territorial.DEFAULT_CENTER_LAT
DEFAULT_CENTER_LON = territorial.DEFAULT_CENTER_LON
HALF_WIDTH_M = territorial.DEFAULT_HALF_WIDTH_M
HALF_HEIGHT_M = territorial.DEFAULT_HALF_HEIGHT_M

CANVAS_W = territorial.CANVAS_W
CANVAS_H = territorial.CANVAS_H
PRINT_SCALE = territorial.PRINT_SCALE

STREAM_ORDER_COLORS = {
    1: "#9bc5db",
    2: "#5692b4",
    3: "#1f5d7b",
}
STREAM_ORDER_WIDTHS = {
    1: 0.9,
    2: 1.7,
    3: 2.8,
}
STREAM_ORDER_HALO_WIDTHS = {
    1: 2.2,
    2: 3.4,
    3: 5.0,
}
COLLECTION_ORANGE = "#e2812f"
COLLECTION_ORANGE_DARK = "#b95a14"
COLLECTION_ORANGE_SOFT = "#f7b066"
FLOW_ARROW_COLOR = "#315567"
FLOW_ARROW_SIZE = 8
OFFICIAL_HYDRO_COLORS = {
    1: "#004f73",
    2: "#2d7fa6",
}
OFFICIAL_HYDRO_WIDTHS = {
    1: 15.0,
    2: 9.0,
}
OFFICIAL_HYDRO_HALO_WIDTHS = {
    1: 21.0,
    2: 13.0,
}
ACCUMULATION_TARGET_MULTIPLIER = 1.55
DEFAULT_STREAM_THRESHOLD_HA = 2.0
STREAM_THRESHOLD_OPTIONS_HA = (1.25, 1.5, 1.75, 2.0, 2.25, 2.5, 3.0, 4.0, 6.0)
COLLECTION_POINT_LIMIT = 16
COLLECTION_POINT_SPACING_M = 520.0
COLLECTION_EDGE_BUFFER_M = 180.0

CENTER_LAT = DEFAULT_CENTER_LAT
CENTER_LON = DEFAULT_CENTER_LON


def configure_territorial_module() -> None:
    territorial.CENTER_LAT = CENTER_LAT
    territorial.CENTER_LON = CENTER_LON
    territorial.CROP_HALF_WIDTH_M = HALF_WIDTH_M
    territorial.CROP_HALF_HEIGHT_M = HALF_HEIGHT_M
    territorial.OUTPUT_ASC = TERRAIN_ASC
    territorial.OUTPUT_HYDRO = HYDRO_GML
    territorial.OUTPUT_OSM = OSM_JSON
    territorial.OUTPUT_CADASTRE_ZIP = territorial.DEFAULT_OUTPUT_CADASTRE_ZIP


def load_base_features() -> list[dict[str, object]]:
    if OSM_JSON.exists():
        payload = json.loads(OSM_JSON.read_text(encoding="utf-8"))
        return territorial.parse_overpass_features(payload)
    return territorial.load_cropped_features()


def crop_bbox_utm() -> dict[str, float]:
    return territorial.crop_bbox_utm()


def load_official_hydro_lines(crop_bbox: dict[str, float]) -> list[list[tuple[float, float]]]:
    hydro_path = HYDRO_GML if HYDRO_GML.exists() else territorial.ensure_hydro_file()
    return valley.parse_hydro_gml(hydro_path, crop_bbox)


def line_length(points: list[tuple[float, float]]) -> float:
    if len(points) < 2:
        return 0.0
    total = 0.0
    for first, second in zip(points, points[1:]):
        total += math.hypot(second[0] - first[0], second[1] - first[1])
    return total


def compute_flow_routing(terrain: dict[str, object]) -> dict[str, object]:
    x = np.asarray(terrain["x"], dtype=float)
    y = np.asarray(terrain["y"], dtype=float)
    z = np.asarray(terrain["z"], dtype=float)
    cellsize = float(terrain.get("cellsize") or (x[1] - x[0]))
    nrows, ncols = z.shape
    valid = np.isfinite(z)

    receiver = np.full((nrows, ncols), -1, dtype=np.int64)
    steepest_slope = np.zeros((nrows, ncols), dtype=float)
    receiver_distance = np.zeros((nrows, ncols), dtype=float)
    flat_indices = np.arange(nrows * ncols, dtype=np.int64).reshape(nrows, ncols)

    directions = (
        (-1, -1, math.sqrt(2.0)),
        (-1, 0, 1.0),
        (-1, 1, math.sqrt(2.0)),
        (0, -1, 1.0),
        (0, 1, 1.0),
        (1, -1, math.sqrt(2.0)),
        (1, 0, 1.0),
        (1, 1, math.sqrt(2.0)),
    )

    for dy, dx, distance_factor in directions:
        src_rows = slice(max(0, -dy), min(nrows, nrows - dy))
        src_cols = slice(max(0, -dx), min(ncols, ncols - dx))
        nbr_rows = slice(max(0, dy), min(nrows, nrows + dy))
        nbr_cols = slice(max(0, dx), min(ncols, ncols + dx))

        src_z = z[src_rows, src_cols]
        nbr_z = z[nbr_rows, nbr_cols]
        valid_pair = valid[src_rows, src_cols] & valid[nbr_rows, nbr_cols]
        drop = src_z - nbr_z
        candidate_slope = np.divide(
            drop,
            cellsize * distance_factor,
            out=np.zeros_like(drop),
            where=valid_pair,
        )
        better = valid_pair & (drop > 0.0) & (candidate_slope > steepest_slope[src_rows, src_cols])
        if not np.any(better):
            continue

        src_receiver = receiver[src_rows, src_cols]
        src_steepest = steepest_slope[src_rows, src_cols]
        src_distance = receiver_distance[src_rows, src_cols]
        neighbor_indices = flat_indices[nbr_rows, nbr_cols]

        src_receiver[better] = neighbor_indices[better]
        src_steepest[better] = candidate_slope[better]
        src_distance[better] = cellsize * distance_factor

    flat_valid = valid.ravel()
    receiver_flat = receiver.ravel()
    accumulation = np.where(flat_valid, 1.0, 0.0)
    elevations = z.ravel()
    descending = np.flatnonzero(flat_valid)
    descending = descending[np.argsort(elevations[descending])[::-1]]

    for index in descending:
        downstream = receiver_flat[index]
        if downstream >= 0:
            accumulation[downstream] += accumulation[index]

    return {
        "x": x,
        "y": y,
        "z": z,
        "cellsize": cellsize,
        "shape": z.shape,
        "valid": valid,
        "receiver": receiver_flat,
        "accumulation": accumulation.reshape(z.shape),
        "slope": steepest_slope.reshape(z.shape),
        "distance": receiver_distance.reshape(z.shape),
    }


def hectares_to_cells(hectares: float, cellsize: float) -> int:
    return max(1, int(round((hectares * 10000.0) / (cellsize * cellsize))))


def build_stream_mask(routing: dict[str, object], min_area_cells: int) -> np.ndarray:
    return routing["accumulation"] >= float(min_area_cells)


def stream_edge_length_m(routing: dict[str, object], stream_mask: np.ndarray) -> float:
    receiver = routing["receiver"]
    distance = np.asarray(routing["distance"], dtype=float).ravel()
    mask_flat = stream_mask.ravel()
    edge_nodes = np.flatnonzero(mask_flat & (receiver >= 0))
    if edge_nodes.size == 0:
        return 0.0
    keep = mask_flat[receiver[edge_nodes]]
    if not np.any(keep):
        return 0.0
    return float(distance[edge_nodes[keep]].sum())


def choose_stream_threshold_cells(
    routing: dict[str, object],
    official_hydro_lines: list[list[tuple[float, float]]] | None = None,
) -> tuple[int, dict[str, float]]:
    cellsize = float(routing["cellsize"])
    if not official_hydro_lines:
        fallback_cells = hectares_to_cells(DEFAULT_STREAM_THRESHOLD_HA, cellsize)
        return fallback_cells, {
            "selected_hectares": DEFAULT_STREAM_THRESHOLD_HA,
            "official_length_m": 0.0,
            "derived_length_m": stream_edge_length_m(routing, build_stream_mask(routing, fallback_cells)),
        }

    official_length = sum(line_length(line) for line in official_hydro_lines)
    target_length = official_length * ACCUMULATION_TARGET_MULTIPLIER
    best_option: tuple[float, float, int] | None = None
    for hectares in STREAM_THRESHOLD_OPTIONS_HA:
        cells = hectares_to_cells(hectares, cellsize)
        derived_length = stream_edge_length_m(routing, build_stream_mask(routing, cells))
        score = abs(derived_length - target_length)
        option = (score, hectares, cells)
        if best_option is None or option < best_option:
            best_option = option

    assert best_option is not None
    _, selected_hectares, selected_cells = best_option
    selected_length = stream_edge_length_m(routing, build_stream_mask(routing, selected_cells))
    return selected_cells, {
        "selected_hectares": selected_hectares,
        "official_length_m": official_length,
        "derived_length_m": selected_length,
    }


def build_stream_receiver(receiver: np.ndarray, stream_mask: np.ndarray) -> np.ndarray:
    stream_receiver = np.full(receiver.shape, -1, dtype=np.int64)
    edge_nodes = np.flatnonzero(stream_mask & (receiver >= 0))
    if edge_nodes.size == 0:
        return stream_receiver
    downstream = receiver[edge_nodes]
    keep = stream_mask[downstream]
    stream_receiver[edge_nodes[keep]] = downstream[keep]
    return stream_receiver


def compute_stream_orders(stream_to_receiver: np.ndarray) -> np.ndarray:
    stream_to_receiver = np.asarray(stream_to_receiver, dtype=np.int64)
    active = stream_to_receiver >= 0
    active[stream_to_receiver[active]] = True
    orders = np.zeros(stream_to_receiver.shape[0], dtype=np.int64)
    if not np.any(active):
        return orders

    donor_counts = np.zeros(stream_to_receiver.shape[0], dtype=np.int64)
    np.add.at(donor_counts, stream_to_receiver[stream_to_receiver >= 0], 1)

    max_order = np.zeros(stream_to_receiver.shape[0], dtype=np.int64)
    max_count = np.zeros(stream_to_receiver.shape[0], dtype=np.int64)
    remaining = donor_counts.copy()
    queue = deque(int(index) for index in np.flatnonzero(active & (remaining == 0)))

    while queue:
        node = queue.popleft()
        if orders[node] == 0:
            if max_order[node] == 0:
                orders[node] = 1
            elif max_count[node] >= 2:
                orders[node] = max_order[node] + 1
            else:
                orders[node] = max_order[node]

        downstream = stream_to_receiver[node]
        if downstream < 0:
            continue
        order = orders[node]
        if order > max_order[downstream]:
            max_order[downstream] = order
            max_count[downstream] = 1
        elif order == max_order[downstream]:
            max_count[downstream] += 1
        remaining[downstream] -= 1
        if remaining[downstream] == 0:
            queue.append(int(downstream))

    return orders


def collapse_stream_orders(orders: np.ndarray, max_visible_order: int = 3) -> np.ndarray:
    collapsed = np.zeros_like(orders)
    positive = orders > 0
    collapsed[positive] = np.clip(orders[positive], 1, max_visible_order)
    return collapsed


def flat_index_to_point(index: int, x: np.ndarray, y: np.ndarray, ncols: int) -> tuple[float, float]:
    row, col = divmod(int(index), ncols)
    return float(x[col]), float(y[row])


def polyline_length(points: list[tuple[float, float]]) -> float:
    return line_length(points)


def interpolate_along_polyline(points: list[tuple[float, float]], target_distance: float) -> tuple[float, float]:
    if len(points) == 1:
        return points[0]
    traversed = 0.0
    for first, second in zip(points, points[1:]):
        segment_length = math.hypot(second[0] - first[0], second[1] - first[1])
        if segment_length == 0.0:
            continue
        if traversed + segment_length >= target_distance:
            t = (target_distance - traversed) / segment_length
            return (
                first[0] + (second[0] - first[0]) * t,
                first[1] + (second[1] - first[1]) * t,
            )
        traversed += segment_length
    return points[-1]


def extract_stream_lines(
    routing: dict[str, object],
    stream_receiver: np.ndarray,
    visible_orders: np.ndarray,
) -> dict[int, list[list[tuple[float, float]]]]:
    nrows, ncols = routing["shape"]
    x = routing["x"]
    y = routing["y"]
    donor_counts = np.zeros(stream_receiver.shape[0], dtype=np.int64)
    active_edges = stream_receiver >= 0
    if np.any(active_edges):
        np.add.at(donor_counts, stream_receiver[active_edges], 1)

    lines: dict[int, list[list[tuple[float, float]]]] = {1: [], 2: [], 3: []}
    edge_visited = np.zeros(stream_receiver.shape[0], dtype=bool)
    start_nodes = np.flatnonzero((stream_receiver >= 0) & (donor_counts != 1))

    def trace_from(start: int) -> None:
        order = int(max(1, visible_orders[start]))
        current = int(start)
        polyline = [flat_index_to_point(current, x, y, ncols)]
        while current >= 0 and stream_receiver[current] >= 0 and not edge_visited[current]:
            edge_visited[current] = True
            downstream = int(stream_receiver[current])
            polyline.append(flat_index_to_point(downstream, x, y, ncols))
            if donor_counts[downstream] != 1 or visible_orders[downstream] != order:
                break
            current = downstream
        if len(polyline) >= 2:
            lines[order].append(polyline)

    for start in start_nodes:
        trace_from(int(start))

    for leftover in np.flatnonzero((stream_receiver >= 0) & (~edge_visited)):
        trace_from(int(leftover))

    return lines


def build_arrow_lines(stream_lines: dict[int, list[list[tuple[float, float]]]]) -> dict[int, list[list[tuple[float, float]]]]:
    arrow_lines: dict[int, list[list[tuple[float, float]]]] = {1: [], 2: [], 3: []}
    for order, polylines in stream_lines.items():
        spacing = {1: 1200.0, 2: 900.0, 3: 700.0}[order]
        arrow_length = {1: 110.0, 2: 145.0, 3: 180.0}[order]
        for polyline in polylines:
            total_length = polyline_length(polyline)
            if total_length < arrow_length * 1.6:
                continue
            positions = np.arange(total_length * 0.55, total_length, spacing)
            if positions.size == 0:
                positions = np.array([total_length * 0.6])
            for position in positions:
                start = interpolate_along_polyline(polyline, max(0.0, float(position) - arrow_length * 0.55))
                end = interpolate_along_polyline(polyline, min(total_length, float(position) + arrow_length * 0.45))
                if math.hypot(end[0] - start[0], end[1] - start[1]) >= arrow_length * 0.45:
                    arrow_lines[order].append([start, end])
    return arrow_lines


def candidate_score(candidate: dict[str, object]) -> float:
    accumulation = float(candidate.get("accumulation") or 0.0)
    order = float(candidate.get("order") or 1.0)
    confluence_count = float(candidate.get("confluence_count") or 0.0)
    slope = max(float(candidate.get("slope") or 0.0), 0.0)
    return accumulation * (1.0 + 0.22 * (order - 1.0)) * (1.0 + 0.38 * confluence_count) - slope * 18.0


def select_collection_points(
    points: list[dict[str, object]],
    limit: int = COLLECTION_POINT_LIMIT,
    min_spacing_m: float = COLLECTION_POINT_SPACING_M,
) -> list[dict[str, object]]:
    ranked = sorted(points, key=candidate_score, reverse=True)
    selected: list[dict[str, object]] = []
    for point in ranked:
        px, py = point["point"]
        if any(math.hypot(px - sx, py - sy) < min_spacing_m for sx, sy in (item["point"] for item in selected)):
            continue
        enriched = dict(point)
        enriched["score"] = candidate_score(point)
        selected.append(enriched)
        if len(selected) >= limit:
            break
    return selected


def build_collection_candidates(
    routing: dict[str, object],
    stream_receiver: np.ndarray,
    visible_orders: np.ndarray,
    min_area_cells: int,
    crop_bbox: dict[str, float],
) -> list[dict[str, object]]:
    receiver = routing["receiver"]
    accumulation = np.asarray(routing["accumulation"], dtype=float).ravel()
    slope = np.asarray(routing["slope"], dtype=float).ravel()
    x = np.asarray(routing["x"], dtype=float)
    y = np.asarray(routing["y"], dtype=float)
    _, ncols = routing["shape"]

    donor_counts = np.zeros(stream_receiver.shape[0], dtype=np.int64)
    active_edges = stream_receiver >= 0
    if np.any(active_edges):
        np.add.at(donor_counts, stream_receiver[active_edges], 1)

    active_nodes = np.flatnonzero(visible_orders >= 2)
    if active_nodes.size == 0:
        return []
    floor = max(float(min_area_cells) * 2.4, float(np.percentile(accumulation[active_nodes], 72)))

    candidates: list[dict[str, object]] = []
    for index in active_nodes:
        point = flat_index_to_point(int(index), x, y, ncols)
        if (
            point[0] <= crop_bbox["minx"] + COLLECTION_EDGE_BUFFER_M
            or point[0] >= crop_bbox["maxx"] - COLLECTION_EDGE_BUFFER_M
            or point[1] <= crop_bbox["miny"] + COLLECTION_EDGE_BUFFER_M
            or point[1] >= crop_bbox["maxy"] - COLLECTION_EDGE_BUFFER_M
        ):
            continue
        if accumulation[index] < floor:
            continue
        confluence_count = int(donor_counts[index])
        if confluence_count == 0 and visible_orders[index] < 3:
            continue
        candidates.append(
            {
                "point": point,
                "accumulation": float(accumulation[index]),
                "order": int(visible_orders[index]),
                "slope": float(slope[index]),
                "confluence_count": confluence_count,
                "receiver": int(receiver[index]),
            }
        )
    return candidates


def build_runoff_network(
    terrain: dict[str, object],
    crop_bbox: dict[str, float],
    official_hydro_lines: list[list[tuple[float, float]]] | None = None,
) -> dict[str, object]:
    routing = compute_flow_routing(terrain)
    min_area_cells, calibration = choose_stream_threshold_cells(routing, official_hydro_lines)
    stream_mask = build_stream_mask(routing, min_area_cells).ravel()
    stream_receiver = build_stream_receiver(routing["receiver"], stream_mask)
    raw_orders = compute_stream_orders(stream_receiver)
    visible_orders = collapse_stream_orders(raw_orders)
    stream_lines = extract_stream_lines(routing, stream_receiver, visible_orders)
    arrow_lines = build_arrow_lines(stream_lines)
    candidates = build_collection_candidates(routing, stream_receiver, visible_orders, min_area_cells, crop_bbox)
    selected_points = select_collection_points(candidates)
    return {
        "routing": routing,
        "stream_mask": stream_mask.reshape(routing["shape"]),
        "stream_receiver": stream_receiver,
        "raw_orders": raw_orders,
        "visible_orders": visible_orders,
        "stream_lines": stream_lines,
        "arrow_lines": arrow_lines,
        "collection_points": selected_points,
        "min_area_cells": min_area_cells,
        "calibration": calibration,
    }


def polyline_svg(points: list[tuple[float, float]], crop_bbox: dict[str, float], frame: tuple[float, float, float, float], attrs: str) -> str:
    mapped = " ".join(
        f"{px},{py}"
        for px, py in (territorial.project_to_frame(point, crop_bbox, frame) for point in points)
    )
    return f'<polyline points="{mapped}" {attrs} />'


def render_stream_lines(
    stream_lines: dict[int, list[list[tuple[float, float]]]],
    crop_bbox: dict[str, float],
    frame: tuple[float, float, float, float],
) -> str:
    parts = ['<g id="stream-lines">']
    for order in (1, 2, 3):
        halo_attrs = (
            f'fill="none" stroke="#ffffff" stroke-opacity="0.78" stroke-width="{STREAM_ORDER_HALO_WIDTHS[order]}" '
            'stroke-linecap="round" stroke-linejoin="round"'
        )
        line_attrs = (
            f'fill="none" stroke="{STREAM_ORDER_COLORS[order]}" stroke-width="{STREAM_ORDER_WIDTHS[order]}" '
            'stroke-linecap="round" stroke-linejoin="round"'
        )
        halo_svg = "".join(polyline_svg(line, crop_bbox, frame, halo_attrs) for line in stream_lines[order])
        line_svg = "".join(polyline_svg(line, crop_bbox, frame, line_attrs) for line in stream_lines[order])
        parts.append(f'<g id="stream-order-{order}-halo">{halo_svg}</g>')
        parts.append(f'<g id="stream-order-{order}">{line_svg}</g>')
    parts.append("</g>")
    return "".join(parts)


def render_arrow_lines(
    arrow_lines: dict[int, list[list[tuple[float, float]]]],
    crop_bbox: dict[str, float],
    frame: tuple[float, float, float, float],
) -> str:
    parts = ['<g id="flow-direction-arrows">']
    for order in (1, 2, 3):
        opacity = {1: 0.22, 2: 0.32, 3: 0.44}[order]
        attrs = (
            f'fill="none" stroke="{FLOW_ARROW_COLOR}" stroke-opacity="{opacity}" stroke-width="{1.0 + order * 0.12:.2f}" '
            'stroke-linecap="round" marker-end="url(#flow-arrow)"'
        )
        parts.append("".join(polyline_svg(line, crop_bbox, frame, attrs) for line in arrow_lines.get(order, [])))
    parts.append("</g>")
    return "".join(parts)


def render_collection_points(
    collection_points: list[dict[str, object]],
    crop_bbox: dict[str, float],
    frame: tuple[float, float, float, float],
) -> str:
    parts = ['<g id="collection-points">']
    if not collection_points:
        parts.append("</g>")
        return "".join(parts)

    max_acc = max(float(point["accumulation"]) for point in collection_points)
    for point in collection_points:
        px, py = territorial.project_to_frame(point["point"], crop_bbox, frame)
        scale = math.sqrt(float(point["accumulation"]) / max_acc) if max_acc else 1.0
        radius = 16.0 + scale * 22.0
        core = 7.0 + scale * 8.0
        parts.append(
            f'<circle cx="{px}" cy="{py}" r="{radius:.2f}" fill="{COLLECTION_ORANGE_SOFT}" fill-opacity="0.22" stroke="none" />'
        )
        parts.append(
            f'<circle cx="{px}" cy="{py}" r="{core + 4.0:.2f}" fill="#ffffff" fill-opacity="0.88" stroke="none" />'
        )
        parts.append(
            f'<circle cx="{px}" cy="{py}" r="{core:.2f}" fill="{COLLECTION_ORANGE}" stroke="{COLLECTION_ORANGE_DARK}" stroke-width="2.4" />'
        )
    parts.append("</g>")
    return "".join(parts)


def official_hydro_score(feature: dict[str, object]) -> float:
    coords = feature.get("coords") or []
    if len(coords) < 2:
        return 0.0
    length = territorial.hydro_length_meters(coords)
    lower = feature.get("width_lower_m")
    upper = feature.get("width_upper_m")
    width_m = (lower + upper) * 0.5 if lower is not None and upper is not None else 0.0
    name_bonus = 1800.0 if feature.get("name") else 0.0
    return length + width_m * 420.0 + name_bonus


def classify_official_hydro(official_hydro: list[dict[str, object]]) -> list[tuple[dict[str, object], int]]:
    drawable = [feature for feature in official_hydro if len(feature.get("coords") or []) >= 2]
    if not drawable:
        return []
    primary = max(range(len(drawable)), key=lambda index: official_hydro_score(drawable[index]))
    return [(feature, 1 if index == primary else 2) for index, feature in enumerate(drawable)]


def render_official_hydro(
    official_hydro: list[dict[str, object]],
    crop_bbox: dict[str, float],
    frame: tuple[float, float, float, float],
) -> str:
    if not official_hydro:
        return '<g id="official-hydro"><g id="official-hydro-order-1"></g><g id="official-hydro-order-2"></g></g>'

    grouped_halos: dict[int, list[str]] = {1: [], 2: []}
    grouped_lines: dict[int, list[str]] = {1: [], 2: []}
    for feature, order in classify_official_hydro(official_hydro):
        coords = feature.get("coords") or []
        projected = " ".join(
            f"{px},{py}"
            for px, py in (
                territorial.project_to_frame(territorial.TRANSFORM_4258_TO_UTM.transform(lon, lat), crop_bbox, frame)
                for lon, lat in coords
            )
        )
        dash_attr = ""
        grouped_halos[order].append(
            f'<polyline points="{projected}" fill="none" stroke="#ffffff" stroke-opacity="0.78" '
            f'stroke-width="{OFFICIAL_HYDRO_HALO_WIDTHS[order]}" stroke-linecap="round" stroke-linejoin="round"{dash_attr} />'
        )
        grouped_lines[order].append(
            f'<polyline points="{projected}" fill="none" stroke="{OFFICIAL_HYDRO_COLORS[order]}" stroke-opacity="0.98" '
            f'stroke-width="{OFFICIAL_HYDRO_WIDTHS[order]}" stroke-linecap="round" stroke-linejoin="round"{dash_attr} />'
        )

    parts = ['<g id="official-hydro">']
    for order in (2, 1):
        parts.append(f'<g id="official-hydro-order-{order}-halo">{"".join(grouped_halos[order])}</g>')
        parts.append(f'<g id="official-hydro-order-{order}">{"".join(grouped_lines[order])}</g>')
    parts.append("</g>")
    return "".join(parts)


def render_legend(x: float, y: float, threshold_hectares: float) -> str:
    return f"""
  <g id="legend">
    <rect x="{x}" y="{y}" width="1960" height="1250" fill="#ffffff" fill-opacity="0.95" stroke="#111111" stroke-width="4" />
    <text class="legend-title" x="{x + 62}" y="{y + 78}">Runoff Logic</text>
    <text class="legend-note" x="{x + 62}" y="{y + 122}">official hydrography + 5 m DEM flow routing</text>

    <line x1="{x + 62}" y1="{y + 184}" x2="{x + 182}" y2="{y + 184}" stroke="{OFFICIAL_HYDRO_COLORS[1]}" stroke-width="{OFFICIAL_HYDRO_WIDTHS[1]}" stroke-linecap="round" />
    <text class="legend-item" x="{x + 224}" y="{y + 196}">Official 1st-order watercourses</text>

    <line x1="{x + 62}" y1="{y + 252}" x2="{x + 182}" y2="{y + 252}" stroke="{OFFICIAL_HYDRO_COLORS[2]}" stroke-width="{OFFICIAL_HYDRO_WIDTHS[2]}" stroke-linecap="round" />
    <text class="legend-item" x="{x + 224}" y="{y + 264}">Official 2nd-order watercourses</text>

    <text class="legend-note" x="{x + 62}" y="{y + 372}">DEM-derived possible runoff</text>

    <line x1="{x + 62}" y1="{y + 426}" x2="{x + 182}" y2="{y + 426}" stroke="{STREAM_ORDER_COLORS[1]}" stroke-width="{STREAM_ORDER_WIDTHS[1]}" stroke-linecap="round" />
    <text class="legend-item" x="{x + 224}" y="{y + 438}">1st-order ephemeral tributaries</text>

    <line x1="{x + 62}" y1="{y + 502}" x2="{x + 182}" y2="{y + 502}" stroke="{STREAM_ORDER_COLORS[2]}" stroke-width="{STREAM_ORDER_WIDTHS[2]}" stroke-linecap="round" />
    <text class="legend-item" x="{x + 224}" y="{y + 514}">2nd-order collectors</text>

    <line x1="{x + 62}" y1="{y + 590}" x2="{x + 182}" y2="{y + 590}" stroke="{STREAM_ORDER_COLORS[3]}" stroke-width="{STREAM_ORDER_WIDTHS[3]}" stroke-linecap="round" />
    <text class="legend-item" x="{x + 224}" y="{y + 602}">3rd-order trunks / valley drains</text>

    <line x1="{x + 62}" y1="{y + 686}" x2="{x + 160}" y2="{y + 686}" stroke="{FLOW_ARROW_COLOR}" stroke-width="1.45" marker-end="url(#flow-arrow)" />
    <text class="legend-item" x="{x + 224}" y="{y + 698}">flow direction</text>

    <circle cx="{x + 122}" cy="{y + 798}" r="24" fill="{COLLECTION_ORANGE_SOFT}" fill-opacity="0.22" stroke="none" />
    <circle cx="{x + 122}" cy="{y + 798}" r="13" fill="{COLLECTION_ORANGE}" stroke="{COLLECTION_ORANGE_DARK}" stroke-width="2.2" />
    <text class="legend-item" x="{x + 224}" y="{y + 810}">Natural SUDS collection points</text>

    <text class="legend-note" x="{x + 62}" y="{y + 910}">threshold calibrated near {threshold_hectares:.1f} ha of upstream catchment</text>
    <text class="legend-note" x="{x + 62}" y="{y + 952}">orange points mark high accumulation, low-slope</text>
    <text class="legend-note" x="{x + 62}" y="{y + 990}">confluences suited to detention ponds or wetlands</text>

    <text class="legend-note" x="{x + 62}" y="{y + 1106}">The argument of the map is not where water is drawn now,</text>
    <text class="legend-note" x="{x + 62}" y="{y + 1144}">but where terrain repeatedly tells water to gather.</text>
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
    stream_lines: dict[int, list[list[tuple[float, float]]]],
    arrow_lines: dict[int, list[list[tuple[float, float]]]],
    official_hydro: list[dict[str, object]],
    collection_points: list[dict[str, object]],
    threshold_hectares: float = DEFAULT_STREAM_THRESHOLD_HA,
    calibration: dict[str, float] | None = None,
) -> str:
    crop_w = crop_bbox["maxx"] - crop_bbox["minx"]
    crop_h = crop_bbox["maxy"] - crop_bbox["miny"]
    map_w = round(crop_w * 1000.0 / PRINT_SCALE * 10.0)
    map_h = round(crop_h * 1000.0 / PRINT_SCALE * 10.0)
    frame = (round((CANVAS_W - map_w) / 2), 1580, map_w, map_h)

    minor_contours, major_contours = territorial.contour_svg_groups(terrain, crop_bbox, frame)
    roads = territorial.render_roads(features, crop_bbox, frame)
    buildings = territorial.render_buildings(building_features, crop_bbox, frame) if building_features else ""
    official_hydro_svg = render_official_hydro(official_hydro, crop_bbox, frame)

    stream_svg = render_stream_lines(stream_lines, crop_bbox, frame)
    arrows_svg = render_arrow_lines(arrow_lines, crop_bbox, frame)
    points_svg = render_collection_points(collection_points, crop_bbox, frame)

    legend_x = frame[0] + frame[2] - 2010
    legend_y = frame[1] + frame[3] - 1135
    footer_y = frame[1] + frame[3] + 620
    meta_x = frame[0]
    calibration = calibration or {}
    official_length_km = calibration.get("official_length_m", 0.0) / 1000.0
    derived_length_km = calibration.get("derived_length_m", 0.0) / 1000.0

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="1189mm" height="841mm" viewBox="0 0 {CANVAS_W} {CANVAS_H}" role="img" aria-labelledby="title desc">
  <title id="title">Nuevo Baztan runoff and flow accumulation</title>
  <desc id="desc">Standalone territorial board showing official existing watercourses, DEM-derived arroyo hierarchy, flow direction, and high accumulation collection points for SUDS placement in Nuevo Baztan.</desc>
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
    <marker id="flow-arrow" viewBox="0 0 10 10" refX="8.2" refY="5" markerWidth="{FLOW_ARROW_SIZE}" markerHeight="{FLOW_ARROW_SIZE}" orient="auto">
      <path d="M0,0 L10,5 L0,10 z" fill="{FLOW_ARROW_COLOR}" />
    </marker>
  </defs>
  <rect class="paper" width="{CANVAS_W}" height="{CANVAS_H}" />
  <text class="title" x="{meta_x}" y="640">NUEVO BAZTAN</text>
  <text class="subtitle" x="{meta_x + 10}" y="760">RUNOFF &amp; FLOW ACCUMULATION</text>
  <text class="note" x="{meta_x + 10}" y="840">same territorial extent as the reference analysis / center {CENTER_LAT:.6f}, {CENTER_LON:.6f}</text>
  <text class="note" x="{meta_x + 10}" y="890">official watercourses + terrain-derived arroyos + natural retention points for wetlands / detention ponds</text>
  <rect x="{frame[0]}" y="{frame[1]}" width="{frame[2]}" height="{frame[3]}" fill="#ffffff" />
  <g clip-path="url(#map-clip)">
    <g id="contours-minor" stroke="#111111" stroke-opacity="0.08" stroke-width="0.38">{minor_contours}</g>
    <g id="contours-major" stroke="#111111" stroke-opacity="0.15" stroke-width="0.66">{major_contours}</g>
    <g id="roads" opacity="0.26">{roads}</g>
    <g id="buildings" opacity="1">{buildings}</g>
    {official_hydro_svg}
    {stream_svg}
    {arrows_svg}
    {points_svg}
    {render_legend(legend_x, legend_y, threshold_hectares)}
  </g>
  {territorial.render_scale_bar(meta_x, footer_y)}
  {territorial.render_north_arrow(meta_x + 1520, footer_y + 10)}
  <text class="note" x="{frame[0] + frame[2] - 3040}" y="{footer_y - 40}">Sources: OSM roads / buildings, IGN MDT05 terrain, official hydrography watercourse file.</text>
  <text class="note" x="{frame[0] + frame[2] - 3040}" y="{footer_y + 10}">Extent: {int(crop_w)} m x {int(crop_h)} m / derived network threshold: {threshold_hectares:.1f} ha</text>
  <text class="note" x="{frame[0] + frame[2] - 3040}" y="{footer_y + 60}">Official hydro length: {official_length_km:.1f} km / DEM-derived arroyo length: {derived_length_km:.1f} km</text>
  {render_map_border(frame)}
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

    configure_territorial_module()

    features = load_base_features()
    building_features = territorial.load_building_features(features)
    terrain_path = TERRAIN_ASC if TERRAIN_ASC.exists() else territorial.ensure_terrain_file()
    terrain = territorial.parse_asc(terrain_path)
    crop_bbox = crop_bbox_utm()
    official_hydro_lines = load_official_hydro_lines(crop_bbox)
    runoff = build_runoff_network(terrain, crop_bbox, official_hydro_lines)

    svg = generate_svg(
        features=features,
        terrain=terrain,
        building_features=building_features,
        crop_bbox=crop_bbox,
        stream_lines=runoff["stream_lines"],
        arrow_lines=runoff["arrow_lines"],
        official_hydro=territorial.parse_hydro_gml(HYDRO_GML if HYDRO_GML.exists() else territorial.ensure_hydro_file()),
        collection_points=runoff["collection_points"],
        threshold_hectares=runoff["calibration"]["selected_hectares"],
        calibration=runoff["calibration"],
    )
    args.output_svg.write_text(svg, encoding="utf-8")

    threshold_ha = runoff["calibration"]["selected_hectares"]
    official_length_km = runoff["calibration"]["official_length_m"] / 1000.0
    derived_length_km = runoff["calibration"]["derived_length_m"] / 1000.0
    print(f"Wrote {args.output_svg}")
    print(f"Threshold: {threshold_ha:.1f} ha")
    print(f"Official hydro length: {official_length_km:.1f} km")
    print(f"DEM-derived arroyo length: {derived_length_km:.1f} km")
    print(f"Collection points: {len(runoff['collection_points'])}")


if __name__ == "__main__":
    main()
