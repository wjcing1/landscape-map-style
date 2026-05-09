# Instructions for AI Assistants

This repository teaches you how to draw analytical landscape maps in a specific visual style. You are reading this because a user has asked you to produce one of these maps — likely with a request shaped like:

> *"Draw me a {map type} of {place / lat,lon} at {scale or extent}."*

This document tells you exactly what to do.

---

## What this repo is

A reference corpus of:

- **`STYLE.md`** — the visual identity (canvas, layout, typography, color, line weights). Read it first.
- **`METHODOLOGY.md`** — the design process (single claim per map, three-layer composition, design → plan → implement → verify workflow). Read it second.
- **`docs/plans/*-design.md`** and **`docs/plans/*.md`** — 30+ worked examples of design notes and implementation plans for the Nuevo Baztan study area.
- **`scripts/generate_*.py`** — Python implementations of those plans. Treat as reference code, not as templates to copy verbatim — they hard-code Spain-specific data sources and Nuevo Baztan coordinates.
- **`docs/research/*`** — examples of how official data-source inventories are documented.

The visual language is global; only the data sources are location-specific. Your job is to apply the visual language to the user's location using whatever data sources you can find for that region.

---

## Your workflow when given a request

Follow this in order. Do not skip steps.

### Step 1 — Read the two foundation docs

Read `STYLE.md` and `METHODOLOGY.md` end to end. They are short and assume nothing. Everything below builds on them.

### Step 2 — Restate the request as a single analytical claim

Before searching anything, write down — for the user to see — your one-sentence claim. Examples:

> "Where in this terrain does ephemeral runoff concentrate, and where could small interventions hold it?"
>
> "Which farmland and forest classes share the upper plateau, and how does the settlement edge sit against them?"

If you can't write the claim, ask the user one clarifying question. Do not start drawing.

### Step 3 — Find a precedent in this repo

Pick the existing design note that most resembles the requested map type. Examples of mappings:

| user asks for… | precedent design note |
|---|---|
| runoff / flow / drainage / SUDS | `docs/plans/2026-04-23-nuevo-baztan-runoff-accumulation-design.md` |
| slope / steepness / terrain | (no design.md — read `scripts/generate_nuevo_baztan_slope.py`) |
| permeability / hydrogeology / soil | `docs/plans/2026-04-02-nuevo-baztan-lithology-sections-design.md` + slope-permeability-overlay script |
| catchment / sub-basin | `scripts/generate_nuevo_baztan_catchments.py` |
| land use / agriculture / crops | `scripts/generate_nuevo_baztan_agriculture.py` |
| land use + tourism / POIs | `scripts/generate_nuevo_baztan_landuse_tourism.py` |
| historical change / before-after | `docs/plans/2026-03-27-nuevo-baztan-river-change-design.md` |
| section / cross-section | `docs/plans/2026-03-27-nuevo-baztan-landscape-sections-design.md` |
| black-and-white context | `docs/plans/2026-03-27-nuevo-baztan-blackwhite-context-design.md` |

Read both the `*-design.md` (intent) and the `*.md` (plan) where they exist, plus the script.

### Step 4 — Identify data sources for the user's location

The Nuevo Baztan precedents pull from Spanish official services (IGN, IGME, SIOSE-AR, Catastro). For a different country/region, find equivalents. Default priority list:

1. **National / regional mapping agency** for terrain DEM and orthophoto (e.g. USGS in the US, Ordnance Survey in the UK, GSI in Japan, the Resource & Environmental Science DC in China). Look for WMS/WCS/WFS endpoints.
2. **National geological survey** for lithology / soil / hydrogeology (USGS, BGS, BRGM, …).
3. **National statistics or environmental agency** for land use / land cover (CORINE in EU, NLCD in US, ESA WorldCover globally as fallback).
4. **OpenStreetMap** for buildings, roads, watercourses, POIs — works everywhere.
5. **Catastral / parcel registry** for property boundaries when relevant.
6. **SRTM / Copernicus DEM 30 m** as the global DEM fallback (≥ 5 m resolution preferred when a national service offers it).

Tell the user which sources you picked and why **before** writing code. Cache every download under `out/{descriptive-name}.{ext}` with a one-line comment recording URL, layer, CRS, and date.

### Step 5 — Write a new design note

Create `docs/plans/{today}-{place-slug}-{subject-slug}-design.md` following the template in `METHODOLOGY.md` §5.1. It must contain:

- the one-sentence claim from Step 2
- the data-source list from Step 4
- the analytical chain (data → transform → encoding → composition)
- the layer-by-layer description (base / thematic / accent)
- the sheet layout (referencing `STYLE.md`)

Length target: 80–150 lines. Do not write code in this file.

### Step 6 — Write an implementation plan

Create `docs/plans/{today}-{place-slug}-{subject-slug}.md`. Break the work into 3–5 TDD slices as described in `METHODOLOGY.md` §5.2. Each slice has: failing test → run → minimal implementation → passing test.

### Step 7 — Implement

Write `scripts/generate_{place-slug}_{subject-slug}.py`. Reuse the existing modules where possible:

```python
import generate_nuevo_baztan_territorial_analysis as territorial   # canvas, CRS, contours
import generate_nuevo_baztan_runoff_accumulation as runoff         # D8 routing, flow accumulation
import generate_nuevo_baztan_slope as slope                        # slope grid + grayscale ramp
import generate_nuevo_baztan_landscape_sections as sections        # lithology helpers
import generate_nuevo_baztan_agriculture as agriculture            # landuse classification helpers
```

These modules are named after Nuevo Baztan but the math inside them is location-agnostic; you set `CENTER_LAT`, `CENTER_LON`, `CROP_HALF_WIDTH_M`, `CROP_HALF_HEIGHT_M` at runtime. Read the script you're inheriting from to find the exact configuration entry points.

Domain-specific lookup tables (e.g. lithology unit → permeability class) go in `data/{slug}.csv`, **not** as Python dicts. See `METHODOLOGY.md` §4.

### Step 8 — Render at three zooms and verify

Render the produced SVG to PNG at:

- full sheet (~1500 px wide)
- map frame only (~3000 px wide)
- one detail crop at native resolution

Save to `out/{subject-slug}-preview/`. Open them. Run the verification checklist in `METHODOLOGY.md` §7. If anything fails, fix at the appropriate stage.

### Step 9 — Show the user

Show the user **the PNG previews**, not the SVG numbers. Mention:

- the one-sentence claim
- the data sources you used (with links)
- any design judgements you made that aren't derivable from data (so they can correct you)
- the file paths of the new design note, plan, script, and preview

---

## What you must not do

- **Do not** skip the design note. "Just write the script directly" produces unmaintainable code that the user (or the next AI) cannot adapt.
- **Do not** invent visual marks. Every line and fill must come from data.
- **Do not** mix more than one thematic hue family on a single map. (Cool slope ramp + warm permeability hatch = ✗.)
- **Do not** copy the Nuevo Baztan SVG dimensions, scale, or naming verbatim if the user's request implies a different format.
- **Do not** put domain lookup tables (taxonomy → display class) inline in the Python script.
- **Do not** declare done without rendering and inspecting the PNG previews.

---

## When the request is ambiguous

If the user specifies the place but not the map type, ask: *"What's the analytical claim you want this map to make?"*

If the user specifies the type but the location is too small or too large for that type's natural scale (e.g. a building footprint for a territorial slope analysis), say so and propose a sensible extent before drawing.

If the user wants a map type that has no precedent in `docs/plans/`, write a new design note from first principles using `METHODOLOGY.md` and ask the user to review it before implementation.
