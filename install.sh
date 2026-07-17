#!/usr/bin/env bash
# gemma-teach Installer fuer Linux/macOS.
# Installiert Ollama (offizielles Skript), startet den Server und laedt Gemma.
set -euo pipefail

MODEL="${GEMMA_MODEL:-gemma4:latest}"
FALLBACK="gemma3:latest"

# 1. Ollama installieren, falls es fehlt.
if ! command -v ollama >/dev/null 2>&1; then
  echo ">> Ollama wird installiert (offizielles Installationsskript) ..."
  curl -fsSL https://ollama.com/install.sh | sh
else
  echo ">> Ollama ist bereits installiert."
fi

# 2. Server starten, falls er nicht laeuft.
if ! curl -fsS --max-time 3 http://localhost:11434/api/tags >/dev/null 2>&1; then
  echo ">> Starte Ollama-Server ..."
  (ollama serve >/dev/null 2>&1 &)
  sleep 5
else
  echo ">> Ollama-Server laeuft bereits."
fi

# 3. Modell laden: erst Wunschmodell, bei Fehlschlag Fallback.
echo ">> Lade Modell '$MODEL' (das kann je nach Verbindung dauern) ..."
if ! ollama pull "$MODEL"; then
  echo ">> '$MODEL' nicht verfuegbar - versuche Fallback '$FALLBACK' ..."
  ollama pull "$FALLBACK"
  MODEL="$FALLBACK"
fi

# 4. Kleines Embedding-Modell fuer das Wissens-Retrieval (optional, ~274 MB).
echo ">> Lade Embedding-Modell 'nomic-embed-text' ..."
ollama pull nomic-embed-text \
  || echo ">> (optional) Embedding-Modell nicht geladen - teach.py nutzt dann den Wort-Fallback."

echo ""
echo ">> Fertig! Modell '$MODEL' ist bereit."
echo ">> Lern-Chat starten mit:  python3 teach.py"
