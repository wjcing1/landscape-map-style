# Nuevo Baztan Runoff And Flow Accumulation Design

**Goal:** Create a new standalone A1 territorial SVG that reads like a designed analysis board, while grounding every water line and orange SUDS point in terrain-derived flow routing rather than manual graphic emphasis.

**Board claim:** The site itself indicates where runoff concentrates, where ephemeral arroyos assemble, and where small reservoirs or wetlands can be placed as natural SUDS infrastructure.

## Scope

- Use the same territorial crop as the existing territorial analysis and territorial ecology sheets.
- Derive the runoff network from the `5 m` IGN DEM using a D8-style downhill routing pass.
- Draw the extracted arroyo network in three classes.
- Mark high accumulation candidate points in orange.
- Keep the graphic language closer to `tourism.svg` than to the denser ecology sheets.

## Graphic Direction

- White paper background.
- Strong left-aligned title block.
- Quiet territorial base: pale land matrix, faint contours, subdued roads and settlement.
- Water network as the dominant analytical layer.
- One accent family only: orange for high accumulation / SUDS candidate points.

## Analytical Logic

### Flow Routing

- Parse the territorial DEM already cached in `out/nuevo-baztan-territorial-terrain-5m-center-40_362702-w3_237520-zoomout-olmo.asc`.
- For each valid cell, route flow to the steepest downslope neighbor among the 8 surrounding cells.
- Compute contributing area by propagating donor counts from upland cells downstream.

### Arroyo Extraction

- Convert accumulation cells above a calibrated threshold into a stream mask.
- Keep raster-to-raster downstream links so every displayed arroyo has a known direction.
- Collapse the resulting stream graph into three visible classes:
  - order 1: first-order ephemeral tributaries
  - order 2: assembled secondary branches
  - order 3: major collectors and main valley trunks

### Candidate SUDS Points

- Score stream nodes by:
  - high contributing area
  - confluence strength
  - lower local slope
- Select spaced local maxima so the map shows a readable set of territorial intervention points instead of a cloud of markers.

## Sheet Structure

- Main map only, same territorial extent as the reference analysis.
- Compact legend inside the map frame.
- Footer notes explaining data source, extent, and the meaning of the orange points.

## Naming

- Script: `scripts/generate_nuevo_baztan_runoff_accumulation.py`
- SVG: `nuevo-baztan-runoff-flow-accumulation-a1-center-40_362702-w3_237520.svg`

## Assumptions

- The user wants a new independent board rather than an edit of the existing ecology sheet.
- "Three levels" means a readable three-tier hierarchy on the board, even if the internal Strahler computation produces higher raw orders.
- Candidate points should emphasize natural collection logic, not a finalized engineering dimensioning exercise.
