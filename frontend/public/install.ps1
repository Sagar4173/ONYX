param(
    [string] $InstallRoot = (Join-Path $env:LOCALAPPDATA 'Programs\ONYX'),
    [string] $ArchivePath,
    [string] $ArchiveSha256,
    [switch] $NoPath
)

& {
    $ErrorActionPreference = 'Stop'
    if ($env:OS -ne 'Windows_NT' -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'X64') {
        throw 'This installer supports Windows x64.'
    }

    $version = '1.0.0'
    $assetName = 'onyx-windows-x64.zip'
    $tag = "cli-v$version"
    $repository = 'Sagar4173/ONYX'
    $download = "https://github.com/$repository/releases/download/$tag/$assetName"
    $root = [IO.Path]::GetFullPath($InstallRoot)
    New-Item -ItemType Directory -Path $root -Force | Out-Null
    $scratch = Join-Path $root ".install-$([Guid]::NewGuid())"
    New-Item -ItemType Directory -Path $scratch | Out-Null

    try {
        if ($ArchivePath) {
            if ($ArchiveSha256 -notmatch '^[a-fA-F0-9]{64}$') {
                throw 'When installing from a local archive, supply its SHA-256 with -ArchiveSha256.'
            }
            $archive = (Resolve-Path -LiteralPath $ArchivePath).Path
            $expected = $ArchiveSha256
        } else {
            $release = Invoke-RestMethod -Uri "https://api.github.com/repos/$repository/releases/tags/$tag" `
                -Headers @{ Accept = 'application/vnd.github+json' } -TimeoutSec 30
            $assets = @($release.assets | Where-Object { $_.name -eq $assetName -and $_.state -eq 'uploaded' })
            if ($assets.Count -ne 1 -or $assets[0].digest -notmatch '^sha256:([a-fA-F0-9]{64})$') {
                throw "GitHub did not provide a verified checksum for $assetName."
            }
            $expected = $Matches[1]
            $archive = Join-Path $scratch $assetName
        }

        $installed = Join-Path $root "$version-$($expected.Substring(0, 12).ToLowerInvariant())"
        if (-not (Test-Path -LiteralPath $installed -PathType Container)) {
            if (-not $ArchivePath) {
                Write-Host 'Downloading ONYX for Windows x64...'
                Invoke-WebRequest -Uri $download -OutFile $archive -UseBasicParsing -TimeoutSec 120
            }
            $actual = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash
            if ($actual -ne $expected) {
                throw 'The ONYX download did not match its SHA-256 checksum. Installation stopped.'
            }

            $staged = Join-Path $scratch 'app'
            Expand-Archive -LiteralPath $archive -DestinationPath $staged
            $stagedExe = Join-Path $staged 'onyx.exe'
            $reportedVersion = & $stagedExe --version
            if ($LASTEXITCODE -ne 0 -or $reportedVersion -ne "onyx $version") {
                throw "The bundle did not report the expected ONYX version ($version)."
            }
            # Same-volume rename: expose the directory only after validation.
            [IO.Directory]::Move($staged, $installed)
        }

        $exe = Join-Path $installed 'onyx.exe'
        if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) {
            throw "The ONYX installation at $installed is incomplete."
        }
        if (-not $NoPath) {
            $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
            $entries = @($userPath -split ';' | Where-Object { $_ -and $_ -ne $installed })
            $updatedPath = (@($installed) + $entries) -join ';'
            if ($userPath -ne $updatedPath) {
                [Environment]::SetEnvironmentVariable('Path', $updatedPath, 'User')
            }
            $env:PATH = "$installed;$env:PATH"
        }
        Write-Host "ONYX $version installed at $installed"
        if (-not $NoPath) {
            Write-Host 'Open your project folder and run: onyx scan'
        }
    } finally {
        Remove-Item -LiteralPath $scratch -Recurse -Force
    }
}
