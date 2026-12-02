# Windows counterpart of env.sh. Dot-source it in the current PowerShell session:
#
#   . .\env.ps1 activate
#   . .\env.ps1 deactivate

param([string]$Action = 'activate')

$env:LITELLM_LOCAL_MODEL_COST_MAP = 'True'

function Show-Usage {
    Write-Host 'Use: ' -ForegroundColor DarkGreen -NoNewline
    Write-Host '. .\env.ps1 [activate|deactivate]' -ForegroundColor Green
}

switch ($Action) {
    'activate' {
        $activate = Join-Path $PSScriptRoot '.venv\Scripts\Activate.ps1'
        if (-not (Test-Path $activate)) {
            Write-Host 'Environment .venv not found. First execute: .\install.ps1' -ForegroundColor Red
            return
        }
        . $activate
        Write-Host 'Virtual environment activated' -ForegroundColor Green
    }
    'deactivate' {
        if (Get-Command deactivate -CommandType Function -ErrorAction SilentlyContinue) {
            deactivate
            Write-Host 'Virtual environment deactivated' -ForegroundColor Green
        } else {
            Write-Host 'Virtual environment is not activated now' -ForegroundColor Yellow
        }
    }
    default {
        Show-Usage
    }
}
