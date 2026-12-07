<#
KB West Walk - data pipeline (Python). Regenerates pipeline\out, which the Unreal level is built from.

  .\run_pipeline.ps1                 surroundings, trees, boutique only (fast, no client files needed)
  .\run_pipeline.ps1 -FromPlan       + rebuild the ground-floor shops from the plan image (out\deck\gf_img0.png)
  .\run_pipeline.ps1 -FromSkp        full run from the SketchUp model (needs the .skp in the repo root)
  .\run_pipeline.ps1 -Textures       re-download the CC0 Poly Haven textures (already in KBWestWalk\RawTextures)

Then rebuild the Unreal level:   ..\KBWestWalk\kb.ps1 level
#>
param([switch]$FromSkp, [switch]$FromPlan, [switch]$Textures)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$Py = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $Py)) {
    Write-Host "creating Python venv (needs Python 3.12+ on PATH)..."
    python -m venv .venv
    & $Py -m pip install --upgrade pip
    & $Py -m pip install -r requirements.txt
}
function Run($script, [string[]]$a = @()) {
    Write-Host "`n>> $script $a" -ForegroundColor Cyan
    & $Py $script @a
    if ($LASTEXITCODE -ne 0) { throw "$script failed ($LASTEXITCODE)" }
}

if ($FromSkp) {
    $skp = Get-ChildItem .. -Filter *.skp | Select-Object -First 1
    if (-not $skp) { throw "Put the client's SketchUp model (KB Commercial-3Doption2 FINAL.skp) in the repo root first." }
    Run bake_scene.py                     # .skp -> cache\scene.pkl + curves.json  (slow, ~10 min, ~4 GB RAM)
    Run section_plan.py @("1.5", "3.0", "8.0")   # horizontal sections used to register the plan
    Run split_model.py                    # -> out\below.glb, out\above.glb, shops.json (+ dedupe of double faces)
    $FromPlan = $true
}
if ($FromPlan) {
    if (-not (Test-Path out\deck\gf_img0.png)) { throw "out\deck\gf_img0.png (ground-floor plan from the sales deck) is missing." }
    Run plan_segment.py                   # shop regions in the plan image
    Run plan_ocr.py                       # read 'SHOP GF-xx' labels (fixes in labels_fix.json)
    Run plan_register.py                  # plan pixels -> model metres
    Run plan_build.py                     # -> out\gf_arch.glb, shops.json (walls, glass fronts, signage)
}
if ($Textures) { Run polyhaven_fetch.py }
Run env_build.py                          # roads, neighbour blocks, tree / car / light placements
Run tree_build.py                         # procedural trees, shrubs, hedges, cars, street light
Run boutique_build.py                     # GF-11 premium boutique fit-out + its viewpoints in shops.json
Write-Host "`npipeline done. Next:  ..\KBWestWalk\kb.ps1 level" -ForegroundColor Green
