# Methodology

How to think a map into existence. This document is the complement to `STYLE.md`: style is what the map looks like, methodology is how you get there.

The 30+ design notes in `docs/plans/*-design.md` and the Python scripts in `scripts/generate_*.py` are worked examples of every principle below. Treat them as the case-study library.

---

## 1. The single-claim premise

> **Each map makes exactly one analytical claim. The map is the evidence for that claim.**

Before any drawing, write the claim as one sentence. Examples from the existing boards:

- *Runoff & flow accumulation*: "The terrain itself indicates where ephemeral arroyos assemble and where small reservoirs can be placed as natural SUDS infrastructure."
- *Slope*: "The eastern valley is steep and unstable; the western plateau is flat and developed."
- *Permeability over slope*: "Water-collecting hatched zones overlap precisely with the steepest, most fragile slope class."
- *Catchment analysis*: "The upper villages drain into 4 distinct sub-basins that converge into one main valley."

If you cannot state the claim in one sentence, you do not yet know what the map is for. Don't open the editor.

The claim becomes the subtitle on the sheet (in UPPERCASE) and the first line of the design note.

---

## 2. The three-layer composition

Every map is built from three layers, in this order:

```
┌─────────────────────────────────────────────────┐
│  3. ACCENT (optional, one family, sparse)       │  ← "where to act"
├─────────────────────────────────────────────────┤
│  2. THEMATIC BODY (one family, dominant)        │  ← the claim
├─────────────────────────────────────────────────┤
│  1. QUIET BASE (settlement, roads, contours)    │  ← context only
└─────────────────────────────────────────────────┘
```

### 1. Quiet base

The base is what tells the reader "this is somewhere real." It always includes:

- **Terrain skeleton**: contours at 5–10 m minor / 25–50 m major, very faint.
- **Settlement**: building footprints, pale fill, thin dark outline.
- **Roads**: hairline gray, hierarchy by class.
- **Water network**: existing watercourses in pale blue.
- (Optional) **Orthophoto wash**: 14–32% opacity over a desaturate filter.

Rules:

- The base is **never** the visual subject. If the base reads as a finished drawing on its own, it's too loud.
- Use the same base treatment across every map in a series — that's how the maps look like family.
- Crop the base layers to the map frame; don't let lines bleed past.

### 2. Thematic body

The thematic body is the layer that **answers the claim**. Pick its form to match the claim:

| claim form | thematic body form |
|---|---|
| "where X concentrates" | derived line/path network from a flow analysis |
| "what kind of X is here" | classified polygons, one fill family |
| "how steep / how wet / how dense" | continuous gradient (raster ramp) |
| "where is X relative to Y" | overlay (one as base color, the other as hatching) |
| "how X has changed" | small multiples or before/after pair |

The thematic body **must be derived from data**, not hand-drawn for emphasis. You don't draw a stream where you think one should be — you compute D8 flow accumulation on a DEM and threshold it. You don't shade a "high permeability zone" by feel — you classify the lithology unit and hatch it. (See §4.)

### 3. Accent

Only when the map needs to point. Single color (often orange), small marks (12–24 unit radius), white halo for legibility against any base.

If the map is purely descriptive, omit the accent. Don't invent points to put on a map.

---

## 3. From data to drawing

The analytical chain is always:

```
1. official source            (terrain, geology, land use, hydrography, …)
2. analytical transform       (slope, flow accumulation, classification, intersection, …)
3. visual encoding            (color ramp, hatch, line weight, marker)
4. SVG composition            (base + thematic + accent + frame + legend + bottom band)
```

For each new map, write down what each step is **before coding**.

### 3.1 Sources

Source-finding is left to whichever AI is doing the work, with these guardrails:

- Prefer **official national / regional services** over OSM derivatives where they exist (national mapping agency for terrain & orthophoto, geological survey for lithology, agricultural ministry for parcels, statistical office for census, environmental agency for hydrography & landuse).
- Cache every download to `out/{descriptive-name}.{ext}`. Never re-download in normal runs.
- Record the URL, layer name, CRS, and acquisition date in a one-line comment near the cache path constant. The next reader needs to know where the file came from.

OSM is the universal fallback. Use it when an official equivalent is not available or not licensed.

### 3.2 Coordinate reference system

- All analytical work happens in a **projected metric CRS** (a local UTM zone or a national grid). Distances and slopes only mean something in meters.
- WGS84 lat/lon is for input/display only.
- The SVG canvas is in projected meters scaled by `PRINT_SCALE`. The math is mechanical:

```
svg_x = (utm_x - frame_minx_m) * 1000 / PRINT_SCALE * 10
svg_y = (frame_maxy_m - utm_y) * 1000 / PRINT_SCALE * 10   # y flipped
```

### 3.3 Analytical transforms

Use established algorithms, not improvisations:

- DEM → slope: `arctan(hypot(gradient_x, gradient_y))` on a metric grid.
- DEM → flow direction: D8 (steepest of 8 neighbors).
- DEM → flow accumulation: topological sort + propagate donor counts downstream.
- DEM → stream network: threshold accumulation, then Strahler order.
- Polygon classification → visual class: lookup table from source code → display class.
- Catchment delineation: pour-point + upstream contributing area on the D8 graph.

These are all small (≈ 50–200 lines) and can be written from scratch with NumPy and Shapely. Resist the urge to pull a heavy GIS library for any one map.

---

## 4. Domain knowledge belongs in data files

The single most-important rule that the existing Nuevo Baztan scripts **violate** and you should not:

> Hand-curated lookup tables (lithology code → permeability class, land-use code → display color, taxonomy → label) belong in CSV or JSON files alongside `data/`, **never** as Python literals inside a generator script.

Reason: a hand-written 25-row dictionary inside a 600-line script is invisible to every future reader. Move it to `data/{topic}.csv` with a header documenting the judgement (what high/medium/low means, what classification rule was applied). Then the script just reads the table.

Concretely, the script does:
```python
PERMEABILITY = read_csv(ROOT / "data/permeability_by_lithology_unit.csv")
```
and the CSV is:
```csv
# Permeability classes for IGME MAGNA 50 lithology units overlapping the
# Nuevo Baztan extent. Classification rule: karst carbonates and clean
# alluvium → HIGH; mixed marl-carbonate or sandy colluvium → MEDIUM;
# gypsum, marl, clay or fines → LOW.
sheet,unit_id,class,description
560,11,low,gypsum and marl
560,12,medium,sandy colluvium
…
```

The same applies to: SIOSE-AR taxonomy → display class, soil type → texture hatch, road class → line weight (when not derived directly), POI category → label group.

---

## 5. Workflow: design → plan → implement → verify

This is the four-file loop that produces every map in the existing repo. Skipping a step always costs more time later.

```
docs/plans/{date}-{slug}-design.md      ←  Step 1: design intent
docs/plans/{date}-{slug}.md             ←  Step 2: implementation plan
scripts/generate_{slug}.py              ←  Step 3: implementation
out/{slug}-preview/{name}.png           ←  Step 4: verification render
```

### Step 1 — design.md (intent)

Length: 80–150 lines. Sections (see `docs/plans/2026-04-23-nuevo-baztan-runoff-accumulation-design.md` as the canonical template):

- **Goal** (one paragraph).
- **Board claim** (one sentence — the thing the map asserts).
- **Scope** (what the map does and does not show; the extent).
- **Graphic direction** (what the family/mood is — references `STYLE.md`).
- **Analytical logic** (the data → analysis chain in plain English).
- **Sheet structure** (what's on the page, where).
- **Naming** (script path, SVG path).
- **Assumptions** (the design judgements that aren't derivable from data).

Do not write code in this file. If you find yourself writing function names, you've moved to Step 2.

### Step 2 — plan.md (TDD slices)

Length: 80–150 lines. The plan breaks the implementation into 3–5 task slices, each in the form:

```
Task N: {what this slice produces}

Step 1: write a failing test
  - assertion 1 (e.g., "synthetic terrain produces downhill receivers")
  - assertion 2

Step 2: run test → expect FAIL

Step 3: write the minimal implementation that makes the new asserts pass

Step 4: run test → expect PASS
```

The test file lives at `tests/test_{slug}.py` and uses synthetic inputs (a 10×10 hand-crafted terrain, a 6-feature mock GeoJSON). Tests are fast and offline.

### Step 3 — implementation

Implement one slice at a time. Run the test before moving on. The whole script ends up at `scripts/generate_{slug}.py`. Reuse helpers from sibling scripts via `import generate_…_territorial_analysis as territorial` rather than copy-pasting.

### Step 4 — verification render

Run the script with `--center-lat … --center-lon … --half-width-m … --half-height-m …`, then render the SVG to PNG at three zooms:

- **full sheet** at ~1500 px wide (to check overall composition)
- **map frame only** at ~3000 px wide (to check thematic layer reads)
- **detail crop** at native resolution (to check line weight and label clutter)

The PNGs go in `out/{slug}-preview/`. **Always** look at them. The SVG numbers don't tell you whether the map is finished.

If something looks wrong: do not patch in the SVG. Go back to design.md or the analytical transform, fix there, regenerate.

---

## 6. The composition pattern (architecture)

Across the existing scripts, there's a clear layering of reusable modules. New maps should slot in here, not invent a parallel stack.

```
foundation
  └── territorial_analysis      ← CRS, canvas constants, terrain cache loader,
                                   OSM cache loader, contour extraction,
                                   crop bbox helpers (WGS84 ↔ UTM)

middle layer
  ├── landscape_sections        ← geological/lithology helpers
  ├── runoff_accumulation       ← D8 routing, flow accumulation, stream order
  ├── slope                     ← slope grid, grayscale ramp PNG
  └── agriculture               ← landuse classification, hatch dictionary

composition layer (each new map)
  └── generate_{slug}.py        ← imports foundation + 0..N middle modules,
                                   adds map-specific logic, emits the SVG
```

A new map = configure `territorial_analysis` for the target center+extent + reuse the relevant middle modules + write only what's specific to this claim.

If you find yourself reimplementing slope or D8 routing, stop — import the existing module and configure it.

---

## 7. Verification checklist

Before declaring a map done, the rendered PNG must pass all of these:

- [ ] **Single claim is visible**: a stranger seeing only the map (no caption) can guess the claim within 5 seconds.
- [ ] **Base does not compete**: squint at the PNG; the thematic layer should still be the dominant figure.
- [ ] **One thematic family**: no second hue zone sneaking in.
- [ ] **Title block is top-left, scale + north + credits are at bottom band**.
- [ ] **Legend is inside the map frame**, not floating in the margin.
- [ ] **No clipped labels** at the frame edge.
- [ ] **No undefined shapes**: every visible line/fill comes from data, not from drawing-by-hand.
- [ ] **CRS is metric** for any analysis; lat/lon is only inputs/outputs.
- [ ] **Domain lookups are in `data/`**, not literal dicts in the script.
- [ ] **PNG previews exist** at three zoom levels.
- [ ] **Tests pass**.

If any item fails, go back to the appropriate stage, don't band-aid.
