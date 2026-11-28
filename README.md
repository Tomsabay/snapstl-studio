# SnapSTL — Pure-Python Watertight Parametric 3D STL Generator

[![Live Generator](https://img.shields.io/badge/Live%20Web%20Generator-stylefuse.top%2Fstl-22c55e?style=for-the-badge)](https://stylefuse.top/stl/)
[![Python 3.10+ Zero Deps](https://img.shields.io/badge/Python-Zero%20Dependencies-38bdf8?style=for-the-badge)](https://github.com/Tomsabay/snapstl-studio)
[![License: MIT](https://img.shields.io/badge/License-MIT-6366f1?style=for-the-badge)](LICENSE)

Generate **100% mathematically watertight 2-manifold `.stl` models** for **Bambu Studio / OrcaSlicer / PrusaSlicer** right in your browser or via pure Python 3 — **no SolidWorks, Fusion 360, OpenSCAD, or C++ CAD libraries required**.

> **Try live interactive 3D preview + free 1×1 Gridfinity sample STL:**
> **https://stylefuse.top/stl/**

## Included Parametric Models (All No-Support FDM Prints)
1. **Gridfinity Modular Organizer Bin** — custom `nx × ny` grid (42mm pitch), height, internal dividers, and optional `6×2mm` magnet pockets.
2. **Bambu Lab AMS / Filament Dry-Box Desiccant Pod** — custom `L × W × H` mm with anti-spill vertical ventilation slots (`1.8mm` default for 2–4mm silica beads).
3. **Desk-Edge Clip Cable Comb** — fitted to your exact desk thickness (`10–60mm`), slot count, and cable diameter.
4. **MacBook / iPad / Phone Vertical Desk Stand** — exact device + case thickness (`7–40mm`) with breathable side arches.

## How Watertight Guarantee Works
`OrthoSolidBuilder` performs exact non-uniform Cartesian grid CSG subdivision and extracts only outer boundary quads, cancelling all internal faces. Built-in `check_watertight_manifold()` verifies every directed edge `(u → v)` has exactly one opposite twin `(v → u)` — zero holes, zero T-junctions, zero slicer repair warnings.

## Quick Start
```bash
python3 -m unittest -v test_stl_engine.py
```
