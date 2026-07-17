#!/usr/bin/env python3
"""gemma-teach: Chat mit Gemma via Ollama + persistentes Beibringen von Wissen.

Prinzip (ehrliches "Dazulernen" ohne Fine-Tuning):
- Alles, was du dem Modell beibringst, landet in knowledge.json.
- Vor jeder Frage werden die relevantesten gespeicherten Fakten gefunden
  (Embedding-Aehnlichkeit ueber Ollamas /api/embed, mit Wort-Ueberlappung
  als Fallback) und dem Modell als Kontext mitgegeben.
- Erkennt das Skript eine "weiss ich nicht"-Antwort, fragt es dich direkt,
  ob du die richtige Antwort beibringen willst.

Keine externen Abhaengigkeiten - nur Python-Standardbibliothek.

Befehle im Chat:
  /lerne <fakt>     Fakt direkt beibringen
  /wissen           gespeichertes Wissen anzeigen
  /vergiss <nr>     Fakt Nr. loeschen
  /exit             beenden
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

OLLAMA = os.environ.get("OLLAMA_URL", "http://localhost:11434")
MODEL = os.environ.get("GEMMA_MODEL", "gemma4:latest")
FALLBACK_MODEL = "gemma3:latest"
# Kleines dediziertes Embedding-Modell fuer praezises Wissens-Retrieval;
# Chat-Modelle wie Gemma liefern oft keine Embeddings.
EMBED_MODEL = os.environ.get("GEMMA_EMBED_MODEL", "nomic-embed-text")
KNOWLEDGE_FILE = Path(os.environ.get("GEMMA_KNOWLEDGE", Path(__file__).parent / "knowledge.json"))
TOP_K = 5  # wie viele Fakten pro Frage in den Kontext wandern

# Formulierungen, an denen wir "das Modell weiss es nicht" erkennen.
_DONT_KNOW = re.compile(
    r"(wei[ßss]{1,2} (ich )?(es )?nicht|keine informationen|kann ich nicht beantworten"
    r"|i don'?t know|no information|nicht sicher, was|liegt mir nicht vor)",
    re.IGNORECASE,
)


# ---------------------------------------------------------------- Ollama-API

def _post(path: str, payload: dict, timeout: int = 300) -> dict:
    req = urllib.request.Request(
        OLLAMA + path,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read())


def pick_model() -> str:
    """Nimmt MODEL, wenn vorhanden, sonst das Fallback-Modell."""
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=5) as resp:
            names = [m["name"] for m in json.loads(resp.read()).get("models", [])]
    except (urllib.error.URLError, OSError):
        sys.exit(f"Ollama-Server nicht erreichbar unter {OLLAMA}. "
                 f"Bitte zuerst install.ps1 / install.sh ausfuehren.")
    for candidate in (MODEL, FALLBACK_MODEL):
        if any(n == candidate or n.startswith(candidate.split(":")[0] + ":") for n in names):
            return candidate
    sys.exit(f"Weder {MODEL} noch {FALLBACK_MODEL} installiert. Bitte Installer ausfuehren.")


def chat(model: str, messages: list[dict]) -> str:
    data = _post("/api/chat", {"model": model, "messages": messages, "stream": False})
    return data.get("message", {}).get("content", "").strip()


def embed(model: str, text: str) -> list[float] | None:
    """Embedding via Ollama: erst dediziertes Embedding-Modell, dann Chat-Modell.

    None, wenn keines Embeddings liefert (dann greift der Wort-Fallback).
    """
    for m in (EMBED_MODEL, model):
        try:
            data = _post("/api/embed", {"model": m, "input": text}, timeout=60)
            vecs = data.get("embeddings") or []
            if vecs:
                return vecs[0]
        except (urllib.error.URLError, urllib.error.HTTPError, OSError, KeyError):
            continue
    return None


# ------------------------------------------------------------- Wissensbasis

def load_knowledge() -> list[dict]:
    if KNOWLEDGE_FILE.exists():
        return json.loads(KNOWLEDGE_FILE.read_text(encoding="utf-8"))
    return []


def save_knowledge(facts: list[dict]) -> None:
    KNOWLEDGE_FILE.write_text(
        json.dumps(facts, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def teach(model: str, facts: list[dict], text: str) -> None:
    facts.append({
        "fact": text.strip(),
        "embedding": embed(model, text),
        "added": datetime.now(timezone.utc).isoformat(),
    })
    save_knowledge(facts)
    print(f"[gelernt] Fakt #{len(facts)} gespeichert. Ich beruecksichtige ihn ab sofort.")


def _cosine(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def _word_overlap(query: str, fact: str) -> float:
    q = {w for w in re.findall(r"\w+", query.lower()) if len(w) > 3}
    f = {w for w in re.findall(r"\w+", fact.lower()) if len(w) > 3}
    return len(q & f) / max(len(q), 1)


def relevant_facts(model: str, facts: list[dict], query: str) -> list[str]:
    """Findet die TOP_K relevantesten Fakten zur Frage."""
    if not facts:
        return []
    qvec = embed(model, query)
    scored = []
    for f in facts:
        if qvec and f.get("embedding"):
            score = _cosine(qvec, f["embedding"])
        else:
            score = _word_overlap(query, f["fact"])
        scored.append((score, f["fact"]))
    scored.sort(reverse=True)
    return [fact for score, fact in scored[:TOP_K] if score > 0.1]


# -------------------------------------------------------------------- Chat

def build_system_prompt(context_facts: list[str]) -> str:
    base = (
        "Du bist ein hilfreicher Assistent. Wenn du etwas wirklich nicht weisst, "
        "sage ehrlich 'Das weiss ich nicht', statt zu raten."
    )
    if context_facts:
        base += (
            "\n\nDir wurde folgendes Wissen beigebracht. Es ist vertrauenswuerdig "
            "und hat Vorrang vor deinem Trainingswissen:\n- "
            + "\n- ".join(context_facts)
        )
    return base


def main() -> None:
    model = pick_model()
    facts = load_knowledge()
    print(f"gemma-teach - Modell: {model} | Gespeicherte Fakten: {len(facts)}")
    print("Befehle: /lerne <fakt>, /wissen, /vergiss <nr>, /exit\n")

    history: list[dict] = []
    while True:
        try:
            user = input("Du> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user:
            continue

        # -------- Befehle
        if user.lower() in ("/exit", "/quit"):
            break
        if user.lower().startswith("/lerne "):
            teach(model, facts, user[7:])
            continue
        if user.lower() == "/wissen":
            if not facts:
                print("(noch nichts gelernt)")
            for i, f in enumerate(facts, 1):
                print(f"  {i}. {f['fact']}")
            continue
        if user.lower().startswith("/vergiss "):
            try:
                idx = int(user.split()[1]) - 1
                removed = facts.pop(idx)
                save_knowledge(facts)
                print(f"[vergessen] {removed['fact']}")
            except (ValueError, IndexError):
                print("Nutzung: /vergiss <nummer aus /wissen>")
            continue

        # -------- normale Frage: relevantes Wissen einblenden
        context = relevant_facts(model, facts, user)
        messages = [{"role": "system", "content": build_system_prompt(context)}]
        messages += history[-10:]  # kurzes Gespraechsgedaechtnis
        messages.append({"role": "user", "content": user})

        try:
            answer = chat(model, messages)
        except (urllib.error.URLError, OSError) as e:
            print(f"[Fehler] Ollama nicht erreichbar: {e}")
            continue

        print(f"\n{model.split(':')[0]}> {answer}\n")
        history += [{"role": "user", "content": user},
                    {"role": "assistant", "content": answer}]

        # -------- Wissensluecke erkannt? Direkt zum Beibringen anbieten.
        if _DONT_KNOW.search(answer):
            try:
                fix = input("Das Modell weiss es nicht. Richtige Antwort beibringen? "
                            "(Text eingeben oder Enter zum Ueberspringen)\nLehrer> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if fix:
                teach(model, facts, f"Frage: {user} -> Richtige Antwort: {fix}")

    print("Bis bald! Dein beigebrachtes Wissen bleibt in", KNOWLEDGE_FILE.name)


if __name__ == "__main__":
    main()
