# Searching Memories by Meaning vs. by Words

**Date:** 2026-12-16
**Status:** research only — no code was changed (as requested).
**Goal:** decide whether to add meaning-based (semantic/embedding) search, or stay with the current word-based search.

---

## 1. Short answer

**Stay with word-based search for now. Do not add embeddings.**

Your search is already strong enough for the workload this app has. The main
recall path (`recall.py`) uses stemmed BM25 with a good custom scoring function —
it already handles plurals, synonyms-via-lemmas, freshness, confidence, project
ownership, and near-duplicate removal. Adding embeddings would cost real
memory/CPU on every write, add a third-party dependency and a model file, and
give you **semantic recall you will barely notice** because (a) the memories are
short (one line, one fact) and (b) the queries are short too.

Where embeddings *would* earn their keep: paraphrase recall ("the printer bug"
finding "our driver isn't installed") and cross-language / cross-phrasing
search. If those ever become real problems, the right move is a **hybrid** — keep
BM25 as the default and add a small embedding index alongside it for hard
queries. See section 5.

---

## 2. How your search works now

Your code has **three** search functions. Only two of them run in the app.

### 2.1 `ai-base\core\recall.py::recall.search()` — the real one (used)

- **Line 60–91.** This is the primary recall path, called from:
  - `ai-base\core\items.py:172-173` — the `memory_search` tool (`#32` lookups and text search).
  - `ai-base\core\promptbuild.py:29` — feeds relevant saved memories into the agent prompt.
- **How it works:**
  1. `terms()` (line 20–21) splits the query into unique lowercase words of length ≥ 3, drops a stopword list (`_SKIP`, line 14–16), capped at 40 words.
  2. It pulls candidate memory rows from SQLite, filters by scope visibility (`_seen`, line 24–31), then builds **its own temporary in-memory FTS5 table** per call (line 37–38):
     ```
     fts5(value, tags, tokenize='porter unicode61')
     ```
     `porter unicode61` is a **stemmer** — `running`/`ran`/`runner` all map to `run`. This is the only place in the codebase that uses a stemmer; `search.py` and `db.py` use default tokenization (no stemming).
  3. Ranks by **BM25** (`-bm25(t, 1.0, 2.0)`, line 41).
  4. Wraps BM25 in a **custom score** (line 74–78): `2×BM25 + project-ownership bonus + scope weight + keyword-tag match + confidence + freshness (1/(1+age/30))`.
  5. **Deduplicates** near-identical results via `alike.same` (line 81–86), so two memories that say the same thing don't both come back.
  6. Caps by count (`limit`) **and** by bytes (`chars`), so a reply can't balloon.
- **Strengths:** stemming, BM25 relevance ranking, freshness, confidence, dedup, size budget. This already does ~80% of what "semantic" search does for short factual memories.
- **Weakness:** still a **word match**. It finds memories sharing *words* with the query, not ones with the same *meaning*. "Printer is on USB" will not match a query "my printer won't connect."

### 2.2 `agent_memory\memory.py::memory_search()` — the tool path (used)

- **Line 119.** Used by the `memory_search` tool (`agent_memory\tools.py:215`).
- **How it works:** uses the persisted FTS5 index `memories_fts` (built in `db.py:24`, synced by triggers) when `db.HAS_FTS5` is true, otherwise falls back to a `LIKE '%query%'` on `key`/`value`. Filters by scope (global/project/goal/task) + active + non-expired, ordered by scope specificity then newest.
- **Note:** FTS5 here uses **default tokenization (no stemming)** — unlike `recall.py`. So "running" won't match "run" here. This is a small but real gap: the tool path is weaker than the prompt-feed path.

### 2.3 `agent_memory\search.py::search_all()` — dead code (not used)

- **Line 10.** Pure **word matching**: splits into unique lowercase words, builds a `LIKE %word%` OR-clause per table (tasks `title`/`result_summary`, events `summary`, memories `value`), ranks by count of unique words matched then newest, capped at `limit`. No stemming, no BM25, no dedup.
- **Live callers: none.** Only used by `ai-base\_debug.py` and `ai-base\tasks\test_search.py`. It is **not** in the running app's call path. Safe to leave as-is or delete.

### 2.4 Summary table (confirmed in code)

| Function | Path | Engine | Stemmer | Used in app? |
|---|---|---|---|---|
| `recall.search` | `ai-base\core\recall.py:60` | temp FTS5 + BM25 | **Yes** (`porter`) | **Yes** (items.py, promptbuild.py) |
| `memory_search` | `agent_memory\memory.py:119` | FTS5 / LIKE | No | **Yes** (tools.py:215) |
| `search_all` | `agent_memory\search.py:10` | LIKE | No | **No** (dead) |

**Bottom line: you have no embedding / meaning search anywhere. Everything is word-based.** The DB has no vector columns; the app is stdlib-only (no numpy/vectordb).

---

## 3. What "search by meaning" would take (models that run locally)

Embedding = turning text into a list of numbers (a vector). Two texts with the
same meaning get close vectors; search = nearest-neighbor in that space. To run
this locally on Windows you need a small embedding model + a runner. The
runner that fits your stack (llama.cpp, `.gguf`) is **`llama.cpp`'s
`embed` CLI** (`llama embeddings`), or **`llama.cpp` Python bindings** /
**`py-stargate`**.

### 3.1 Recommended small embedding models (`.gguf`, llama.cpp)

| Model | Size | Vec dim | Notes |
|---|---|---|---|
| **Nomic-Embed** (`nomic-embed-text-v1.5.gguf`) | ~274 MB | 768 | Purpose-built for retrieval. Great quality/size. The go-to for local RAG. |
| **BGE-small-v1.5** (`bge-small-en-v1.5.gguf`) | ~130 MB | 384 | Very light, fast, decent quality. Good for weaker PCs. |
| **MTEB-small** / `ms-macro` small variants | 50–200 MB | 384–512 | Smaller still; fine for tiny corpora. |
| **all-MiniLM-L6-v2** | ~90 MB | 384 | Not a `.gguf` by default (needs ONNX + `sentence-transformers`); best if you can accept a non-llama.cpp dependency. |

> **Source caveat:** I could not reach the web in this environment, so model
> names/size/dim figures above are from general knowledge and should be
> **verified** before committing (check https://huggingface.co and
> https://github.com/ggml-org/llama.cpp for current `.gguf` builds). They are
> the models this is based on, not freshly confirmed versions.

### 3.2 Memory & speed cost

- **RAM:** a model sits in RAM when loaded — Nomic ~275 MB, BGE-small ~130 MB, MiniLM ~90 MB. Your PC (RTX 3060 12 GB, 32 GB RAM) handles all of these with room to spare. It can even run on CPU; the GPU helps batch loads.
- **Speed:** a single short text → 768-dim vector is fast (tens of ms on CPU for these tiny models; faster on your GPU). The **real cost is not per-query latency — it's indexing every memory**.
- **The catch — you index on every write, not every search.** `recall.py` builds its index fresh per read (line 37–38) so it's never stale. With embeddings you must **write the vector every time a memory is saved** (and update/delete it on supersed/archive). Your `items.py::_close()` path is where this would go. For a small memory store this is cheap; the cost matters only if memories grow to many thousands.

### 3.3 What this adds to your stack

- A **new dependency** (llama.cpp bindings or the embed CLI) — your whole `agent_memory` package is stdlib-only by design (see memory #18). That's a real cost for this project.
- A **model file** to ship/distribute (275 MB for Nomic) — adds to repo/download size. You said "don't change code," but this is the cost to budget for.
- **Vectors stored in the DB** — you'd add a vector column (or a side table) to `memories`. Note memory #53: never edit `memory.db` directly; adding columns is a schema change that must survive migrations.

---

## 4. How other open-source memory / vector projects do it

- **Chroma** — popular for RAG. Stores vectors + metadata; does exact or approximate (HNSW) nearest-neighbor search. Ships a small built-in embedding function (or connects to OpenAI). Good for: people who want semantic search with little setup.
- **Qdrant / Weaviate / Milvus** — dedicated vector databases. Use **HNSW** (Hierarchical Navigable Small World) graphs for fast approximate nearest-neighbor, plus IVF/PQ for large sets. Meant to scale to millions of vectors — overkill for a single-user agent's memory.
- **LangChain "VectorStores"** — a wrapper layer; points at Chroma/Qdrant/pgvector/OpenAI. The pattern they enforce: **chunk text → embed → store → top-k cosine similarity → re-inject context.**
- **Mem0** — memory specifically for agents. **Hybrid search:** combines keyword (BM25/keyword) with vector (semantic) recall, then merges/reranks. This is the model worth copying — it treats keyword and semantic search as **complementary**, not rival.
- **Zep** — long-term agent memory, also uses hybrid (keyword + vector) and keeps a graph of entities.
- **Standard RAG pipeline** — retrieve top-k vectors by **cosine similarity**, then pass them to the LLM as context.

### What to borrow
The useful idea is not "embeddings instead of words" but **hybrid**: keep your BM25/keyword recall as the fast default, and add an embedding index for the queries keyword search misses. **Mem0's hybrid approach** is the cleanest template.

---

## 5. Recommendation

**Do not switch to embeddings. Stay with word-based search.** Reasons:

1. **Your current recall is already strong.** `recall.py` has stemming (BM25), freshness, confidence, project ownership, near-duplicate dedup, and a byte budget. For short one-line factual memories — which is what you store — word recall with stemming covers most real cases.
2. **The payoff is small for short texts.** Semantic search shines when meaning ≠ shared words. Your memories are single facts; your queries are short. The "printer on USB" vs "printer won't connect" case exists but is rare, and BM25+stemming + good keywords already handles the common overlaps.
3. **Cost is real for this app's design.** Adding a dependency, a ~275 MB model file, and per-write vector indexing fights the stdlib-only, zero-dependency design you deliberately built. On a non-coder's machine, shipping a huge model is a burden.
4. **You don't need a vector DB.** Qdrant/Weaviate/Milvus are overkill for a single-user store you can fit in one SQLite table.

**If you later decide the paraphrase gap hurts, do this (hybrid, not a rewrite):**

- Keep `recall.py` BM25 as the default path (unchanged).
- Add a **side table** `memories_emb(id, vec)` and a **write-time** hook in `items.py` (or `memory_write`) to compute a vector for each new/updated memory with the llama.cpp embed CLI or bindings. Pick **BGE-small** (~130 MB) for a light first step, or **Nomic-Embed** for best quality.
- In search: run keyword recall first (as now); if it returns few/no results, fall back to the embedding index (top-k cosine) and merge. This is exactly the **Mem0 hybrid** pattern.
- Verify the model names/sizes before committing (web was unreachable, so treat section 3.1 figures as unverified).

**Concrete next step (still no code change):** create a throwaway test memory, write a tiny script that runs it through the llama.cpp `embed` command for two near-phrases, and eyeball whether "won't connect" ranks near "printer on USB." One experiment decides it — no rewrite needed.

---

## 6. Files referenced

- `ai-base\core\recall.py` (lines 20–91) — live recall path, the one that matters.
- `ai-base\core\items.py` (lines 164–178) — the memory tool that calls `recall.search`.
- `ai-base\core\promptbuild.py` (lines 27–32) — feeds recall results into the prompt.
- `agent_memory\memory.py` (lines 119–170) — `memory_search` tool, FTS5/LIKE.
- `agent_memory\search.py` (lines 10–127) — dead word-LIKE search, no live callers.
- `agent_memory\db.py` (lines 20–48, 84–192) — builds/maintains `memories_fts`.
- `ai-base\core\items.py::_close()` (referenced) — where a per-write vector hook would go.
