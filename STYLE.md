# Visual Style

The visual identity that makes a map "look like one of mine." This document is country-agnostic — it describes how the map is composed and finished, not where the data comes from.

The existing Nuevo Baztan scripts in `scripts/` and SVG outputs at the repo root are the reference implementations of every rule below. Read this with one of them open.

---

## 1. Format

**Default**: A1 landscape paper. Title and credits in the corners; the map dominates the sheet.

| | landscape | portrait |
|---|---|---|
| paper | 1189 × 841 mm | 841 × 1189 mm |
| viewBox | `0 0 11890 8410` | `0 0 8410 11890` |
| scale unit | 1 mm = 10 SVG units | same |

**Default print scale**: `1 : 2500` for site/territorial close-ups (≈ 1.5 km wide). Use `1 : 5000` for medium and `1 : 16000` for the territorial zoom-out (≈ 10 km wide). The print scale plus the half-width/half-height in meters together determine the map-frame width on paper:

```
map_frame_width_units  = (half_width_m * 2) * 1000 / PRINT_SCALE * 10
map_frame_height_units = (half_height_m * 2) * 1000 / PRINT_SCALE * 10
```

Always emit a real-world `width="1189mm" height="841mm"` so InDesign / browsers print at the right size; the `viewBox` is the SVG-unit canvas.

---

## 2. Layout zones

The sheet is divided into four zones. Coordinates are approximate — the existing scripts vary by ±100 SVG units, but the **structure** is fixed.

```
┌─────────────────────────────────────────────────────────────┐
│  TITLE BLOCK                                                │
│  (top-left, ~y=180–940)                                     │
│  NUEVO BAZTAN                                               │
│  RUNOFF & FLOW ACCUMULATION                                 │
│  one-line meta: data source + date                          │
│                                                             │
│      ┌──────────────────────────────────────┐               │
│      │                                      │               │
│      │             MAP FRAME                │   ← centered  │
│      │   (starts ~y=1580, fills the         │     horiz.    │
│      │   middle of the sheet, white fill,   │               │
│      │   thin dark border ~stroke 4–10)     │               │
│      │                              ┌────┐  │               │
│      │                              │ LG │  │ ← legend in   │
│      │                              └────┘  │   bottom-right│
│      └──────────────────────────────────────┘   of frame    │
│                                                             │
│  ▭▭▭▬▬▬     ↑N                  data source · CRS · meta   │
│  scale bar  north arrow         (small muted text)          │
└─────────────────────────────────────────────────────────────┘
```

- **Title block**: top-left. Wordmark line + subject line + a single small meta line. Never centered, never boxed.
- **Map frame**: the only large rectangle on the sheet. White fill, thin dark border. Centered horizontally; its top edge sits below the title block, its bottom edge leaves room for the bottom band.
- **Legend**: lives **inside** the map frame, bottom-right or bottom-left of the frame. Small white panel with thin border, never floating outside the frame.
- **Bottom band**: scale bar + north arrow on the left, single line of credits/data sources on the right. All in small muted gray text.

No decorative borders. No corner ornaments. No second title. No background tints.

---

## 3. Typography

**One typeface**: `Helvetica Neue, Arial, sans-serif`. No serifs, no display fonts.

| role | weight | size (SVG units) | tracking | case | color |
|---|---|---|---|---|---|
| title (place wordmark) | 700 | 184–210 | `-0.05em` (tight) | mixed | `#111` |
| subtitle (subject) | 500–700 | 54–62 | `+0.12 to +0.14em` (loose) | UPPERCASE | `#555–#58624a` (muted) |
| meta line | 400 | 30–34 | normal | mixed | `#222` |
| body note | 400 | 28–30 | normal | mixed | `#626–#666` (muted) |
| legend title | 600–700 | 42–44 | normal | mixed | `#111` |
| legend item | 400 | 28–30 | normal | mixed | `#222` |
| legend note | 400 | 24–28 | normal | mixed | `#5d–#666` (muted) |
| in-map POI label | 600 | 28 | normal | mixed | `#2a1810` with `paint-order: stroke fill; stroke: #fff7ea; stroke-width: 5` (paper halo) |

The title-vs-subtitle contrast is the **strongest typographic move on the sheet** — bold tight title, light wide-tracked uppercase subtitle. Keep them stacked at top-left, never side-by-side.

---

## 4. Color philosophy

The single most important rule:

> **Quiet base + one thematic family + at most one accent family.**

This is what makes the maps read as a series instead of a pile.

### 4.1 Base layer (always quiet)

The base is settlement, roads, water, contours, agriculture. It exists so the thematic layer has somewhere to sit. Never dominant.

| layer | treatment |
|---|---|
| paper | `#ffffff` (no tint) |
| building fill | very pale gray/cream, e.g. `#eee–#f3ecd1` |
| building stroke | thin dark line `#111`, stroke-width ≤ 1 |
| road | medium gray, hairline weight |
| minor contour | `stroke #111 opacity 0.08 width 0.38` (almost invisible) |
| major contour | `stroke #111 opacity 0.15 width 0.66` (faintly readable) |
| contour color (alt) | brown `#9a7b56` for warmer sheets — pick one and stay |
| watercourse | desaturated blue `#56b8ef`/`#78c9f5`, thin |

When in doubt: make it more transparent. The base must not compete.

### 4.2 Thematic layer (dominant, one family)

Each map has **exactly one** thematic system. Pick the family before drawing.

Examples from the existing maps:
- **Slope**: cool gray ramp, `rgb(232,238,240)` flat → `rgb(28,42,53)` steep
- **Permeability**: single dark navy `#0e1c28` hatch — direction and density alone separate HIGH / MEDIUM / LOW (no extra colors)
- **Runoff hierarchy**: 3 blues, escalating saturation and width by Strahler order
- **Catchments**: categorical pastel set, one color per basin
- **Agriculture**: warm yellow base `#f3ecd1` + green family for orchard/woodland + olive for arable
- **Land use & tourism**: yellow farmland + green commons + warm orange-brown for roads + neutral built fabric

The thematic family stays **inside one hue zone** (cool, warm, blue, green, …). Don't mix red and green, blue and orange, etc. — that breaks the "one claim, one mood" feeling.

### 4.3 Accent (optional, single)

Use only if the map calls out specific points/zones (e.g. SUDS candidate locations, intervention sites). Then **one accent color**, sharp, used sparingly.

- Orange `#ec7a00` family for "where to act" callouts (the SUDS dots in `runoff-flow-accumulation`)
- Two-tone if needed: `#ec7a00` core + `#c66200` rim + soft halo at low opacity for legibility

The accent appears as small marks (Ø 12–24 SVG units), not as flooded zones.

---

## 5. Line weight hierarchy

Stroke widths are in SVG units (so 1 unit = 0.1 mm at print size).

| element | width | opacity |
|---|---|---|
| minor contour | 0.38 | 0.08 |
| major contour | 0.66 | 0.15 |
| building outline | 0.6–1.0 | 1.0 |
| road, residential | 1.0–1.6 | 0.9 |
| road, primary | 2.0–3.0 | 0.95 |
| watercourse, ephemeral | 0.6–1.2 | 0.9 |
| watercourse, primary | 2.5–4.0 | 1.0 |
| stream order 1 / 2 / 3 | 1.2 / 2.4 / 4.5 | 0.95 |
| map-frame border | 4–10 | 1.0 |
| legend border | 3–4 | 1.0 |

The **ratio between adjacent levels is roughly 1.6–2×**, not 10×. Subtle hierarchy reads more elegantly at A1 print size than dramatic contrast.

---

## 6. Imagery treatment

Sometimes the map embeds raster imagery (orthophoto wash, slope ramp PNG, hillshade). Rules:

- **Orthophoto as wash**: opacity `0.14–0.32` over a desaturate filter. Never full-color. The orthophoto whispers texture; it never speaks.
- **Slope / hillshade ramp**: render to PNG, embed as `data:image/png;base64,…`. Single-channel grayscale or single-hue ramp. Clip to the analytical extent.
- **Hatching**: SVG `<pattern>` with one stroke color, varied **density and angle** to encode classes. Three classes max per pattern family.

---

## 7. Composition rhythm

Look at the renders side-by-side and you'll see the same rhythm every time:

1. White silence (paper)
2. Sharp top-left wordmark
3. Quiet basemap with faint contour skeleton
4. The thematic layer as the visual subject
5. Optional single-color accent for callouts
6. Tiny scale bar + north arrow + credit line in the bottom margin

That's it. Anything extra (gradient backgrounds, colored panels, secondary legends, decorative compass roses) breaks the family.

---

## 8. File naming

Output SVG name encodes the subject and the location, in this order:

```
{place-slug}-{subject-slug}-{format-slug}-center-{lat-slug}-{lon-slug}.svg

nuevo-baztan-runoff-flow-accumulation-a1-center-40_362702-w3_237520.svg
nuevo-baztan-slope-permeability-overlay-a1-center-40_362702-w3_237520.svg
```

- `lat-slug`: latitude with `.` → `_`, optional negative sign as plain digit
- `lon-slug`: longitude with `.` → `_`, prefixed `w` if west, `e` if east, `n`/`s` for lat
- `format-slug`: `a1` (default), `a1-portrait`, `a0`, etc.

Always store one PNG preview per SVG at `out/{subject-slug}-preview/{svg-name}.png`. The PNG is what you actually look at when iterating.
