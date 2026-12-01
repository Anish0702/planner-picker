# Export every slide of a deck to PNG with PowerPoint (for visual checks).
# Usage: powershell -File deck\export_pngs.ps1 <deck.pptx> <outdir>
param([string]$Deck, [string]$Out)
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$app = New-Object -ComObject PowerPoint.Application
$pres = $app.Presentations.Open((Resolve-Path $Deck).Path, $true, $false, $false)
$i = 1
foreach ($slide in $pres.Slides) {
    $slide.Export((Join-Path (Resolve-Path $Out).Path ("slide{0:D2}.png" -f $i)), "PNG", 1600, 900)
    $i++
}
$pres.Close()
# Not calling $app.Quit(): it would close PowerPoint windows the user has open.
