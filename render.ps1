# Rendu d'un plan decrit dans shots.json.
#   .\render.ps1 -Shot burj_khalifa                  images de controle
#   .\render.ps1 -Shot burj_khalifa -Mode video      video finale (les anciennes frame_*.png sont supprimees)
param(
    [Parameter(Mandatory = $true)][string]$Shot,
    [ValidateSet("images", "video")][string]$Mode = "images",
    [int]$Samples = 128,
    [string]$Blender = "D:\Program Files\Blender Foundation\Blender 5.1\blender.exe"
)
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
$all = Get-Content shots.json -Raw | ConvertFrom-Json
$s = $all.$Shot
if (-not $s) { throw "Plan inconnu : $Shot. Plans : $($all.PSObject.Properties.Name -join ', ')" }
if (-not (Test-Path $Blender)) { throw "Blender introuvable : $Blender (utiliser -Blender)" }
$base = @("-b", "--python", "blender\drone_scene.py", "--", "--area", $s.area, "--tower", $s.tower,
          "--hdri", $s.hdri, "--engine", "cycles", "--samples", $Samples) + $s.args
$out = "exports\videos"
New-Item -ItemType Directory -Force $out | Out-Null
$ErrorActionPreference = "Continue"   # Blender ecrit des avertissements sur stderr
if ($Mode -eq "images") {
    foreach ($f in $s.check_frames) {
        & $Blender @base --still $f
        if (-not (Test-Path "exports\drone\still_$f.png")) { throw "Image $f non produite" }
        Copy-Item -Force "exports\drone\still_$f.png" "$out\$($Shot)_$f.png"
    }
} else {
    Remove-Item "exports\drone\frame_*.png" -ErrorAction SilentlyContinue
    & $Blender @base --render
    if (-not (Test-Path "exports\drone\frame_0001.png")) { throw "Aucune image produite" }
    $mp4 = "$out\$($Shot)_$(Get-Date -Format yyyyMMdd_HHmm).mp4"
    & ffmpeg -y -framerate 30 -i "exports\drone\frame_%04d.png" -c:v libx264 -crf 18 -pix_fmt yuv420p $mp4
    Write-Host "Video : $mp4"
}
