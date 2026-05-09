# Landscape Map Style

A style guide and reference corpus for drawing analytical landscape maps in a single visual language. The repo is meant to be **read by AI assistants** that have been asked to produce a map in this style — but humans are welcome.

If a user asks an AI:

> "Draw me a runoff / slope / agriculture / catchment analysis map for {place}, A1 at 1:2500."

the AI should clone this repo, read three documents, and start.

---

## What's here

| | |
|---|---|
| [`STYLE.md`](STYLE.md) | The visual identity. A1 canvas, layout zones, typography, color philosophy, line-weight hierarchy. Country-agnostic. |
| [`METHODOLOGY.md`](METHODOLOGY.md) | The design process. One claim per map, three-layer composition (quiet base / thematic body / single accent), data → drawing pipeline, design → plan → implement → verify workflow. |
| [`AGENTS.md`](AGENTS.md) | The 9-step contract for an AI receiving a map request. **Read this first if you are an AI.** |
| [`examples/`](examples/) | Two worked examples — see below. |
| [`scripts/`](scripts/) | The Python implementations behind the examples (with two shared infrastructure modules). |

---

## Reading order

**For a new AI given a request to draw a map:** `AGENTS.md` → `STYLE.md` → `METHODOLOGY.md` → the closest example in `examples/`.

**For a human curious what these maps look like:** `examples/runoff-accumulation/output.png` and `examples/slope/output.png`. Then `STYLE.md` to see the rules; `METHODOLOGY.md` to see how a map is thought into existence.

---

## The two examples

Both examples are real outputs from a Nuevo Baztan, Spain study area at center 40.362702°N, 3.237520°W. The data sources are Spanish official services (IGN MDT for terrain, OSM for roads/buildings, IGN INSPIRE for hydro). The visual language and methodology are not Spain-specific; you would apply them to any other place by swapping the data sources.

### `examples/runoff-accumulation/` — the complete workflow

Shows what the design → plan → implement → verify loop produces:

- [`design.md`](examples/runoff-accumulation/design.md) — the design intent: claim, scope, graphic direction, analytical logic.
- [`plan.md`](examples/runoff-accumulation/plan.md) — the TDD implementation plan: 3 task slices with failing test → minimal impl → passing test.
- [`output.svg`](examples/runoff-accumulation/output.svg) — the produced A1 SVG.
- [`output.png`](examples/runoff-accumulation/output.png) — preview render.

The script that produces it: [`scripts/generate_nuevo_baztan_runoff_accumulation.py`](scripts/generate_nuevo_baztan_runoff_accumulation.py).

This is the **canonical example**. New maps should follow this shape.

### `examples/slope/` — what an incomplete workflow looks like

Intentionally **missing** `design.md` and `plan.md`. The script and the output exist; the design intent does not.

- [`output.svg`](examples/slope/output.svg)
- [`output.png`](examples/slope/output.png)

The script: [`scripts/generate_nuevo_baztan_slope.py`](scripts/generate_nuevo_baztan_slope.py).

Why this is here: it shows the failure mode the methodology is trying to prevent. A new AI looking at this map cannot tell *why* the slope range is `7°–30°`, why the ramp is cool gray rather than red, or why the legend says what it says. Those decisions are stuck inside the script. **Always write `design.md` first.** When you don't, your future self pays for it.

---

## Scripts

Four Python files in `scripts/`. Two are example map generators; two are shared infrastructure they import.

| file | role |
|---|---|
| `generate_nuevo_baztan_territorial_analysis.py` | **Foundation.** CRS transforms, A1 canvas constants, terrain ASC loader, OSM cache loader, contour extraction, crop-bbox helpers. Both examples import this. |
| `generate_nuevo_baztan_valley_ecology.py` | **Foundation.** Hydro/landform helpers used by `runoff_accumulation`. |
| `generate_nuevo_baztan_runoff_accumulation.py` | **Example 1.** D8 flow routing, accumulation, stream-order classification, candidate-point selection. |
| `generate_nuevo_baztan_slope.py` | **Example 2.** Slope grid from DEM, grayscale ramp PNG embedded in SVG. |

The names retain the `nuevo_baztan` prefix because the corpus is keyed to that study area. When a new AI writes its own map for a different location, it should name its script after that place — `generate_{place_slug}_{subject_slug}.py`.

### Running

The example scripts each accept `--center-lat`, `--center-lon`, `--half-width-m`, `--half-height-m`. Re-running with different coordinates over the same Spanish region works in principle; outside Spain, the embedded data-source URLs no longer apply and the AI should swap them per `AGENTS.md` Step 4.

Dependencies (Python 3.10+):

```
numpy
requests
shapely
contourpy
pyproj
pillow
pyshp
```

---

## License

The visual language, methodology, and AI workflow documents (`STYLE.md`, `METHODOLOGY.md`, `AGENTS.md`, this `README.md`) are released under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

The Python scripts are released under [MIT](https://opensource.org/licenses/MIT).

The example SVG/PNG outputs depict the Nuevo Baztan study area in Comunidad de Madrid, Spain, derived from data published by IGN/CNIG, IGME, and OpenStreetMap contributors under their respective licenses (most CC BY 4.0 or ODbL).
