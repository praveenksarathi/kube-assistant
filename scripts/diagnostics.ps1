# diagnostics.ps1 — Run all system diagnostic checks

$ErrorActionPreference = "Continue"

function Write-Check {
    param($Name, $Status, $Detail = "")
    $color = switch ($Status) {
        "PASS"    { "Green" }
        "WARN"    { "Yellow" }
        "FAIL"    { "Red" }
        default   { "White" }
    }
    $pad = " " * [Math]::Max(0, 30 - $Name.Length)
    Write-Host "  [$Status]$pad $Name" -ForegroundColor $color
    if ($Detail) {
        Write-Host "         $Detail" -ForegroundColor DarkGray
    }
}

Write-Host ""
Write-Host "=== Kube Assistant Diagnostics ===" -ForegroundColor Cyan
Write-Host ""

# --- Windows / WSL ---
Write-Host "[ Environment ]" -ForegroundColor White

# WSL
try {
    $wslList = wsl --list --verbose 2>&1
    if ($wslList -match "Ubuntu-24.04") {
        Write-Check "WSL2 Ubuntu-24.04" "PASS"
    } else {
        Write-Check "WSL2 Ubuntu-24.04" "FAIL" "Ubuntu-24.04 not found. Run: wsl --install -d Ubuntu-24.04"
    }
} catch {
    Write-Check "WSL2" "FAIL" "WSL not available"
}

# Ollama
try {
    $ollamaVersion = ollama --version 2>&1
    Write-Check "Ollama" "PASS" $ollamaVersion
} catch {
    Write-Check "Ollama" "FAIL" "Not installed or not on PATH"
}

# kind
try {
    $kindVersion = kind version 2>&1
    Write-Check "kind" "PASS" $kindVersion
} catch {
    Write-Check "kind" "WARN" "Not found on Windows PATH (may be in WSL)"
}

# NVIDIA GPU
try {
    $smi = nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv,noheader,nounits 2>&1
    if ($smi -and $smi -notmatch "error") {
        $parts = $smi.Split(",")
        $name = $parts[0].Trim()
        $total = [int]$parts[1].Trim()
        $free = [int]$parts[2].Trim()
        Write-Check "NVIDIA GPU" "PASS" "$name | Total: ${total}MB | Free: ${free}MB"
        if ($free -lt 3000) {
            Write-Check "VRAM headroom" "WARN" "Only ${free}MB free — may not fit qwen3:4b"
        } else {
            Write-Check "VRAM headroom" "PASS" "${free}MB available"
        }
    }
} catch {
    Write-Check "NVIDIA GPU" "WARN" "nvidia-smi not found or no GPU"
}

Write-Host ""
Write-Host "[ Services ]" -ForegroundColor White

# Ollama API
try {
    $r = Invoke-WebRequest -Uri "http://localhost:11434/api/tags" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
    $models = ($r.Content | ConvertFrom-Json).models
    Write-Check "Ollama API" "PASS" "$($models.Count) model(s) available"
} catch {
    try {
        $wslGateway = wsl -d Ubuntu-24.04 -- bash -c "ip route | grep default | awk '{print `$3}'" 2>&1
        $r = Invoke-WebRequest -Uri "http://${wslGateway}:11434/api/tags" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
        Write-Check "Ollama API" "PASS" "Reachable at http://${wslGateway}:11434"
    } catch {
        Write-Check "Ollama API" "FAIL" "Not responding. Check OLLAMA_HOST environment variable."
    }
}

# Backend
try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/health" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
    Write-Check "Backend API" "PASS" "http://127.0.0.1:8000"
} catch {
    Write-Check "Backend API" "FAIL" "Not running. Start with: uvicorn app.main:app in WSL"
}

# Full diagnostics from backend
try {
    $r = Invoke-WebRequest -Uri "http://127.0.0.1:8000/api/v1/system/diagnostics" -UseBasicParsing -TimeoutSec 10 -ErrorAction Stop
    $diag = $r.Content | ConvertFrom-Json
    foreach ($check in $diag.checks) {
        Write-Check $check.name $check.status $check.detail
    }
} catch {
    Write-Check "Backend diagnostics" "WARN" "Backend not available for detailed checks"
}

# Frontend
try {
    $r = Invoke-WebRequest -Uri "http://localhost:3000" -UseBasicParsing -TimeoutSec 3 -ErrorAction Stop
    Write-Check "Frontend" "PASS" "http://localhost:3000"
} catch {
    Write-Check "Frontend" "WARN" "Not running. Start with: npm run dev in WSL"
}

Write-Host ""
Write-Host "=== Diagnostics complete ===" -ForegroundColor Cyan
Write-Host ""
