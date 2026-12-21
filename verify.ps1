# Run from the project root with PostgreSQL available.
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
Push-Location $PSScriptRoot
try {
    & $python -m pip check
    if ($LASTEXITCODE) { throw 'Python package check failed' }
    Set-Location backend
    & $python -m pytest -q --tb=short --cov=app --cov-branch --cov-report=term-missing
    if ($LASTEXITCODE) { throw 'Backend tests failed' }
    Set-Location ../frontend
    npm.cmd run build
    if ($LASTEXITCODE) { throw 'Frontend build failed' }
    npm.cmd test -- --reporter=list
    if ($LASTEXITCODE) { throw 'Browser tests failed' }
} finally {
    Pop-Location
}
