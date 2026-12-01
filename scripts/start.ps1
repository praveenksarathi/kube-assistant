# start.ps1 — Start the Kube Assistant application stack
# Run from PowerShell: .\scripts\start.ps1

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot

Write-Host "=== Kube Assistant — Starting ===" -ForegroundColor Cyan
Write-Host ""

# Check Ollama
Write-Host "Checking Ollama..." -NoNewline
try {
    $response = Invoke-WebRequest -Uri "http://localhost:11434/api/tags" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
    Write-Host " OK" -ForegroundColor Green
} catch {
    Write-Host " WARN: Ollama not responding on localhost:11434" -ForegroundColor Yellow
    Write-Host "  Ollama may be using a different address. Check OLLAMA_BASE_URL in .env" -ForegroundColor Yellow
}

# Start Qdrant via Docker Compose (in WSL)
Write-Host "Starting Qdrant..." -NoNewline
try {
    wsl -d Ubuntu-24.04 -- bash -c "cd ~/projects/kube-assistant && docker compose up qdrant -d 2>&1" | Out-Null
    Start-Sleep -Seconds 3
    Write-Host " OK" -ForegroundColor Green
} catch {
    Write-Host " WARN: Could not start Qdrant via WSL" -ForegroundColor Yellow
    Write-Host "  Open WSL and run: docker compose up qdrant -d" -ForegroundColor Yellow
}

# Start backend in WSL (new window)
Write-Host "Starting backend..." -NoNewline
$backendCmd = "cd ~/projects/kube-assistant/backend && source .venv/bin/activate && uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"
Start-Process wsl -ArgumentList "-d", "Ubuntu-24.04", "--", "bash", "-c", $backendCmd
Start-Sleep -Seconds 5

# Check backend health
$backendOk = $false
for ($i = 0; $i -lt 10; $i++) {
    try {
        $r = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/health" -UseBasicParsing -TimeoutSec 2 -ErrorAction Stop
        if ($r.StatusCode -eq 200) { $backendOk = $true; break }
    } catch {}
    Start-Sleep -Seconds 2
}
if ($backendOk) {
    Write-Host " OK" -ForegroundColor Green
} else {
    Write-Host " WARN: Backend not responding yet. It may still be starting." -ForegroundColor Yellow
}

# Start frontend in WSL (new window)
Write-Host "Starting frontend..." -NoNewline
$frontendCmd = "cd ~/projects/kube-assistant/frontend && npm run dev"
Start-Process wsl -ArgumentList "-d", "Ubuntu-24.04", "--", "bash", "-c", $frontendCmd
Start-Sleep -Seconds 3
Write-Host " OK (starting)" -ForegroundColor Green

Write-Host ""
Write-Host "=== Stack started ===" -ForegroundColor Cyan
Write-Host "  Frontend: http://localhost:3000" -ForegroundColor White
Write-Host "  Backend:  http://127.0.0.1:8000" -ForegroundColor White
Write-Host "  API docs: http://127.0.0.1:8000/docs" -ForegroundColor White
Write-Host ""

# Open browser
$open = Read-Host "Open browser? (Y/n)"
if ($open -ne "n" -and $open -ne "N") {
    Start-Process "http://localhost:3000"
}
