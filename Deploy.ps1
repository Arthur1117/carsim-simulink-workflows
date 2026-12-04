[CmdletBinding()]
param(
    [string]$PythonExe,
    [string]$MatlabRoot,
    [string]$CarSimProgram,
    [string]$CarSimDatabase,
    [string]$Workspace,
    [string]$AbsBase,
    [string]$AbsModel,
    [string]$OfficialInstaller,
    [switch]$StartCarSimLicenseManager,
    [switch]$DataOnly,
    [switch]$ConfigureOnly,
    [switch]$NonInteractive
)

$ErrorActionPreference = 'Stop'
if ($env:OS -ne 'Windows_NT' -or -not [Environment]::Is64BitOperatingSystem) {
    throw 'This workflow requires Windows x64.'
}

function Find-Python312 {
    $candidates = @()
    if ($PythonExe) {
        $candidates += @{ Command = $PythonExe; Args = @() }
    } else {
        $launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
        if ($launcher) { $candidates += @{ Command = $launcher.Source; Args = @('-3.12') } }
        if ($env:LOCALAPPDATA) {
            $candidate = Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'
            if (Test-Path -LiteralPath $candidate) { $candidates += @{ Command = $candidate; Args = @() } }
        }
        $python = Get-Command python.exe -CommandType Application -ErrorAction SilentlyContinue
        if ($python -and $python.Source -notlike '*\WindowsApps\python.exe') {
            $candidates += @{ Command = $python.Source; Args = @() }
        }
    }
    foreach ($candidate in $candidates) {
        $cmd = $candidate.Command
        $prefix = $candidate.Args
        $resolved = & $cmd @prefix -c 'import struct,sys; sys.exit(1) if sys.version_info[:2] != (3,12) or struct.calcsize(chr(80)) != 8 else print(sys.executable)' 2>$null
        if ($LASTEXITCODE -eq 0 -and $resolved) { return [string]$resolved }
    }
}

$python = Find-Python312
if (-not $python -and -not $PythonExe) {
    $winget = Get-Command winget.exe -CommandType Application -ErrorAction SilentlyContinue
    if ($winget) {
        Write-Host 'Installing Python 3.12 x64 from Windows Package Manager...'
        & $winget.Source install --exact --id Python.Python.3.12 --source winget --scope user --architecture x64 --accept-package-agreements --accept-source-agreements --silent
        $python = Find-Python312
    }
}
if (-not $python) {
    throw 'Install Python 3.12 x64 from https://www.python.org/downloads/windows/ and retry, or pass -PythonExe with its full path.'
}

$mcp = Join-Path $PSScriptRoot 'mcp'
$venv = Join-Path $mcp '.venv'
$venvPython = Join-Path $venv 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $venvPython)) {
    & $python -m venv $venv
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
& $venvPython -c 'import struct,sys; sys.exit(0 if sys.version_info[:2] == (3,12) and struct.calcsize(chr(80)) == 8 else 1)'
if ($LASTEXITCODE -ne 0) {
    throw 'The project mcp\.venv needs Python 3.12 x64. Move the existing environment aside and retry.'
}
& $venvPython -m pip --disable-pip-version-check install -r (Join-Path $mcp 'requirements.lock.txt')
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$options = @{
    '--matlab-root' = $MatlabRoot
    '--carsim-program' = $CarSimProgram
    '--carsim-database' = $CarSimDatabase
    '--workspace' = $Workspace
    '--abs-base' = $AbsBase
    '--abs-model' = $AbsModel
    '--official-installer' = $OfficialInstaller
}
$deployArgs = @()
foreach ($key in $options.Keys) {
    if ($options[$key]) { $deployArgs += @($key, $options[$key]) }
}
if ($DataOnly) { $deployArgs += '--data-only' }
if ($ConfigureOnly) { $deployArgs += '--configure-only' }
if ($NonInteractive) { $deployArgs += '--non-interactive' }
if ($StartCarSimLicenseManager) { $deployArgs += '--start-carsim-license-manager' }
& $venvPython -X utf8 -u (Join-Path $mcp 'deploy.py') @deployArgs
exit $LASTEXITCODE
