# Matching engine — decision guide and build plan

How to build the module that takes a student's research interest and ranks professors from our own precomputed data — offline, no API calls at query time.

This is the piece everything else depends on: the `api/` folder can't exist without it, and the frontend can't be built against anything until it has a contract. Today the only "matching" we have is `backend/demo/find_professors.py`, which searches OpenAlex **live** per query. That was right for proving the idea and is wrong for the product: it competes with the enrichment pipeline for the same rate limit, it can't use our verified emails or grounded summaries, and it goes down when OpenAlex throttles us. The matching engine replaces it.

## The one rule

**The pipeline precomputes; query time only reads.** This is already the project's stated architecture (see `backend/README.md`). Anything expensive — fetching, indexing, embedding professor profiles — happens in a batch step and lands in `data/`. At query time we load that index and score. No network.

## Decision tree

Follow this top to bottom. The recommended path is marked ★.

```mermaid
flowchart TD
    A[Start: build the matching engine] --> B{Is professors_summarized.json\nregenerated & reasonably full?\n~100+ high-confidence rows}
    B -- no --> B1[Run the pipeline backfill first.\nRoadmap item 1 — the matcher\nis only as good as its corpus]
    B1 --> B
    B -- yes --> C[★ Step 0: build the golden-query\neval harness FIRST\n~20 real interest queries with\nexpected professors]
    C --> D{Which retrieval approach\nfor v0?}
    D -- "★ zero new deps,\nrepo is stdlib-first" --> E[★ Lexical baseline]
    E --> E1{TF-IDF or BM25?}
    E1 -- "★" --> E2[★ BM25 — handles doc length &\nterm saturation better; it is the\nstandard lexical baseline.\n~60 lines of stdlib Python]
    E1 --> E3[TF-IDF via scikit-learn —\nfine too, but adds a heavy dep\nfor no quality win at this size]
    E2 --> F{Run the eval.\nDoes lexical alone hit your bar?\ne.g. Recall@5 ≥ 0.8}
    F -- yes --> G[Ship it behind the Matcher API.\nWire into api/ and the demo.\nRevisit when eval says so]
    F -- "no — students say 'AI for\nmedicine', papers say 'deep\nlearning diagnostics'" --> H{OK running a local\nembedding model?\n~80–420 MB download,\nCPU is fine at this scale}
    H -- "★ yes" --> I{Which model?}
    I -- "★ default" --> I1[★ all-MiniLM-L6-v2\n384-dim, ~23M params\n≈5x faster than mpnet,\ngood quality, CPU-friendly]
    I -- "quality ceiling" --> I2[all-mpnet-base-v2\n768-dim, best quality of the\nsentence-transformers family,\nslower — fine offline]
    I -- "science-tuned" --> I3[SPECTER2 proximity\ncitation-trained on paper\ntitle+abstracts — strong on the\ndoc side, but queries are\nstudent-speak, not paper-speak.\nTry only if MiniLM disappoints]
    H -- "no — keep the repo light" --> J{Alternatives without\nlocal models}
    J --> J1[API embeddings\nVoyage / OpenAI — pennies at\nthis scale but breaks the $0 rule\nand needs a key at query time]
    J --> J2[LLM query expansion\none Haiku call rewrites the\nstudent interest into academic\nkeywords, then BM25 as-is —\nwe already planned a runtime\nLLM call for drafts]
    I1 --> K[★ Hybrid: BM25 + embeddings\ncombined with Reciprocal Rank\nFusion. Embed profiles in a new\npipeline step; embed only the\nquery at runtime]
    I2 --> K
    I3 --> K
    K --> L{Need a vector database?}
    L -- "★ no" --> L1[★ Correct. At 241 → ~3,500\nprofessors, a NumPy dot product\nover a cached matrix is\nmicroseconds. A vector DB is\npure overhead here]
    L1 --> G
```

Plain-text version of the same decisions, if you're reading this somewhere Mermaid doesn't render:

1. **Corpus first.** If `professors_summarized.json` is stale or thin, run the backfill before building any matcher.
2. **Eval harness before algorithm.** You cannot choose between approaches you cannot measure.
3. **v0 is BM25, written in stdlib.** Zero dependencies, ~60 lines, matches the repo philosophy.
4. **Only if the eval shows lexical missing synonym-gap queries**, add embeddings: `all-MiniLM-L6-v2` by default, `all-mpnet-base-v2` if you want max quality, SPECTER2 only as an experiment.
5. **Combine with Reciprocal Rank Fusion**, don't replace — hybrid beats either alone.
6. **No vector DB.** NumPy over a cached matrix. Revisit only past ~100k documents, which is never for this product.

## Why these choices (the research, briefly)

**BM25 over TF-IDF.** Both are lexical (exact-word) scorers. BM25 adds term-frequency saturation (the 10th occurrence of "quantum" matters less than the 2nd) and document-length normalization, which matters because our profile docs vary a lot in length (a thin medium-confidence row vs. a rich summarized one). It's the standard baseline that dense retrieval papers still compare against. If we ever want a faster/fancier implementation than our stdlib one, [`bm25s`](https://github.com/xhluca/bm25s) is a well-regarded NumPy-based library — but at 241 docs, stdlib is plenty.

**Why lexical alone will eventually fall short.** The core failure mode is vocabulary mismatch: students describe interests in their own words ("building AI that helps doctors"), professors' abstracts use field terms ("convolutional architectures for diagnostic imaging"). No amount of BM25 tuning bridges that; embeddings are the standard fix because they map both into the same semantic space.

**Why `all-MiniLM-L6-v2` as the default embedding model.** Per the [sentence-transformers docs](https://www.sbert.net/docs/sentence_transformer/pretrained_models.html), `all-mpnet-base-v2` is the best-quality general model and MiniLM is ~5× faster at good quality. MiniLM is 384-dimensional and ~23M parameters ([model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)) — it runs comfortably on CPU, which matters because our query-time cost is one embedding of a one-sentence interest. Both were trained on 1B+ general sentence pairs, which is exactly the student-speak ↔ paper-speak bridge we need.

**Why SPECTER2 is the experiment, not the default.** [SPECTER2](https://huggingface.co/allenai/specter2) (Allen Institute for AI) is citation-informed and trained specifically on scientific paper title+abstracts — on paper, a perfect fit for our documents. The catch is the *query* side: it's tuned for paper-to-paper similarity, and our queries are informal student sentences. It's also heavier (base model + task adapters). Worth an eval run precisely because we'll have the harness to measure it.

**Why Reciprocal Rank Fusion for the hybrid.** RRF combines ranked lists without needing to normalize incomparable scores (BM25 scores and cosine similarities live on different scales). Each list contributes `1 / (60 + rank)` per professor; sum and re-sort. It's the default hybrid method in production search engines (Elasticsearch, Azure AI Search) for exactly this reason.

**Why no vector database.** Our corpus is 241 professors today and ~3,500 at full UCI. A 3,500 × 384 float32 matrix is ~5 MB; scoring a query against it is one matrix-vector product — microseconds in NumPy. Vector DBs solve approximate search over millions of vectors; at our scale one adds operational complexity and zero speed.

## Build plan, step by step

### Step 0 — the eval harness (do this first, seriously)

Nothing else in this doc is decidable without it. Create `backend/match/golden.json`:

```json
[
  {
    "query": "machine learning for climate prediction",
    "expected": ["Jane Roe", "Sam Smith"],
    "note": "ESS + one applied-math prof; written by a real 2nd-year"
  }
]
```

15–25 queries. Write them the way students actually type, not the way abstracts read — include vague ones ("something with space"), interdisciplinary ones ("chemistry but with coding"), and specific ones ("nonlinear PDE image denoising"). Get 2–3 real students to contribute; their phrasing will surprise you.

Then `backend/match/eval.py`:

```python
def evaluate(matcher, golden: list[dict], k: int = 5) -> dict:
    """Recall@k and MRR over the golden queries."""
    hits, rr = 0, 0.0
    for g in golden:
        ranked = [m.name for m in matcher.match(g["query"], k=k)]
        if any(e in ranked for e in g["expected"]):
            hits += 1
            best = min(ranked.index(e) for e in g["expected"] if e in ranked)
            rr += 1.0 / (best + 1)
    n = len(golden)
    return {"recall_at_k": hits / n, "mrr": rr / n, "n": n}
```

Every change to the matcher gets judged by this number, not by eyeballing one query.

### Step 1 — the profile document (`backend/match/profile.py`)

Decide what text represents each professor. From `professors_summarized.json` each row gives us: `name`, `department`, `notable.title`, `notable.topics` (≤3), `notable.abstract` (≤900 chars), and for summarized rows `summary.research_summary` / `summary.notable_finding`.

```python
def build_profile(prof: dict) -> str:
    """One weighted text document per professor. Topics and title are
    repeated because they're the highest-signal, lowest-noise fields."""
    n = prof.get("notable") or {}
    s = prof.get("summary") or {}
    parts = [
        prof.get("name"),
        prof.get("department"),
        # Repeat list items, not strings: "a b" * 2 is "a ba b", which glues words.
        *(n.get("topics") or []) * 3,          # weight: x3
        *[n.get("title")] * 2,                 # weight: x2
        s.get("research_summary") or "",
        s.get("notable_finding") or "",
        n.get("abstract") or "",
    ]
    return " ".join(p for p in parts if p)
```

The version in the repo also applies the confidence gating below.

Two policy calls to make here, explicitly:

- **Confidence gating.** Index `high` and `medium` confidence rows. Do *not* index `low` rows' paper text — that's probably a same-name different person, and matching a student to the wrong Cohen's papers is worse than no match. Low/none rows stay findable by name and department only.
- **Field weighting by repetition** is crude but effective for lexical scoring, and it's tunable the moment the eval harness disagrees.

### Step 2 — BM25 baseline (`backend/match/engine.py`)

Pure stdlib, one class, one public method. The API shape matters more than the algorithm — `api/` and the demo will both import this.

```python
import math, re
from dataclasses import dataclass, field

STOP = {"the","a","an","and","or","of","in","on","for","to","with","is",
        "are","i","im","my","about","research","want","interested"}

def tokenize(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP]

@dataclass
class Match:
    name: str
    email: str
    department: str
    confidence: str
    score: float
    matched_terms: list[str]          # the "why" — frontend needs this
    professor: dict = field(repr=False)

class Matcher:
    """BM25 over precomputed professor profiles. No network, ever."""
    K1, B = 1.5, 0.75

    def __init__(self, professors: list[dict]):
        self.profs = professors
        self.docs = [tokenize(build_profile(p)) for p in professors]
        self.avgdl = sum(map(len, self.docs)) / max(len(self.docs), 1)
        self.df = {}                       # term -> doc frequency
        for d in self.docs:
            for t in set(d):
                self.df[t] = self.df.get(t, 0) + 1
        self.N = len(self.docs)

    def _idf(self, t: str) -> float:
        n = self.df.get(t, 0)
        return math.log((self.N - n + 0.5) / (n + 0.5) + 1)

    def match(self, interest: str, k: int = 5) -> list[Match]:
        q = tokenize(interest)
        scored = []
        for prof, doc in zip(self.profs, self.docs):
            tf = {}
            for t in doc:
                tf[t] = tf.get(t, 0) + 1
            s, hit = 0.0, []
            for t in q:
                if t not in tf:
                    continue
                num = tf[t] * (self.K1 + 1)
                den = tf[t] + self.K1 * (1 - self.B + self.B * len(doc) / self.avgdl)
                s += self._idf(t) * num / den
                hit.append(t)
            if s > 0:
                scored.append((s, hit, prof))
        scored.sort(key=lambda x: -x[0])
        return [Match(p["name"], p.get("email",""), p.get("department",""),
                      p.get("confidence",""), s, h, p)
                for s, h, p in scored[:k]]
```

Notes on the shape:

- `matched_terms` is not decoration. "Matched because: *denoising, PDE, imaging*" is what makes a result trustworthy in the UI, and it's free with lexical scoring.
- The full `professor` dict rides along so the caller can render the summary and draft the email without a second lookup.
- Keep `Matcher` free of file I/O; a small `load_matcher()` helper reads the JSON and constructs it. That's what makes it importable from a test, the demo, and the future API equally.

### Step 3 — evaluate, then decide

Run `python -m backend.match.eval`. If Recall@5 clears your bar (0.8 is a reasonable first bar) on real student queries, stop here and wire it in — you've built the product's core in stdlib with zero deps. Look specifically at *which* queries fail: if failures are vocabulary-gap queries ("AI for medicine" missing the ML-for-diagnostics professor), that's the signal for Step 4. If failures are thin-profile professors, the fix is richer profiles (Step 6), not a better algorithm.

### Step 4 — semantic upgrade (only when the eval demands it)

New pipeline step `backend/match/embed_profiles.py`, run offline after summarization:

```python
# pip install sentence-transformers numpy
from sentence_transformers import SentenceTransformer
import numpy as np, json

model = SentenceTransformer("all-MiniLM-L6-v2")
profs = json.load(open("data/professors_summarized.json"))
indexed = [p for p in profs if p.get("confidence") in ("high", "medium")]
emb = model.encode([build_profile(p) for p in indexed],
                   normalize_embeddings=True)          # unit vectors
np.savez("data/professors_index.npz",
         embeddings=emb, names=[p["name"] for p in indexed])
```

`data/professors_index.npz` is generated data: git-ignore it like the other pipeline outputs. At query time, embed *only the query* and combine with BM25 via RRF:

```python
def rrf(rankings: list[list[str]], c: int = 60) -> list[str]:
    """Reciprocal Rank Fusion: merge ranked name-lists without
    normalizing incomparable scores."""
    score = {}
    for ranking in rankings:
        for rank, name in enumerate(ranking):
            score[name] = score.get(name, 0.0) + 1.0 / (c + rank)
    return sorted(score, key=score.get, reverse=True)

# inside Matcher.match, semantic mode:
qv = model.encode([interest], normalize_embeddings=True)[0]
sims = self.embeddings @ qv                # cosine sim, one matmul
dense_ranking = [self.names[i] for i in np.argsort(-sims)[:20]]
final = rrf([bm25_ranking, dense_ranking])[:k]
```

Re-run the eval. Keep the hybrid only if the number moves.

### Step 5 — wire it in

**Status (Dec 2026): the demo is done.** Drafts come from `backend/draft/email_draft.py`, which uses the best matching paper. `api/` is not built yet.

- Replace the OpenAlex search in `backend/demo/find_professors.py` with `load_matcher().match(interest)` — the demo gets faster, offline, and rate-limit-proof, and now shows verified emails and grounded summaries.
- `api/` answers from `data/search.db`, which `backend/match/build_index.py` makes from the professor data. Papers and the word index stay on disk, so 1,700 professors need about 55 MB of memory and 0.1 seconds a search. Both kinds of index in `backend/match/index.py` give exactly the same results.

### Step 6 — the biggest quality lever: widen the profiles

This is a pipeline change, not a matcher change, but it will move the eval more than any algorithm swap: today each professor is represented by **one** paper's title + ≤3 topics + ≤900-char abstract. A professor with 200 papers gets matched on one. The enrichment step already fetches each resolved author's top-25 works and author-level topics — persist the top 5 titles and the full author topic list into the enriched JSON, and the profile document gets 5× richer for zero extra API calls. Do this after the baseline exists so the eval can prove the gain.

**Status (Dec 2026): done, with every usable paper.** The enriched JSON has `papers`: usable papers from the author's 100 most cited of the last seven years, or older ones if there are none. The engine differs from the Step 2 sample: it scores each paper separately and sums each professor's best five. On the original 21 golden queries with 182 professors:

| Indexed | Recall@5 | Coverage@5 (share of expected professors found) |
|---|---|---|
| One paper | 0.67 | 0.34 |
| Top five papers, one document per professor | 0.62 | 0.49 |
| All papers, best five summed | 0.86 | 0.63 |

Adding Biological Sciences (340 professors, all papers) changed both the competition and the right answers, so the golden list now covers biology too. Only the first two rows share a query list and answers:

| Professors | Golden list | Recall@5 | Coverage@5 | MRR |
|---|---|---|---|---|
| 182, Physical Sciences | Original 21 | 0.86 | 0.63 | 0.63 |
| 340, both schools | Original 21 | 0.81 | 0.60 | 0.58 |
| 340, both schools | Same 21, answers updated | 0.81 | 0.59 | 0.58 |
| 340, both schools | Updated 21 plus 5 biology | 0.85 | 0.56 | 0.59 |

The new answers were chosen from UCI pages before looking at engine output, and were not changed afterwards. The five biology queries were written by Claude, not students. That still clears the 0.8 bar without embeddings. The remaining misses are "nonlinear PDE image denoising", "chemistry but with coding", "making new antibiotics" and "using math to understand how cancer grows". Get queries from real students before tuning further, because 26 is few enough to overfit.

### Step 7: related words instead of an embedding model

**Status (Dec 2026): done for other forms of a word. Matching by meaning in general is not.** `backend/match/related_words.txt.gz` (0.2 MB, committed) lists the closest words for about 20,000 words, taken from word vectors with `build_related_words.py`. It needs no packages, model or network when the website runs. "Math" now finds "mathematics" and "melt" finds "melting". Words that are only close in meaning are used when no paper has the student's word at all.

Scores on 340 professors, own words only against each version tried:

| Version | Queries | Recall@5 before | Recall@5 after | Coverage@5 before | Coverage@5 after |
|---|---|---|---|---|---|
| 1. Every related word, loose | 29 held out | 0.83 | 0.69 | 0.60 | 0.49 |
| 2. Every related word, strict | 23 new, held out | 0.83 | 0.78 | 0.71 | 0.70 |
| 3. Other forms only (in use) | All 65 | 0.83 | 0.86 | 0.63 | 0.65 |

Versions 1 and 2 looked better on the queries they were tuned on (0.85 to 1.00, and 0.83 to 0.88) and worse on the ones held out, so they were dropped. Version 3 was chosen after seeing all 65 queries, so **its score is not a held-out one**. It gained "using math to understand how cancer grows" and "making new antibiotics" and lost none. On the 23 newest it changes nothing (0.83 both ways).

Averaging word vectors over a whole paper was also tried and scored far lower alone (0.57) and no better combined. A sentence model such as MiniLM (Step 4) has not been tried. Before trying one, collect queries from real students: every query in `golden.json` has now been seen, and most were written by Claude.

### Step 8: lists of topics and abbreviations

**Status (Dec 2026): done.** The first four real student answers were all short lists of separate topics, not sentences:

- "AI, stock market, geopolitics"
- "ML, neural networks, agentic coding"
- "Nuclear energy, drugs, AI"
- "Propulsion, aerodynamics, fluid dynamics"

What that changed:

- **Each topic is scored on its own**, and the best people for each come first. Added up, one topic hid the others: "AI, stock market, geopolitics" put soil carbon stocks first. A list needs a comma, semicolon or new line, and no filler words.
- **A topic that papers use as a phrase needs all its words.** "Stock market" no longer finds carbon stocks.
- **In a list, a topic with a word no paper has finds nobody**, so "agentic coding" doesn't bring up DNA coding.
- **AI, ML, LLM and NLP stand for the words papers spell out.** "ML" used to find monolayers.

Four answers are too few to score. To check lists more widely, the 12 golden queries of up to three words with no filler were joined into every list of two and three. The share of lists where every topic had an expected professor in the top 5:

| Lists | Before | After |
|---|---|---|
| 66 of two topics | 0.70 | 0.86 |
| 220 of three topics | 0.27 | 0.67 |

The 65 golden queries score exactly as before.

### All 15 schools

**Status (Dec 2026): 1,305 professors, 1,088 with papers.** On the 42 tuning queries, Recall@5 fell from 0.88 with 340 professors to 0.69, because people in the new schools now compete for the top five. Counting only the first two schools' professors within the same results, it is still 0.88. Some newcomers fit and the golden list doesn't know them yet: "how the immune system fights viruses" now gives five immunologists and virologists, and counts as a miss. Others don't fit: "using math to understand how cancer grows" finds people who study how math is taught.

| Change, on the 42 tuning queries | Recall@5 | Coverage@5 | MRR |
|---|---|---|---|
| None | 0.69 | 0.46 | 0.48 |
| Ignore "get", "something", "like" and similar words (in use) | 0.71 | 0.46 | 0.47 |
| Also count papers with only some of the words for less | 0.67 | 0.44 | 0.47 |

The last one helped the cancer query but lost four others, so it was dropped. The filler words were picked after seeing two queries fail on them, one of them held out ("how genes get turned on and off"), so the gain is not a held-out one. Next: add the new schools to the expected answers, from UCI pages and before looking at engine output.

### Full-sentence searches

**Status (Dec 2026): better, not solved.** Everyday words are rare in papers, so BM25 took them for telling ones: "how companies decide what to charge for their products" found electric charge, and "keeping personal data safe on phones" found station-keeping in orbit. Two changes:

- **Everyday words count for 0.3 of other words** (`EVERYDAY` in `text.py`), without being ignored.
- **A professor whose best five papers lack some of the words counts for less** (`ALL_WORDS`). This looks at the five papers together. Doing it paper by paper was tried before and dropped.

To compare settings, 40 new sentence searches were written across all schools before running any of them. Five settings were compared on 20, and the chosen one ran once on the other 20. Claude graded each professor that the settings disagreed on as 0, 1 or 2, from paper titles, without seeing which setting had found them:

| 20 searches kept aside, professors in the top five that differ | Before | After |
|---|---|---|
| Fit well (2) | 4 of 28 | 9 of 28 |
| Don't fit (0) | 19 of 28 | 12 of 28 |

| Golden list, all 1,305 professors | Recall@5 before | after | Coverage@5 before | after |
|---|---|---|---|---|
| 42 tuning | 0.71 | 0.74 | 0.46 | 0.49 |
| 23 held out | 0.83 | 0.78 | 0.69 | 0.65 |

The held-out loss is one search, "growing tiny organs in the lab": Christopher Hughes's papers have only the word "organs", and fell from first to eighth. Searches whose words no paper uses still fail, such as "what ancient greek plays tell us about their society". That needs matching by meaning (Step 4).

## Pitfalls (learned from this repo, not generic)

- **Never call OpenAlex at query time.** The first demo did; that pattern must not come back. Rate limits are already the pipeline's scarcest resource.
- **Don't index low-confidence paper text.** Wrong-person matches are the disambiguation problem re-imported through the back door.
- **Generated index files don't get committed** — same rule as `professors_enriched.json`. Commit the scripts.
- **Keep `anthropic`, `sentence-transformers`, `numpy` out of the roster/enrich path.** The stdlib-only property of the scraping pipeline is worth preserving; new deps belong to the match/summarize layer only.
- **Don't skip Step 0 because it feels like bookkeeping.** Every later decision in this doc ("is lexical enough?", "did hybrid help?", "did wider profiles help?") is unanswerable without it.

## References

- BM25 vs TF-IDF and modern implementations: [bm25s](https://github.com/xhluca/bm25s) ([HF write-up](https://huggingface.co/blog/xhluca/bm25s))
- Model choice: [sentence-transformers pretrained models](https://www.sbert.net/docs/sentence_transformer/pretrained_models.html), [all-MiniLM-L6-v2 card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2)
- Scientific-text embeddings: [SPECTER2 (Ai2)](https://allenai.org/blog/specter2-adapting-scientific-document-embeddings-to-multiple-fields-and-task-formats-c95686c06567), [model](https://huggingface.co/allenai/specter2)
- Lexical vs semantic tradeoffs: [TF-IDF vs embeddings overview](https://pyimagesearch.com/2026/02/09/tf-idf-vs-embeddings-from-keywords-to-semantic-search/)
