# Запуск шлюза на http://127.0.0.1:8000. Окно оставьте открытым.
$ErrorActionPreference = "Stop"
$venv = Join-Path $PSScriptRoot ".venv"
$python = Join-Path $venv "Scripts\python.exe"

if (-not (Test-Path $python)) {
    python -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw "Не удалось создать окружение. Нужен Python 3.10+" }
}
& $python -m pip install --quiet --disable-pip-version-check (Join-Path $PSScriptRoot "gateway")
if ($LASTEXITCODE -ne 0) { throw "pip install не выполнен" }

& $python (Join-Path $PSScriptRoot "gateway\gateway.py")
