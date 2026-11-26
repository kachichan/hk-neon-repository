# 香港霓虹文化資料庫 · Hong Kong Neon Culture Repository (Alpha)

An alpha preview of a web archive of Hong Kong neon signs, recorded as 3D Gaussian splat scans by drone photogrammetry.

**Live site:** https://kachichan.github.io/hk-neon-repository/

Records, translations and scans are still being verified and may change.

## About
Research Grants Council, General Research Fund (GRF) project 12604325.
Kachi Chan and Tom O'Dea, Academy of Visual Arts, Hong Kong Baptist University, 2026–2027.

## Viewing locally
Browsers block local file loading, so serve the folder: double-click `start-viewer.command` (macOS),
or run `python3 -m http.server 8765` here and open http://localhost:8765.

## Structure
- `index.html`: the viewer (three.js + Spark Gaussian splat renderer, loaded from jsDelivr)
- `scans/catalogue.json`: one record per sign (names, survey ref, address, capture, notes, sources, scan settings)
- `scans/*.compressed.ply`: scans in PlayCanvas compressed PLY format (no view-dependent colour)
- `scans/photos/`: one capture photo per sign
- `tools/compress_splat.py`: converts a trained 3DGS `.ply` into the compressed format. Keeps all bright neon splats,
  then the most visible others up to a cap. Keep each output under 100 MB, GitHub's file limit (about 6M splats).

## Adding a sign
1. `python3 tools/compress_splat.py <splat.ply> scans/<slug>.compressed.ply 5000000 scans/<slug>.json`
2. Add a record to `scans/catalogue.json` with a `scan` block, copying `focus` and `focus_radius` from the printed JSON.
3. Open the sign in the viewer, frame it, press **V**, and paste the copied `target`/`camera` into the scan block.
