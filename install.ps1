# gemma-teach Installer fuer Windows.
# Installiert Ollama (falls noetig), startet den Server und laedt Gemma.
# Ausfuehren:  powershell -ExecutionPolicy Bypass -File install.ps1

$ErrorActionPreference = "Stop"
$Model = if ($env:GEMMA_MODEL) { $env:GEMMA_MODEL } else { "gemma4:latest" }
$Fallback = "gemma3:latest"

function Test-Ollama {
    return [bool](Get-Command ollama -ErrorAction SilentlyContinue)
}

# 1. Ollama installieren, falls es fehlt.
if (-not (Test-Ollama)) {
    Write-Host ">> Ollama wird installiert ..."
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if ($winget) {
        winget install --id Ollama.Ollama -e --accept-source-agreements --accept-package-agreements
    } else {
        Write-Host ">> winget fehlt - lade Installer direkt von ollama.com ..."
        $setup = Join-Path $env:TEMP "OllamaSetup.exe"
        Invoke-WebRequest -Uri "https://ollama.com/download/OllamaSetup.exe" -OutFile $setup
        Start-Process -FilePath $setup -ArgumentList "/S" -Wait
    }
    # PATH der aktuellen Sitzung auffrischen.
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not (Test-Ollama)) {
        throw "Ollama-Installation fehlgeschlagen. Bitte manuell von https://ollama.com installieren."
    }
} else {
    Write-Host ">> Ollama ist bereits installiert."
}

# 2. Server starten, falls er nicht laeuft.
try {
    Invoke-WebRequest -Uri "http://localhost:11434/api/tags" -UseBasicParsing -TimeoutSec 3 | Out-Null
    Write-Host ">> Ollama-Server laeuft bereits."
} catch {
    Write-Host ">> Starte Ollama-Server ..."
    Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden
    Start-Sleep -Seconds 5
}

# 3. Modell laden: erst Wunschmodell, bei Fehlschlag Fallback (z.B. gemma3).
Write-Host ">> Lade Modell '$Model' (das kann je nach Verbindung dauern) ..."
ollama pull $Model
if ($LASTEXITCODE -ne 0) {
    Write-Host ">> '$Model' nicht verfuegbar - versuche Fallback '$Fallback' ..."
    ollama pull $Fallback
    if ($LASTEXITCODE -ne 0) { throw "Kein Gemma-Modell verfuegbar." }
    $Model = $Fallback
}

# 4. Kleines Embedding-Modell fuer das Wissens-Retrieval (optional, ~274 MB).
Write-Host ">> Lade Embedding-Modell 'nomic-embed-text' ..."
ollama pull nomic-embed-text
if ($LASTEXITCODE -ne 0) {
    Write-Host ">> (optional) Embedding-Modell nicht geladen - teach.py nutzt dann den Wort-Fallback."
}

Write-Host ""
Write-Host ">> Fertig! Modell '$Model' ist bereit."
Write-Host ">> Lern-Chat starten mit:  python teach.py"
