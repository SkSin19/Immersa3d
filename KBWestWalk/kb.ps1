<#
KB West Walk - one-command build helper.

  .\kb.ps1 build     compile the C++ editor module
  .\kb.ps1 level     open the editor and (re)build KB_Main from ..\pipeline\out (imports, materials, lights)
  .\kb.ps1 shots     automatic check tour (every view + every walk-through button) -> Saved\Screenshots
  .\kb.ps1 editor    open the project in the editor
  .\kb.ps1 play      run the game standalone (no packaging)
  .\kb.ps1 package   cook + package a Shipping .exe into .\Build
  .\kb.ps1 all       build + level + package
#>
param([Parameter(Position = 0)][string]$Step = "build")
$ErrorActionPreference = "Stop"
$Proj = Join-Path $PSScriptRoot "KBWestWalk.uproject"

function Find-Engine {
    $dat = "$env:ProgramData\Epic\UnrealEngineLauncher\LauncherInstalled.dat"
    $cands = @()
    if (Test-Path $dat) {
        $cands += (Get-Content $dat -Raw | ConvertFrom-Json).InstallationList |
            Where-Object { $_.AppName -like "UE_5*" } | ForEach-Object { $_.InstallLocation }
    }
    $cands += Get-ChildItem "$env:USERPROFILE\Epic Games", "D:\Epic Games", "C:\Program Files\Epic Games", "D:\" -Directory -Filter "UE_5*" -ErrorAction SilentlyContinue |
        ForEach-Object { $_.FullName }
    $ok = $cands | Where-Object { Test-Path (Join-Path $_ "Engine\Binaries\Win64\UnrealEditor.exe") } |
        Sort-Object { [version](((Split-Path $_ -Leaf) -replace '^UE_', '') + '.0') } -Descending
    if (-not $ok) { throw "Unreal Engine 5 not found (is the install finished?)" }
    return @($ok)[0]
}

${env:UE-LocalDataCachePath} = Join-Path $PSScriptRoot "DerivedDataCache"
$UE = Find-Engine
$Ver = (Split-Path $UE -Leaf) -replace '^UE_', ''
Write-Host "Engine: $UE ($Ver)"

# keep the .uproject pointed at the installed engine version
$j = Get-Content $Proj -Raw | ConvertFrom-Json
if ($j.EngineAssociation -ne $Ver) {
    $j.EngineAssociation = $Ver
    $j | ConvertTo-Json -Depth 10 | Set-Content $Proj -Encoding utf8
    Write-Host "EngineAssociation -> $Ver"
}

$Editor = Join-Path $UE "Engine\Binaries\Win64\UnrealEditor.exe"
$BuildBat = Join-Path $UE "Engine\Build\BatchFiles\Build.bat"
$UAT = Join-Path $UE "Engine\Build\BatchFiles\RunUAT.bat"

function Step-Build {
    & $BuildBat KBWestWalkEditor Win64 Development "-Project=$Proj" -WaitMutex -NoHotReloadFromIDE
    if ($LASTEXITCODE -ne 0) { throw "C++ build failed ($LASTEXITCODE)" }
}
function Step-Level {
    $py = Join-Path $PSScriptRoot "Scripts\kb_build_level.py"
    $log = Join-Path $PSScriptRoot "Saved\Logs\KBWestWalk.log"
    # start on the empty engine map (loading the full KB_Main at startup occasionally crashes the renderer
    # on this GPU); the script builds and saves KB_Main itself. Retry if the editor dies before finishing.
    for ($try = 1; $try -le 3; $try++) {
        & $Editor $Proj /Engine/Maps/Entry "-ExecutePythonScript=$py" -KBQuit -log -unattended | Out-Host
        if ((Test-Path $log) -and (Select-String -Path $log -Pattern "KB: level built and saved" -Quiet)) {
            Write-Host "level built (attempt $try)"; return
        }
        Write-Host "editor exited before the level was saved (attempt $try), retrying"
    }
    throw "level build failed 3 times - see Saved\Logs"
}
function Step-Shots {
    # runs the real walkthrough (-game) with an automatic camera tour; PNGs go to Saved\Screenshots
    $dir = Join-Path $PSScriptRoot "Saved\Screenshots"
    if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
    & $Editor $Proj -game -windowed -resx=1600 -resy=900 -KBShots -log | Out-Host
    Get-ChildItem $dir -Recurse -Filter *.png | Select-Object FullName, Length
}
function Step-Editor { Start-Process $Editor -ArgumentList "`"$Proj`"" }
function Step-Play { Start-Process $Editor -ArgumentList "`"$Proj`" -game -windowed -resx=1600 -resy=900 -log" }
function Step-Package {
    $out = Join-Path $PSScriptRoot "Build"
    & $UAT BuildCookRun "-project=$Proj" -noP4 -platform=Win64 -clientconfig=Shipping -build -cook -stage -pak -iostore -archive "-archivedirectory=$out" -utf8output
    if ($LASTEXITCODE -ne 0) { throw "Packaging failed ($LASTEXITCODE)" }
    Write-Host "Packaged to $out"
}

switch ($Step) {
    "build"   { Step-Build }
    "level"   { Step-Level }
    "shots"   { Step-Shots }
    "editor"  { Step-Editor }
    "play"    { Step-Play }
    "package" { Step-Package }
    "all"     { Step-Build; Step-Level; Step-Package }
    default   { throw "unknown step '$Step'" }
}
