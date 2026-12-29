# ADR 0003: Policy vectors in PostgreSQL with pgvector, one chunk per section

**Status:** Accepted, December 2026 · **Requirements:** FR-M06, assignment 6.3 and 6.5

## Context

The corpus is six short FinOps policies written for this project (tagging, budgets, rightsizing, idle
resources, anomaly response, approvals), about 700 words in total. Answers must cite the document and
section, and questions outside the corpus must be declined. Chunk size must be justified.

## Options for the vector store

| Option | For | Against |
|---|---|---|
| A. Dedicated vector database (Chroma, Qdrant, Weaviate) | Built for vector search, rich filtering | Another container, backup and failure mode for 22 vectors |
| B. FAISS or an in-memory index in the backend | Very fast, no service | Rebuilt on every start; not shared with the agent's tools; nothing to inspect in SQL |
| C. pgvector in the existing PostgreSQL | The assignment's default; one database for everything; metadata filters are plain SQL `WHERE`; transactional | Exact search only at this size (fine for 22 rows); scaling needs an index such as HNSW |

## Options for chunking

| Option | Result on this corpus |
|---|---|
| Fixed 256 or 512 tokens with overlap | Most chunks would hold two or three rules from different sections, so a citation could point at the wrong rule, and the whole corpus is only a few such chunks |
| One chunk per document | Six chunks; retrieval returns the whole policy and the citation cannot name a section |
| One chunk per `## ` section (chosen) | 22 chunks of 15 to 59 words, average 32. Each chunk is one rule with its title, so retrieval and citation work at the level a reader needs |

## Decision

Option C with section chunking. `ai/policy.py` splits each Markdown file on `## ` headings and keeps the
policy title and section name as metadata. Chunks are embedded with the `search_document:` prefix and
questions with `search_query:`, as `nomic-embed-text` expects. Retrieval takes the top 4 by cosine
similarity, optionally filtered to one policy. If the best match is below 0.55 the model is not asked at
all, and the reply is "Not found in the available sources." The model must answer in a JSON schema
(`asks`, `quote`, `covered`, `answer`, `sources`): it first names what the question asks and copies the
sentence that answers it. An answer is declined if it has no valid source number, or if the quote is not
found in a retrieved section. For questions that are not yes/no, a second call with thinking switched on
checks that the quoted sentence answers what was asked, not a neighbouring fact on the same topic. The
index rebuilds itself when the corpus hash changes.

## Consequences

- Measured (docs/ai-evaluation.md): right section retrieved for 28 of 28 covered questions across all
  sets; 16 of 16 unanswerable questions declined and 26 of 28 covered questions answered (29 December
  2026). Before the quote check (22 December) it was 15 of 16 declined and the same 26 of 28 answered.
- Section chunks rely on the policies staying well structured. A long section without sub-headings
  would need a size limit with overlap.
- The 0.55 threshold was tuned on questions written by the same author, so it may be too strict or
  too loose for other people's wording.
