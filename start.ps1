# Starts the Anarchy routing backend (FastAPI :8077) and frontend (Vite :5173).
# Usage:  powershell -ExecutionPolicy Bypass -File .\start.ps1
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

Write-Host 'Starting backend on http://127.0.0.1:8077 ...' -ForegroundColor Green
$backend = Start-Process -PassThru -WorkingDirectory "$root\backend" `
  -FilePath "$root\backend\.venv\Scripts\python.exe" -ArgumentList 'main.py'

Start-Sleep -Seconds 2
Write-Host 'Starting frontend on http://localhost:5173 ...' -ForegroundColor Green
Push-Location "$root\frontend"
try { npm run dev } finally {
  Pop-Location
  if (-not $backend.HasExited) { Stop-Process -Id $backend.Id -Force }
}
