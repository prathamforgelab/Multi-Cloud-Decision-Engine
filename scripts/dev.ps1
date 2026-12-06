$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)

Write-Host "Starting Multi-Cloud Decision Engine backend (8000) and frontend (5173)..."

$backend = Start-Process -FilePath "$RootDir\backend\.venv\Scripts\uvicorn.exe" `
  -ArgumentList "app.main:app --reload --port 8000" `
  -WorkingDirectory "$RootDir\backend" -PassThru

$frontend = Start-Process -FilePath "npm" `
  -ArgumentList "run dev" `
  -WorkingDirectory "$RootDir\frontend" -PassThru

try {
  Wait-Process -Id $backend.Id, $frontend.Id
} finally {
  if (!$backend.HasExited) { Stop-Process -Id $backend.Id -Force }
  if (!$frontend.HasExited) { Stop-Process -Id $frontend.Id -Force }
}
