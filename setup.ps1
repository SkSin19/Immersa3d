<#
KB West Walk - one-time setup on a new PC.

  powershell -ExecutionPolicy Bypass -File .\setup.ps1            check, compile, desktop shortcut
  powershell -ExecutionPolicy Bypass -File .\setup.ps1 -Rebuild   also rebuild the level from pipeline\out
  powershell -ExecutionPolicy Bypass -File .\setup.ps1 -NoBuild   skip compiling (use the prebuilt DLL)

Needs: Git LFS, Unreal Engine 5.8 (Epic Games Launcher), Visual Studio 2022 with "Game development with C++".
See README.md for details.
#>
param([switch]$Rebuild, [switch]$NoBuild)
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
$Proj = Join-Path $Root "KBWestWalk"
function Ok($m)   { Write-Host "  [ok]  $m" -ForegroundColor Green }
function Warn($m) { Write-Host "  [!!]  $m" -ForegroundColor Yellow }
function Bad($m)  { Write-Host "  [xx]  $m" -ForegroundColor Red }
Write-Host "`nKB West Walk setup`n"

# 1. large files must be real files, not Git LFS pointer stubs
$probe = Get-ChildItem (Join-Path $Proj "Content\KB\Maps") -Filter *.umap -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $probe) { Bad "KBWestWalk\Content is missing - clone the repo with Git LFS installed."; exit 1 }
$head = [System.Text.Encoding]::ASCII.GetString([System.IO.File]::ReadAllBytes($probe.FullName)[0..40])
if ($head -like "version https://git-lfs*") {
    Warn "Large files are still LFS pointers - downloading them (git lfs pull)..."
    Push-Location $Root; git lfs install; git lfs pull; Pop-Location
    $head = [System.Text.Encoding]::ASCII.GetString([System.IO.File]::ReadAllBytes($probe.FullName)[0..40])
    if ($head -like "version https://git-lfs*") { Bad "git lfs pull did not fetch the files. Install Git LFS (https://git-lfs.com) and retry."; exit 1 }
}
Ok "project files present ($((Get-ChildItem (Join-Path $Proj 'Content') -Recurse -File).Count) content files)"

# 2. Unreal Engine 5.x
$dat = "$env:ProgramData\Epic\UnrealEngineLauncher\LauncherInstalled.dat"
$ue = @()
if (Test-Path $dat) { $ue += (Get-Content $dat -Raw | ConvertFrom-Json).InstallationList | Where-Object { $_.AppName -like "UE_5*" } | ForEach-Object { $_.InstallLocation } }
$ue += Get-ChildItem "$env:USERPROFILE\Epic Games", "C:\Program Files\Epic Games", "D:\Epic Games", "E:\Epic Games" -Directory -Filter "UE_5*" -ErrorAction SilentlyContinue | ForEach-Object { $_.FullName }
$ue = $ue | Where-Object { Test-Path (Join-Path $_ "Engine\Binaries\Win64\UnrealEditor.exe") } | Sort-Object -Descending | Select-Object -First 1
if (-not $ue) { Bad "Unreal Engine 5.8 not found. Epic Games Launcher > Unreal Engine > Library > + > 5.8 > Install."; exit 1 }
Ok "Unreal Engine: $ue"
if ((Split-Path $ue -Leaf) -ne "UE_5.8") { Warn "Project was made with UE 5.8; $((Split-Path $ue -Leaf)) may need the code recompiled (done below)." }

# 3. compile the C++ module (needs Visual Studio's C++ toolchain)
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$vs = if (Test-Path $vswhere) { & $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath } else { $null }
$dll = Join-Path $Proj "Binaries\Win64\UnrealEditor-KBWestWalk.dll"
if ($NoBuild) {
    Warn "skipping compile (-NoBuild); using the prebuilt DLL"
} elseif ($vs) {
    Ok "Visual Studio C++ tools: $vs"
    Write-Host "  compiling the KBWestWalk module (2-5 minutes the first time)..."
    & (Join-Path $Proj "kb.ps1") build
    Ok "code compiled"
} elseif (Test-Path $dll) {
    Warn "Visual Studio C++ tools not found - using the prebuilt DLL from the repo."
    Warn "If the showcase says modules are missing/out of date, install VS 2022 'Game development with C++' and rerun setup."
} else {
    Bad "No compiled code and no Visual Studio C++ tools. Install Visual Studio 2022 Community with 'Game development with C++'."; exit 1
}

# 4. optional: rebuild the level from the pipeline outputs
if ($Rebuild) {
    Write-Host "  rebuilding the level from pipeline\out (5-15 minutes; the editor window opens and closes)..."
    & (Join-Path $Proj "kb.ps1") level
    Ok "level rebuilt"
}

# 5. desktop shortcut to the launcher
$exe = Join-Path $Root "KB West Walk Showcase.exe"
if (Test-Path $exe) {
    $lnk = Join-Path ([Environment]::GetFolderPath("Desktop")) "KB West Walk Showcase.lnk"
    $sh = New-Object -ComObject WScript.Shell
    $s = $sh.CreateShortcut($lnk); $s.TargetPath = $exe; $s.WorkingDirectory = $Root
    $s.IconLocation = "$exe,0"; $s.Description = "KB West Walk interactive showcase"; $s.Save()
    Ok "desktop shortcut created"
}

Write-Host "`nDone. Double-click 'KB West Walk Showcase' on the desktop."
Write-Host "The FIRST launch compiles shaders for your GPU (10-30 min, the screen may stay black/grey); later launches take ~30 s.`n"
