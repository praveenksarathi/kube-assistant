# stop.ps1 — Stop the Kube Assistant application stack

Write-Host "=== Kube Assistant — Stopping ===" -ForegroundColor Cyan

# Stop Docker Compose services via WSL
Write-Host "Stopping Qdrant..." -NoNewline
try {
    wsl -d Ubuntu-24.04 -- bash -c "cd ~/projects/kube-assistant && docker compose down 2>&1" | Out-Null
    Write-Host " OK" -ForegroundColor Green
} catch {
    Write-Host " WARN: Could not stop via WSL" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Note: uvicorn and npm dev server processes must be stopped manually" -ForegroundColor Yellow
Write-Host "      (press Ctrl+C in the respective WSL terminals)" -ForegroundColor Yellow
Write-Host ""
Write-Host "Ollama continues running as a Windows service." -ForegroundColor Gray
Write-Host "To stop Ollama: right-click the system tray icon and select Quit." -ForegroundColor Gray
