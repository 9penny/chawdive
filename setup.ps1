param([switch]$Voice)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$python = Join-Path $PSScriptRoot 'env\Scripts\python.exe'
$uv = Get-Command uv.exe -ErrorAction SilentlyContinue
if ($uv) {
    if (!(Test-Path $python)) {
        & $uv.Source venv --no-project --python 3.12 env
        if ($LASTEXITCODE) { throw 'Could not create a Python 3.12 environment.' }
    }
    & $uv.Source pip install --python $python -r requirements.txt
} else {
    if (!(Test-Path $python)) {
        py -3.12 -m venv env
        if ($LASTEXITCODE) { throw 'Install Python 3.12 x64 or uv, then retry.' }
    }
    & $python -m pip install -r requirements.txt
}
if ($LASTEXITCODE) { throw 'Dependency setup failed.' }
if ($Voice) {
    & $python tools\voice_models.py
    if ($LASTEXITCODE) { throw 'Voice model setup failed.' }
}
Write-Host 'Ready. Run .\Practice.cmd to try the practice window.'
