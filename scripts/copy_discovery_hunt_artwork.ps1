param([string]$Source = "C:\scrappyV3\assets\discovery-hunt-revised", [string]$Root = "C:\scrappyV3")
$ErrorActionPreference = "Stop"
$Destination = Join-Path $Root "news-ui\src\sampark\discovery-hunt\artwork"
$Files = Get-ChildItem -LiteralPath $Source -File | Where-Object { $_.Extension -ieq ".png" }
$Selected = @{}
foreach ($File in $Files) {
    if ($File.BaseName -match '^SQ\s*0*([0-6])$') {
        $Index = [int]$Matches[1]
        if ($Selected.ContainsKey($Index)) { throw "Two images match SQ$Index. Keep one revised PNG for each screen." }
        $Selected[$Index] = $File.FullName
    }
}
foreach ($Index in 0..6) {
    if (-not $Selected.ContainsKey($Index)) { throw "Missing SQ$Index PNG in $Source" }
}
New-Item -ItemType Directory -Force -Path $Destination | Out-Null
foreach ($Index in 0..6) {
    $Name = "SQ{0:D2}.png" -f $Index
    Copy-Item -LiteralPath $Selected[$Index] -Destination (Join-Path $Destination $Name) -Force
}
Write-Host "All seven revised images copied. Rebuild or refresh the DEV frontend."
