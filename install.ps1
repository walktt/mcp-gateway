# Установка клиента company-mcp и настройка агентов. Шлюз должен быть запущен.
$ErrorActionPreference = "Stop"
$venv = Join-Path $HOME ".company-mcp\venv"
$python = Join-Path $venv "Scripts\python.exe"

if (-not (Test-Path $python)) {
    python -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw "Не удалось создать окружение. Нужен Python 3.10+" }
}
& $python -m pip install --quiet --disable-pip-version-check (Join-Path $PSScriptRoot "client")
if ($LASTEXITCODE -ne 0) { throw "pip install не выполнен" }

& $python -m company_mcp setup
