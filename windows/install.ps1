# Windows 11 installer for gntools
# Registers the `gntools` PowerShell function (with persistent directory changes)
# and verifies required CLI tools (Python, Git, FFmpeg, yt-dlp).

$ErrorActionPreference = "Stop"

$RepoRoot = Join-Path $HOME "Documents\Git\public"
$GntoolsScript = Join-Path $RepoRoot "gntools.py"

if (-not (Test-Path -LiteralPath $GntoolsScript)) {
    Write-Host "Error: Could not find $GntoolsScript" -ForegroundColor Red
    Write-Host "Make sure this repository is cloned into: $RepoRoot" -ForegroundColor Yellow
    exit 1
}

function Test-PythonCommand {
    param([string[]]$Cmd)
    try {
        $exe = $Cmd[0]
        $extraArgs = if ($Cmd.Length -gt 1) { $Cmd[1..($Cmd.Length - 1)] } else { @() }
        $out = & $exe @extraArgs --version 2>&1
        if ($LASTEXITCODE -eq 0 -and ($out -match "Python 3\.")) {
            return $true
        }
    } catch {}
    return $false
}

Write-Host "=== gntools Windows Installer ===" -ForegroundColor Cyan

# 1. Detect a working Python 3 command (avoids broken Microsoft Store stubs)
$PythonCmd = $null
if (Test-PythonCommand @("py", "-3")) {
    $PythonCmd = "py -3"
} elseif (Test-PythonCommand @("python")) {
    $PythonCmd = "python"
} elseif (Test-PythonCommand @("python3")) {
    $PythonCmd = "python3"
}

Write-Host "`nChecking dependencies..." -ForegroundColor Cyan
$missing = @()

if ($PythonCmd) {
    Write-Host "  [OK] Python 3 ($PythonCmd)" -ForegroundColor Green
} else {
    Write-Host "  [MISSING] Python 3" -ForegroundColor Yellow
    $missing += "winget install Python.Python.3.12"
    $PythonCmd = "python"
}

foreach ($tool in @(
    @{ Name = "git";    Winget = "Git.Git" },
    @{ Name = "ffmpeg"; Winget = "Gyan.FFmpeg" },
    @{ Name = "yt-dlp"; Winget = "yt-dlp.yt-dlp" }
)) {
    if (Get-Command $tool.Name -ErrorAction SilentlyContinue) {
        Write-Host "  [OK] $($tool.Name)" -ForegroundColor Green
    } else {
        Write-Host "  [MISSING] $($tool.Name)" -ForegroundColor Yellow
        $missing += "winget install $($tool.Winget)"
    }
}

if ($missing.Count -gt 0) {
    Write-Host "`nInstall missing tools using winget:" -ForegroundColor Yellow
    foreach ($cmd in $missing) {
        Write-Host "  $cmd"
    }
}

# 2. Build the PowerShell function block with markers for clean updates
$StartMarker = "# >>> gntools >>>"
$EndMarker   = "# <<< gntools <<<"

$ProfileBlock = @"
$StartMarker
function gntools {
    `$script = Join-Path `$HOME "Documents\Git\public\gntools.py"
    if (-not (Test-Path -LiteralPath `$script)) {
        Write-Error "gntools.py not found at `$script"
        return
    }
    `$cwdFile = [System.IO.Path]::GetTempFileName()
    try {
        $PythonCmd `$script --cwd-file `$cwdFile @args
        if (Test-Path -LiteralPath `$cwdFile) {
            `$newDir = (Get-Content -LiteralPath `$cwdFile -Raw -ErrorAction SilentlyContinue)
            if (`$newDir) {
                `$newDir = `$newDir.Trim()
                if (`$newDir -and (Test-Path -LiteralPath `$newDir -PathType Container)) {
                    Set-Location -LiteralPath `$newDir
                }
            }
        }
    } finally {
        if (Test-Path -LiteralPath `$cwdFile) {
            Remove-Item -LiteralPath `$cwdFile -Force -ErrorAction SilentlyContinue
        }
    }
}
$EndMarker
"@

# 3. Install into both PowerShell 7 and Windows PowerShell 5.1 profiles
$ProfilePaths = @(
    $PROFILE,
    (Join-Path $HOME "Documents\PowerShell\Microsoft.PowerShell_profile.ps1"),
    (Join-Path $HOME "Documents\WindowsPowerShell\Microsoft.PowerShell_profile.ps1")
) | Select-Object -Unique

Write-Host "`nConfiguring PowerShell profiles..." -ForegroundColor Cyan
foreach ($profilePath in $ProfilePaths) {
    if (-not $profilePath) { continue }
    $dir = Split-Path -Parent $profilePath
    if (-not (Test-Path -LiteralPath $dir)) {
        New-Item -ItemType Directory -Force -Path $dir | Out-Null
    }

    $content = if (Test-Path -LiteralPath $profilePath) {
        Get-Content -LiteralPath $profilePath -Raw -ErrorAction SilentlyContinue
    } else {
        ""
    }
    if ($null -eq $content) { $content = "" }

    $pattern = "(?s)$([regex]::Escape($StartMarker)).*?$([regex]::Escape($EndMarker))"
    if ($content -match $pattern) {
        $updated = [regex]::Replace($content, $pattern, $ProfileBlock)
    } else {
        $trimmed = $content.TrimEnd()
        $updated = if ($trimmed) { "$trimmed`r`n`r`n$ProfileBlock`r`n" } else { "$ProfileBlock`r`n" }
    }

    Set-Content -LiteralPath $profilePath -Value $updated -Encoding UTF8
    Write-Host "  Updated: $profilePath" -ForegroundColor Green
}

Write-Host "`nDone! Restart PowerShell (or run '. `$PROFILE') and type 'gntools' anywhere." -ForegroundColor Cyan
