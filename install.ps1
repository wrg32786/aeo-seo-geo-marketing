# Organic Discovery installer for Windows PowerShell 5.1 and PowerShell 7.
#
#   irm https://raw.githubusercontent.com/wrg32786/aeo-seo-geo-marketing/main/install.ps1 | iex
#   .\install.ps1 [-Dir PATH] [-Ref TAG_OR_BRANCH] [-Uninstall]
#
# It clones this repository into a skills folder and runs the doctor. It
# installs no Python packages and changes no profile or PATH.
# The function wrapper (so a cut-off download runs nothing) follows install.ps1
# in AgriciDaniel/claude-seo (MIT License).

function Install-OrganicDiscovery {
    param(
        [string]$Dir = $(if ($env:OD_DIR) { $env:OD_DIR } else { Join-Path $HOME '.claude\skills\organic-discovery' }),
        [string]$Ref = $(if ($null -ne $env:OD_REF) { $env:OD_REF } else { 'main' }),
        [switch]$Uninstall
    )

    # Native commands are checked through $LASTEXITCODE. 'Stop' would turn any
    # stderr line from git into a terminating error on Windows PowerShell 5.1.
    $ErrorActionPreference = 'Continue'
    $Repo = if ($env:OD_REPO_URL) { $env:OD_REPO_URL } else { 'https://github.com/wrg32786/aeo-seo-geo-marketing.git' }

    # Only ever touch a folder that is this skill.
    function Test-Ours([string]$Path) {
        $skill = Join-Path $Path 'SKILL.md'
        if (-not (Test-Path -LiteralPath $skill)) { return $false }
        return [bool](Select-String -LiteralPath $skill -Pattern '^name: organic-discovery\s*$' -Quiet)
    }

    if ($Uninstall) {
        if (-not (Test-Path -LiteralPath $Dir)) { Write-Host "Nothing installed at $Dir"; return 0 }
        if (-not (Test-Ours $Dir)) { Write-Host "Refusing to remove ${Dir}: it is not an Organic Discovery install."; return 1 }
        Remove-Item -LiteralPath $Dir -Recurse -Force -ErrorAction Stop
        Write-Host "Removed $Dir"
        return 0
    }

    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Write-Host 'git is required and was not found. Install Git for Windows first.'; return 1 }

    # Find Python 3.11 or newer. The py launcher is tried first because the
    # bare "python" name can be the Microsoft Store stub.
    $Python = $null
    $PythonArgs = @()
    foreach ($candidate in @(@('py', '-3'), @('python'), @('python3'))) {
        $exe = $candidate[0]
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        $extra = @()
        if ($candidate.Count -gt 1) { $extra = $candidate[1..($candidate.Count - 1)] }
        try {
            & $exe @extra -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' | Out-Null
            if ($LASTEXITCODE -eq 0) { $Python = $exe; $PythonArgs = $extra; break }
        } catch { }
    }
    if (-not $Python) { Write-Host 'Python 3.11 or newer is required and was not found. Install it from python.org.'; return 1 }

    if (Test-Path -LiteralPath $Dir) {
        if (-not (Test-Ours $Dir) -or -not (Test-Path -LiteralPath (Join-Path $Dir '.git'))) {
            Write-Host "Refusing to overwrite ${Dir}: it exists and is not a git clone of Organic Discovery."
            Write-Host 'Move it away, or choose another folder with -Dir.'
            return 1
        }
        Write-Host "Updating $Dir"
        & git -C $Dir fetch --quiet --tags origin | Out-Host
        if ($LASTEXITCODE -ne 0) { Write-Host 'git fetch failed.'; return 1 }
        if ($Ref) {
            & git -C $Dir checkout --quiet $Ref | Out-Host
            if ($LASTEXITCODE -ne 0) { Write-Host "git checkout $Ref failed."; return 1 }
        }
        & git -C $Dir pull --quiet --ff-only | Out-Host
        if ($LASTEXITCODE -ne 0) { Write-Host "Not on a branch that can fast-forward; left at $Ref." }
    } else {
        # Clone to a temp folder first so a failed download leaves nothing behind.
        # Beside the target, not in %TEMP%: Windows PowerShell 5.1 cannot move a folder across drives.
        $Dir = [System.IO.Path]::GetFullPath($Dir)
        $Parent = Split-Path -Parent $Dir
        if ($Parent -and -not (Test-Path -LiteralPath $Parent)) { New-Item -ItemType Directory -Path $Parent -Force -ErrorAction Stop | Out-Null }
        $Tmp = $Dir + '.tmp-' + [System.Guid]::NewGuid().ToString('N')
        try {
            Write-Host "Downloading Organic Discovery $Ref"
            if ($Ref) { & git clone --quiet --branch $Ref $Repo $Tmp | Out-Host } else { & git clone --quiet $Repo $Tmp | Out-Host }
            if ($LASTEXITCODE -ne 0) { Write-Host 'git clone failed. Nothing was installed.'; return 1 }
            if (-not (Test-Ours $Tmp)) { Write-Host 'The download is not an Organic Discovery checkout. Nothing was installed.'; return 1 }
            Move-Item -LiteralPath $Tmp -Destination $Dir -ErrorAction Stop
        } finally {
            if (Test-Path -LiteralPath $Tmp) { Remove-Item -LiteralPath $Tmp -Recurse -Force -ErrorAction SilentlyContinue }
        }
    }

    Write-Host "Installed at $Dir"
    $Cli = Join-Path $Dir 'scripts\od.py'
    & $Python @PythonArgs $Cli doctor | Out-Host
    $DoctorExit = $LASTEXITCODE
    $Shown = (@($Python) + $PythonArgs) -join ' '
    Write-Host ''
    Write-Host 'Next:'
    Write-Host "  $Shown `"$Cli`" site https://your-site.example --output .\od-audit"
    Write-Host '  In Claude Code, ask: "Use Organic Discovery to audit https://your-site.example"'
    Write-Host "Uninstall: & `"$(Join-Path $Dir 'install.ps1')`" -Uninstall"
    return $DoctorExit
}

$code = Install-OrganicDiscovery @args
if ($code -is [array]) { $code = $code[-1] }
# Set an exit code only when run as a script file. Under "irm | iex" an exit
# would close the user's terminal.
if ($PSCommandPath -and $code -is [int] -and $code -ne 0) { exit $code }
