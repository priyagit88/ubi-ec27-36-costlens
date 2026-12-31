# CostLens AI image: Ollama with both models already downloaded (published to GitHub Container Registry),
# so the assistant and the agent work offline from the first start. Build context is infra/ghcr/ollama.
# The build fails if a pulled model is not the exact version CostLens was tested with.
FROM ollama/ollama:0.40.21

ARG LLM_MODEL=qwen3:1.7b
ARG LLM_MODEL_ID=8f68893c685c
ARG EMBED_MODEL=nomic-embed-text
ARG EMBED_MODEL_ID=0a109f422b47

RUN ollama serve > /tmp/ollama.log 2>&1 & pid=$!; \
    for i in $(seq 1 30); do ollama list > /dev/null 2>&1 && break; sleep 1; done; \
    ollama pull "$LLM_MODEL" && ollama pull "$EMBED_MODEL" && ollama list && \
    ollama list | grep -q "$LLM_MODEL_ID" && ollama list | grep -q "$EMBED_MODEL_ID"; \
    status=$?; kill $pid; wait $pid 2>/dev/null; rm -f /tmp/ollama.log; exit $status

# Same limits as docker-compose.yml: one model and one request at a time, to fit an 8 GB laptop.
ENV OLLAMA_MAX_LOADED_MODELS=1 \
    OLLAMA_NUM_PARALLEL=1 \
    OLLAMA_KEEP_ALIVE=10m
