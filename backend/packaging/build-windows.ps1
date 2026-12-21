param(
    [Parameter(Mandatory = $true)]
    [string] $OutputDirectory
)

$ErrorActionPreference = 'Stop'
if ([Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64' -or $env:OS -ne 'Windows_NT') {
    throw 'Build the ONYX Windows x64 bundle on Windows x64.'
}

$scratch = Join-Path ([IO.Path]::GetTempPath()) "onyx-build-$([Guid]::NewGuid())"
$dist = Join-Path $scratch 'dist'
New-Item -ItemType Directory -Path $scratch | Out-Null
try {
    $ErrorActionPreference = 'Continue'
    & python -m PyInstaller --onedir --console --name onyx --noupx `
        --workpath (Join-Path $scratch 'work') --distpath $dist --specpath $scratch `
        --paths (Join-Path $PSScriptRoot '..') `
        --collect-all bandit --collect-all detect_secrets `
        --copy-metadata bandit --copy-metadata detect-secrets `
        (Join-Path $PSScriptRoot 'windows_entry.py')
    $buildExit = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($buildExit -ne 0) {
        throw "PyInstaller failed (exit $buildExit)."
    }

    $bundle = Join-Path $dist 'onyx'
    $onyx = Join-Path $bundle 'onyx.exe'
    Copy-Item -LiteralPath $onyx -Destination (Join-Path $bundle 'bandit.exe')
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot '..\..\LICENSE') -Destination $bundle

    $fixture = Join-Path $scratch 'scan fixture'
    New-Item -ItemType Directory -Path $fixture | Out-Null
    Set-Content -LiteralPath (Join-Path $fixture 'hello.py') -Value 'print("Hello from ONYX")' -Encoding Ascii
    $previousPath = $env:PATH
    Push-Location -LiteralPath $fixture
    try {
        $env:PATH = Join-Path $env:SystemRoot 'System32'
        $json = & $onyx scan --json
        if ($LASTEXITCODE -ne 0) {
            throw "Bundled scan failed (exit $LASTEXITCODE): $json"
        }
        $report = $json | ConvertFrom-Json
        if ($report.status -ne 'passed' -or
            'bandit' -notin $report.scanners_used -or 'detect-secrets' -notin $report.scanners_used) {
            throw 'The bundled scan did not run both built-in scanners.'
        }
        Set-Content -LiteralPath (Join-Path $fixture 'hello.py') -Value 'assert 1 == 1' -Encoding Ascii
        Set-Content -LiteralPath (Join-Path $fixture 'fixture-secret.py') -Value 'API_KEY = "9f8e7d6c5b4a3210fedcba9876543210"' -Encoding Ascii
        $report = (& $onyx scan --fail-on low --json) | ConvertFrom-Json
        if ($LASTEXITCODE -ne 1 -or 'B101' -notin $report.findings.rule_id -or
            'detect-secrets' -notin $report.findings.source) {
            throw 'Bundled scanners did not report the expected fixture findings.'
        }
    } finally {
        $env:PATH = $previousPath
        Pop-Location
    }

    New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
    $archive = Join-Path $OutputDirectory 'onyx-windows-x64.zip'
    Compress-Archive -Path (Join-Path $bundle '*') -DestinationPath $archive -Force
    $digest = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash

    $installer = Join-Path $PSScriptRoot '..\..\frontend\public\install.ps1'
    $testInstall = Join-Path $scratch 'installed app'
    & $installer -InstallRoot $testInstall -ArchivePath $archive -ArchiveSha256 $digest -NoPath
    & $installer -InstallRoot $testInstall -ArchivePath $archive -ArchiveSha256 $digest -NoPath
    $installedExe = (Get-ChildItem -LiteralPath $testInstall -Recurse -Filter 'onyx.exe').FullName
    if (-not $installedExe -or (& $installedExe --version) -notmatch '^onyx \d+\.\d+\.\d+$' -or $LASTEXITCODE -ne 0) {
        throw 'The installer did not produce a working executable.'
    }

    Write-Host "Windows bundle SHA-256: $digest"
} finally {
    Remove-Item -LiteralPath $scratch -Recurse -Force
}
