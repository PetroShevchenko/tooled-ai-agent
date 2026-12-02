# Install tooled-ai-agent on Windows with uv.
#
#   powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/PetroShevchenko/tooled-ai-agent/main/scripts/get-tooled.ps1 | iex"
#
# Nothing else is needed: uv is installed if missing, and uv downloads Python 3.11+
# if there is no suitable one on the system. Git is not needed.
#
# Environment variables:
#   TOOLED_REF   branch, tag or commit to install (default: main),
#                e.g. $env:TOOLED_REF = "lesson-05-first-tool"

# The body runs in a script block, so `return` stops the installer
# without closing the user's PowerShell window when piped to `iex`.
& {
    $ErrorActionPreference = 'Stop'

    $Repo = 'PetroShevchenko/tooled-ai-agent'
    $Ref = if ($env:TOOLED_REF) { $env:TOOLED_REF } else { 'main' }
    $Source = "https://github.com/$Repo/archive/$Ref.tar.gz"

    # 1. uv
    $uvCommand = Get-Command uv -ErrorAction SilentlyContinue
    if ($uvCommand) {
        $uv = $uvCommand.Source
    } else {
        Write-Host 'Installing uv...' -ForegroundColor Green
        powershell -ExecutionPolicy ByPass -NoProfile -c 'irm https://astral.sh/uv/install.ps1 | iex'
        $uv = Join-Path $HOME '.local\bin\uv.exe'
        if (-not (Test-Path $uv)) {
            Write-Host 'uv was installed, but uv.exe was not found. Open a new PowerShell window and run this script again.' -ForegroundColor Red
            return
        }
    }

    # 2. tooled-ai-agent
    Write-Host "Installing tooled-ai-agent ($Ref)..." -ForegroundColor Green
    & $uv tool install --python '>=3.11' --reinstall "tooled-ai-agent @ $Source"
    if ($LASTEXITCODE -ne 0) {
        Write-Host 'Installation failed, see the messages above.' -ForegroundColor Red
        return
    }

    # 3. PATH
    $binDir = (& $uv tool dir --bin).Trim()
    if (Get-Command tooled -ErrorAction SilentlyContinue) {
        Write-Host 'Installed. Start the agent with: tooled' -ForegroundColor Green
    } else {
        & $uv tool update-shell *> $null
        Write-Host "Installed to $binDir" -ForegroundColor Green
        Write-Host 'Open a new PowerShell window, then start the agent with: tooled' -ForegroundColor Yellow
    }
    Write-Host "Next: connect a model, see https://github.com/$Repo#pick-a-model"
}
