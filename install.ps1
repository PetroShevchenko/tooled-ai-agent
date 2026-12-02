# Windows counterpart of install.sh: creates .venv and installs the package
# in editable mode with dev and docs extras.
#
#   .\install.ps1
#
# Set $env:PYTHON to use a specific interpreter, e.g. $env:PYTHON = "py -3.12".

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot

function Invoke-Checked {
    $exe, $rest = $args
    & $exe @rest
    if ($LASTEXITCODE -ne 0) { throw "Command failed: $args" }
}

if ($env:PYTHON) {
    $python = $env:PYTHON -split ' '
} elseif (Get-Command py -ErrorAction SilentlyContinue) {
    $python = @('py', '-3')
} else {
    $python = @('python')
}

Invoke-Checked @python -m venv .venv
Invoke-Checked .venv\Scripts\python.exe -m pip install --upgrade pip
Invoke-Checked .venv\Scripts\python.exe -m pip install -e ".[dev,docs]"

Write-Host 'Installed. ' -ForegroundColor Green -NoNewline
Write-Host 'Please activate environment as follows: ' -ForegroundColor DarkGreen -NoNewline
Write-Host '. .\env.ps1 activate' -ForegroundColor Green
