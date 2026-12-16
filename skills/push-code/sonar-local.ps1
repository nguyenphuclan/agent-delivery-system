param(
    [Parameter(Mandatory)] [string] $Repo,
    [Parameter(Mandatory)] [string] $Key,
    [Parameter(Mandatory)] [string] $Org,            # Sonar organization (/o:), from projects.<active>.sonar.org
    [Parameter(Mandatory)] [string] $HostUrl,        # Sonar server URL, from projects.<active>.sonar.host
    [Parameter(Mandatory)] [string] $Build,          # .sln or .csproj to build
    [Parameter(Mandatory)] [string] $TestTarget,     # test project or sln for dotnet test
    [string] $Exclusions = "",
    [string] $CoverageExclusions = "",
    [string] $Filter = ""
)
# push-code step 4 for ONE repo: begin -> ONE no-incremental Debug build -> scoped coverage.
# No `end`, nothing uploaded. Token comes from $env:SONAR_TOKEN and is never echoed.
$ErrorActionPreference = "Continue"
Set-Location $Repo
if (-not $env:SONAR_TOKEN) { Write-Output "NO SONAR_TOKEN"; exit 2 }

$args_ = @("sonarscanner", "begin", "/k:$Key", "/o:$Org",
           "/d:sonar.token=$($env:SONAR_TOKEN)", "/d:sonar.host.url=$HostUrl",
           "/d:sonar.cs.vscoveragexml.reportsPaths=coverage.xml")
if ($Exclusions) { $args_ += "/d:sonar.exclusions=$Exclusions" }
if ($CoverageExclusions) { $args_ += "/d:sonar.coverage.exclusions=$CoverageExclusions" }
$begin = & dotnet @args_ 2>&1 | Out-String
if ($LASTEXITCODE -ne 0) { Write-Output "BEGIN FAILED"; ($begin -replace [regex]::Escape($env:SONAR_TOKEN), "***") | Select-Object -Last 15; exit 2 }
Write-Output "begin ok"

$build = & dotnet build $Build --no-incremental -c Debug -nologo -v q 2>&1 | Out-String
$errLine = ($build -split "`n" | Where-Object { $_ -match "error CS|Build FAILED|\d+ Error\(s\)" } | Select-Object -First 5) -join "`n"
if ($build -notmatch "Build succeeded" -or $build -match "[1-9]\d* Error\(s\)") { Write-Output "BUILD FAILED"; $errLine; exit 2 }
Write-Output "build ok"

$testCmd = "dotnet test $TestTarget --no-build -c Debug"
if ($Filter) { $testCmd += " --filter `"$Filter`"" }
if (Test-Path coverage.xml) { Remove-Item coverage.xml -Force }
# The tests share one local test DB with every other checkout: take the same machine-wide lock as
# any other test runner on this machine (file + JSON format). PROJ-11948, 2026-12-16: this step ran without it,
# beside a PROJ-11869 run, and 15 of 54 tests failed with DbUpdateConcurrencyException (clean re-run: 54/54).
$LockFile = Join-Path $env:LOCALAPPDATA 'claude\locks\shared-testdb.lock'
$deadline = (Get-Date).AddMinutes(45)
while ($true) {
    $h = $null
    if (Test-Path $LockFile) { try { $h = Get-Content $LockFile -Raw | ConvertFrom-Json } catch { $h = $null } }
    if ($h -and $h.pid -and -not (Get-Process -Id $h.pid -ErrorAction SilentlyContinue)) { $h = $null }
    if (-not $h) {
        New-Item -ItemType Directory -Force -Path (Split-Path $LockFile) | Out-Null
        [ordered]@{ pid = $PID; label = "push-code $(Split-Path $Repo -Leaf)"; started = (Get-Date).ToUniversalTime().ToString('o'); root = $Repo } |
            ConvertTo-Json -Compress | Set-Content $LockFile -NoNewline
        break
    }
    if ((Get-Date) -gt $deadline) { Write-Output "NOT RUN: test-DB lock busy ($($h.label)) - coverage not collected"; exit 2 }
    Start-Sleep -Seconds 15
}
try {
    $cov = & dotnet-coverage collect $testCmd -f xml -o coverage.xml 2>&1 | Out-String
} finally {
    $h = $null; try { $h = Get-Content $LockFile -Raw | ConvertFrom-Json } catch { }
    if ($h -and $h.pid -eq $PID) { Remove-Item $LockFile -Force }
}
($cov -split "`n" | Where-Object { $_ -match "Passed!|Failed!|Total tests|error" } | Select-Object -Last 4) -join "`n"
if (-not (Test-Path coverage.xml)) { Write-Output "NO coverage.xml"; exit 2 }
Write-Output ("coverage.xml {0} KB" -f [int]((Get-Item coverage.xml).Length / 1KB))

Get-ChildItem .sonarqube/out -Directory | ForEach-Object {
    $pi = Join-Path $_.FullName "ProjectInfo.xml"
    $name = if (Test-Path $pi) { ([xml](Get-Content $pi)).ProjectInfo.ProjectName } else { "?" }
    $iss = Get-ChildItem $_.FullName -Filter Issues.json -ErrorAction SilentlyContinue | Select-Object -First 1
    "{0}  {1}  Issues.json={2}" -f $_.Name, $name, $(if ($iss) { $iss.LastWriteTime.ToString("HH:mm:ss") } else { "none" })
}
