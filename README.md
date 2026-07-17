# gemma-teach

Automatischer Ollama-Installer + Lern-Chat für Gemma: Wenn das Modell etwas
nicht weiß, bringst du es ihm bei — dauerhaft, über eine persistente
Wissensdatenbank.

## Was es macht

1. **Installer** (`install.ps1` für Windows, `install.sh` für Linux/macOS):
   installiert Ollama automatisch, startet den Server und lädt
   `gemma4:latest` (Fallback: `gemma3:latest`, falls Gemma 4 bei dir nicht
   verfügbar ist).
2. **Lern-Chat** (`teach.py`): Chat mit dem Modell. Antwortet es mit
   „das weiß ich nicht", fragt dich das Skript sofort nach der richtigen
   Antwort und speichert sie in `knowledge.json`. Bei jeder künftigen Frage
   werden die relevantesten gespeicherten Fakten automatisch in den Kontext
   des Modells injiziert (Retrieval per Embedding-Ähnlichkeit, Fallback:
   Wort-Überlappung).

**Ehrlicher Hinweis:** Das ist kein Fine-Tuning — Ollama kann Modellgewichte
nicht nachtrainieren. Der Retrieval-Ansatz (RAG) ist der praktikable Weg,
einem lokalen Modell dauerhaft neues Wissen zu geben, und funktioniert sofort,
ohne GPU-Training.

## Installation

**Windows:**
```powershell
powershell -ExecutionPolicy Bypass -File install.ps1
```

**Linux/macOS:**
```bash
chmod +x install.sh && ./install.sh
```

Anderes Modell gewünscht? `GEMMA_MODEL=gemma3:12b ./install.sh`

## Nutzung

```bash
python teach.py
```

```
Du> Wie heißt mein Hund?
gemma4> Das weiß ich nicht.
Das Modell weiss es nicht. Richtige Antwort beibringen?
Lehrer> Mein Hund heißt Rex.
[gelernt] Fakt #1 gespeichert.

Du> Wie heißt mein Hund?
gemma4> Dein Hund heißt Rex.
```

### Befehle im Chat

| Befehl | Wirkung |
|---|---|
| `/lerne <fakt>` | Fakt direkt beibringen (ohne auf eine Wissenslücke zu warten) |
| `/wissen` | alle gespeicherten Fakten anzeigen |
| `/vergiss <nr>` | Fakt löschen |
| `/exit` | beenden |

## Konfiguration

| Umgebungsvariable | Standard | Bedeutung |
|---|---|---|
| `GEMMA_MODEL` | `gemma4:latest` | zu nutzendes/zu ladendes Modell |
| `GEMMA_EMBED_MODEL` | `nomic-embed-text` | Embedding-Modell fürs Wissens-Retrieval |
| `OLLAMA_URL` | `http://localhost:11434` | Adresse des Ollama-Servers |
| `GEMMA_KNOWLEDGE` | `./knowledge.json` | Speicherort der Wissensdatenbank |

`teach.py` braucht nur Python 3.10+ — keine externen Pakete.

## Wie das „Lernen" technisch funktioniert

1. Jeder beigebrachte Fakt wird mit einem Embedding (Ollama `/api/embed`)
   in `knowledge.json` gespeichert.
2. Bei jeder Frage wird die Frage ebenfalls eingebettet; die 5 ähnlichsten
   Fakten (Kosinus-Ähnlichkeit) landen im System-Prompt.
3. Der System-Prompt weist das Modell an, beigebrachtes Wissen gegenüber
   seinem Trainingswissen zu bevorzugen — und Wissenslücken ehrlich
   zuzugeben, damit der Lehr-Dialog ausgelöst wird.
