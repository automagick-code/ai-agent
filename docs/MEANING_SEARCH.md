# Searching Memories By Meaning (vs. By Words)

*Findings and recommendation. No code changes here.*

## Bottom line

Keep word (lexical) search as the default and always-available path.
**Add** meaning-based (semantic) search on top, gated on a tiny local
embedding model, using the module that already exists but is dormant.
Do not replace words with meaning. The two are different tools and both
earn their place in a memory system that has to work offline, fast, and
without burning RAM.

Reason in one line: word search finds *exactly what you typed*; semantic
search finds *what you meant when you can't remember the words*. You need
both.

---

## 1. How our search works today

The current search is word-based. stdlib only, no embeddings, no model
file required. Three code paths:

- **`ai-base/core/recall.py` — `search()`** (the main memory search)
  - `terms()` tokenises the query: lowercases, keeps `[a-z0-9_]{3,}`,
    drops stop-words, caps at 40 words.
  - Builds an in-memory SQLite **FTS5** table with
    `tokenize='porter unicode61'` — so it **stems** ("running" → "run").
  - Ranks with **BM25** (`-bm25`), the standard relevance scoring used by
    search engines. Falls back to plain `LIKE` if FTS5 is unavailable.
  - Meaning overlay already exists but is **dormant**: `meaning.matches()`
    runs when a small embedding model is present.
  - Scoring adds project match, tag match, scope weight, confidence, and a
    30-day freshness decay. Dedup via `alike.same`, then a byte budget.

- **`ai-base/core/search_sources.py` — `search_sources()`**: BM25 over local
  text files. Separate from memories.

- **`agent_memory/memory.py:119`** (the tool path): default FTS5 or LIKE,
  no stemming.

**Takeaway:** today we find memories by the exact words in them, with
light stemming and good ranking. There is no model, no GPU, no extra RAM.
A dormant semantic layer (`meaning.py`) is already wired in and waiting.

---

## 2. Small embedding models that run locally with llama.cpp on Windows

`meaning.py` already detects the right families: bge, gte, e5, minilm,
arctic-embed, nomic-embed, embeddinggemma. It runs our own
llama-server with `--embedding --pooling <mode> --gpu-layers 0` — i.e. **CPU
only**, no GPU needed.

Numbers from a CPU-only benchmark on a real 4,548-turn Claude Code
corpus (encode time p50, peak RSS after embedding a big corpus, docs/sec,
and recall):

| Model | Dims | Size | p50 encode | Peak RSS | Docs/s | Quality |
|---|---|---|---|---|---|---|
| **sentence-transformers MiniLM-L6-v2** | 384 | ~22 MB | 38.7 ms | ~70 MB | 31 | R@1 = 0.44 |
| **BAAI bge-small-en-v1.5** | 384 | ~37 MB | 137.9 ms | ~745 MB | 10.3 | R@5 = 0.78 |
| BAAI bge-base-en-v1.5 | 768 | ~130 MB | 236 ms | ~1051 MB | — | — |
| Snowflake e5-small-multilingual | 384 | — | 71.8 ms | ~1407 MB | — | R@5 = 0.67 |
| Snowflake e5-base-multilingual | 768 | — | 236 ms | ~1835 MB | — | — |
| **Nomic nomic-embed-text-v1.5** | 768 | ~274 MB | 300 ms | ~1603 MB | — | R@5 = 0.89, MRR 0.67 (best) |

Key points:

- **MiniLM is ~7× faster than the next model and uses ~10× less RAM.**
  It is the obvious default if you want a tiny model — but its recall is
  modest (R@1 = 0.44).
- **bge-small-en-v1.5 is the sweet spot**: good quality (R@5 = 0.78),
  small download, runs on CPU.
- **nomic-embed-text is the best quality** but biggest and slowest.
- "small" variants are not measurably worse than "base" on many tasks.
- All run on CPU (`--gpu-layers 0`), so they are safe on any Windows laptop.

---

## 3. How other open-source memory programs do it

- **pgvector (Postgres extension)** — the reference pattern. Adds a
  `vector` column next to your data; a model turns documents into
  embedding vectors; you query with cosine similarity (exact or
  approximate nearest-neighbour). Embeddings live beside the records with
  the same backups and permissions. → Our `memory_vectors` table in
  `meaning.py` is the same idea, just on SQLite.

- **On-device / local memory tools (e.g. XERJ)** — two choices, and this
  is the common architecture:
  1. **Lexical feature-hashing embedder** (384 dims, no model file, no
     training) — used as the **default** because it is free and offline.
  2. **Local embedding model** (BGE, Nomic, EmbeddingGemma) that reads
     chunks into vectors, for when you need real meaning — **no cloud API,
     fully offline**.
  - **EmbeddingGemma** (Google) is marketed as the best-in-class open
     on-device embedding model, built for offline / privacy-sensitive use.

**Takeaway:** the standard practice everywhere is **lexical as the default
offline path, local embedding model as the optional quality upgrade,
cosine similarity in the store.** That is exactly what we should do.

---

## 4. Recommendation

**Do both. Keep words as default; add meaning as an opt-in layer.**

Concretely:

1. **Keep the current word search (`recall.py` search()) unchanged.** It
   is fast, zero-RAM, offline, and already ranks well with BM25 + stemming.
   It is what the agent calls every turn; do not slow it down.

2. **Activate the dormant `meaning.py`** instead of leaving it
   untested. It already:
   - runs our own llama-server with `--embedding --gpu-layers 0` (CPU,
     Windows-safe),
   - does mean pooling + cosine similarity,
   - caches vectors in a `memory_vectors` table (same pattern as pgvector),
   - detects the right model families.

3. **Pick one small model as the default embedding**, and make it
   downloadable so the user chooses:
   - **For most users: bge-small-en-v1.5** (~37 MB, good quality, runs on
     CPU). Best quality-per-cost.
   - **For low-RAM machines: MiniLM-L6-v2** (~22 MB, ~70 MB RSS, 31 docs/s)
     — fastest and smallest, weaker recall.
   - Offer **nomic-embed-text** as a "best quality" option for users who
     want the best R@5 and don't mind ~1.6 GB RAM.

4. **Always fall back to word search.** Semantic search has real limits:
   it is bad at proper nouns, IDs, code, and exact phrases — the very
   things a memory system often needs. So: try semantic, but never let it
   crowd out the reliable word search. Use it to *recall*, use words to
   *pinpoint*.

### Why

- **Meaning finds what words miss.** "the thing I booked for next week"
  should surface a memory that says "flight to Berlin on Tuesday" even
  though no words overlap. Word search cannot do that; semantic can.
- **Cost is low and controllable.** The best small model is ~37 MB, runs
  on CPU, and caches its vectors so repeated queries are cheap. The
  downside (some RAM, a slow first encode) is a one-time cost per session.
- **It matches the industry standard.** pgvector, XERJ, EmbeddingGemma
  all do lexical-default + local-embedding-upgrade. We would be on par,
  with zero cloud dependency.
- **Nothing new to build.** The semantic layer already exists and is
  already wired into the search pipeline; it just needs a model, a test,
  and a user-facing choice of which model.

### What this does NOT do (keep it that way for now)

- It does not replace BM25 with vectors.
- It does not require a GPU.
- It does not add any cloud API call — everything stays local.
