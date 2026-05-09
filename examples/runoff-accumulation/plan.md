# Nuevo Baztan Runoff Accumulation Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Build a new standalone SVG board for Nuevo Baztan that derives arroyo hierarchy and SUDS candidate points from territorial DEM flow routing.

**Architecture:** Reuse the territorial-analysis crop, terrain cache, hydro cache, and projection helpers. Add a dedicated generator script that computes D8 receivers, flow accumulation, stream hierarchy, and candidate collection points, then renders a new board in a cleaner tourism-like graphic family.

**Tech Stack:** Python 3, NumPy, Shapely, contourpy, unittest, SVG generation

---

### Task 1: Add failing tests for hydrology derivation and SVG output

**Files:**
- Create: `/Users/jiachenwang/Desktop/miro/tests/test_nuevo_baztan_runoff_accumulation.py`
- Create: `/Users/jiachenwang/Desktop/miro/scripts/generate_nuevo_baztan_runoff_accumulation.py`

**Step 1: Write the failing test**

- Assert the new script exists.
- Assert synthetic terrain produces downhill receivers and larger downstream accumulation.
- Assert a synthetic branching network produces order escalation at a confluence.
- Assert the SVG includes stream-order groups, flow-direction arrows, and orange collection points.

**Step 2: Run test to verify it fails**

Run: `python3 -m unittest -v tests.test_nuevo_baztan_runoff_accumulation`

Expected: FAIL because the generator script does not exist yet.

**Step 3: Write minimal implementation**

- Create the new generator with just enough helper structure to import cleanly and satisfy the first failing assertions.

**Step 4: Run test to verify it passes**

Run: `python3 -m unittest -v tests.test_nuevo_baztan_runoff_accumulation`

Expected: PASS for the first slice, with remaining failures guiding the next slice.

### Task 2: Implement DEM flow routing and stream hierarchy

**Files:**
- Modify: `/Users/jiachenwang/Desktop/miro/scripts/generate_nuevo_baztan_runoff_accumulation.py`
- Test: `/Users/jiachenwang/Desktop/miro/tests/test_nuevo_baztan_runoff_accumulation.py`

**Step 1: Write the failing test**

- Add assertions for D8 receiver choice, accumulation propagation, and order classification on a small synthetic DEM / graph.

**Step 2: Run test to verify it fails**

Run: `python3 -m unittest -v tests.test_nuevo_baztan_runoff_accumulation`

Expected: FAIL in the new routing and hierarchy assertions.

**Step 3: Write minimal implementation**

- Implement receiver selection, accumulation propagation, stream masking, and three-tier order collapsing.

**Step 4: Run test to verify it passes**

Run: `python3 -m unittest -v tests.test_nuevo_baztan_runoff_accumulation`

Expected: PASS for the new analytical tests.

### Task 3: Implement candidate-point selection and SVG composition

**Files:**
- Modify: `/Users/jiachenwang/Desktop/miro/scripts/generate_nuevo_baztan_runoff_accumulation.py`
- Test: `/Users/jiachenwang/Desktop/miro/tests/test_nuevo_baztan_runoff_accumulation.py`

**Step 1: Write the failing test**

- Add assertions for candidate-point selection spacing and final SVG layer presence.

**Step 2: Run test to verify it fails**

Run: `python3 -m unittest -v tests.test_nuevo_baztan_runoff_accumulation`

Expected: FAIL in the candidate-point and SVG assertions.

**Step 3: Write minimal implementation**

- Score high-accumulation nodes, keep spaced local maxima, and compose the new board with subdued context, three stream tiers, arrows, legend, and orange points.

**Step 4: Run test to verify it passes**

Run: `python3 -m unittest -v tests.test_nuevo_baztan_runoff_accumulation`

Expected: PASS

### Task 4: Generate and verify the production SVG

**Files:**
- Modify: `/Users/jiachenwang/Desktop/miro/scripts/generate_nuevo_baztan_runoff_accumulation.py`
- Create: `/Users/jiachenwang/Desktop/miro/nuevo-baztan-runoff-flow-accumulation-a1-center-40_362702-w3_237520.svg`

**Step 1: Run the generator**

Run: `python3 /Users/jiachenwang/Desktop/miro/scripts/generate_nuevo_baztan_runoff_accumulation.py`

**Step 2: Validate the SVG**

Run: `xmllint --noout /Users/jiachenwang/Desktop/miro/nuevo-baztan-runoff-flow-accumulation-a1-center-40_362702-w3_237520.svg`

Expected: exit code `0`

**Step 3: Produce a preview**

Run: `qlmanage -t -s 2200 -o /Users/jiachenwang/Desktop/miro/out/runoff-accumulation-preview /Users/jiachenwang/Desktop/miro/nuevo-baztan-runoff-flow-accumulation-a1-center-40_362702-w3_237520.svg`

**Step 4: Re-run tests**

Run: `python3 -m unittest -v tests.test_nuevo_baztan_runoff_accumulation`

Expected: PASS
