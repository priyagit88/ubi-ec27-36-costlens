# ADR 0002: Local open-weight models through Ollama

**Status:** Accepted, December 2026 · **Requirements:** FR-M06, FR-M07, assignment 6.5, 6.6 and 6.8

## Context

The policy assistant needs an embedding model and a chat model; the Optimisation Agent needs a chat
model that can call tools. The assignment requires the application to work without any paid key, never
to send confidential data to a model, and to start with `docker compose up` on an 8 GB RAM laptop.

## Options

| Option | For | Against |
|---|---|---|
| A. Hosted API (Claude, GPT, Gemini free tiers) | Much better reasoning and tool use, fast | Needs a key; free tiers change and rate-limit; data leaves the machine; a reviewer without a key could not run the AI features |
| B. sentence-transformers in the backend + a separate chat runtime | Good embeddings in-process | Two model runtimes; PyTorch makes the backend image much larger |
| C. Ollama serving a small open-weight chat model and an embedding model | One runtime for both; an HTTP API; models download once into a volume; no key | Small models are slower on CPU and weaker at tool calling and writing |

## Decision

Option C with `qwen3:1.7b` for chat and tool calls and `nomic-embed-text` (768 dimensions) for
embeddings. The model was chosen with a tool-calling test on an 8 GB, CPU-only laptop. Qwen3's thinking
mode is turned off (`LLM_THINK=false`) because it roughly doubled the time without better tool use. The
model names and the server URL are environment variables, so a larger local model or another
Ollama-compatible endpoint can be used without code changes.

## Consequences

- Works offline with no key. Only one model is loaded at a time, to fit in 8 GB.
- Measured on CPU: about 5 to 15 seconds per policy answer and a median of 28 seconds per agent
  recommendation (slowest 34 seconds). The screens show progress while they wait.
- The model's written explanations are sometimes muddled (test report, D5). That is why the action and
  the saving do not come from the model (ADR 0005), and why the explanation is labelled as AI-written.
- When Ollama is down, cost pages keep working, `/health` reports `"ai":"down"`, and the assistant
  answers 503 within seconds.
