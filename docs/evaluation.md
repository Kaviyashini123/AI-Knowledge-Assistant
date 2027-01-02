# Testing, evaluation and performance

[Back to README](../README.md) · [Architecture](architecture.md) · [API reference](api.md)

This document records the observed development results, not promised behavior on other datasets or environments.

## 1. Automated backend validation

Final run recorded on Windows, Python 3.12.10, pytest 9.2.0:

| Metric | Result |
| --- | ---: |
| Collected automated tests | 258 |
| Passed | 258 |
| Failed | 0 |
| Runtime of final coverage run | 12.78 s |
| Statement coverage | 95% (rounded) |
| Statements measured | 1,606 |
| Statements covered | 1,527 |
| Statements missed | 79 |
| HTTP integration suite | 31 passed; 55 subtests passed in its dedicated run |
| Streaming cancellation suite | 10 passed |

Representative module coverage from that final report:

| Module | Coverage |
| --- | ---: |
| Adaptive RAG | 100% |
| Agent router | 99% |
| Conversation agent | 97% |
| Evidence evaluator | 100% |
| Recovery planner | 100% |
| Chat endpoint | 100% |
| Stream endpoint | 96% |
| Conversation endpoints | 100% |
| Documents endpoints | 98% |
| Conversation store | 100% |
| RAG pipeline | 100% |
| Gemini, embedding, vector and document services | 100% each |
| Streaming cancellation | 99% |
| Streaming events | 100% |

The two retained legacy query rewriter/decomposer modules were not exercised (0%); their replacement in the active workflow is the Recovery Planner. This is statement coverage, not branch coverage, a security audit, or external model quality certification.

### Test scope

- Unit tests: parsing, chunking, caching, embeddings, evidence evaluation, intent classification, orchestration, tool execution, recovery and storage.
- HTTP integration tests: actual FastAPI routes and request/response contracts, mock external AI/vector services, temporary SQLite and upload data, SSE success/error protocol.
- Cancellation tests: disconnect before delta, during a blocked worker, midway and at persistence; atomic rollback of incomplete/new turns; existing-history preservation; normal successful save and non-streaming compatibility.
- Manual integration: browser streaming, Markdown, citations, Agent Insights, memory, history, three chat modes and Stop/Restore question behavior.

A successful HTTP integration test with a buffered test client does not establish first-token latency or prove real-time delivery. Live browser observations and targeted disconnect tests complement the automated coverage.

To reproduce the automated report from the root:

```powershell
python -m pip install -r requirements-dev.txt
python -m pytest -v
python -m pytest --cov=backend.app --cov-report=term-missing --cov-report=html
```

The generated HTML report is found at `htmlcov/index.html` and is excluded from Git.

## 2. Retrieval evaluation

The retrieval evaluation used 12 questions and a small local knowledge base containing `sample.txt`, `ai_fundamentals.txt` and `ml_fundamentals.txt` (7 indexed chunks in the recorded corpus).

| Metric | Standard retrieval | Unique-document retrieval |
| --- | ---: | ---: |
| Questions | 12 | 12 |
| Expected document found among results (Hit Rate@3) | 100% | 100% |
| Expected document ranked first (Top-1 accuracy) | 91.67% | 91.67% |
| Mean reciprocal rank (MRR) | 0.9583 | 0.9583 |

Eleven expected documents ranked first and one ranked second. Standard retrieval remained the default because unique-document filtering did not improve the reported metrics.

Run the live evaluation after indexing the expected fixtures:

```powershell
python -m tests.evaluation.evaluate_retrieval
```

A valid Gemini key, available model and the expected indexed documents are required. Hit Rate@3 measures whether an expected document appears within the first three returned results; Top-1 checks the first position; MRR averages the reciprocal rank of the first expected document. These results describe this corpus and question set only. They do not measure answer correctness, citation entailment, generalization to larger datasets, or performance on unrelated documents.

## 3. Performance experiments

### Query embeddings

Three query embeddings were generated sequentially and as one batched request in the recorded comparison.

| Method | Elapsed time |
| --- | ---: |
| Sequential | 1.4729 s |
| Batch | 0.4315 s |
| Observed speedup | 3.41× |
| Observed elapsed-time reduction | 70.7% |
| Maximum vector difference, all three queries | 0.00000000 (reported precision) |

A separate single-query cache experiment measured 0.508917 s initially and 0.000007 s on cache hit, with identical vectors. A separate cached three-query batch measured 0.565667 s for initial embeddings and 0.000602 s for the cached request.

The in-process query cache holds up to 256 entries. Batch generation removes duplicate queries, fetches missing vectors together and returns defensive copies. The measurements are one-off local experiments, not a repeated load test. The observed embedding speedup is not equivalent to a 3.41× end-to-end response speedup.

### Adaptive retrieval behavior

In one post-optimization test run with memory disabled:

| Scenario | Response time | Initial -> final status | Recovery |
| --- | ---: | --- | --- |
| What is overfitting? (document-specific) | 4.52 s | Sufficient -> sufficient | None |
| Supervised learning plus inventor/year | 3.92 s | Partial -> partial | Two focused subqueries |
| Chocolate cake recipe, unrelated to uploaded docs | 2.51 s | Insufficient -> insufficient | One rewritten query |

The second example answered the supported definition but did not invent a missing inventor or year; the third correctly indicated insufficient document evidence. An earlier run of the same partial-evidence prompt measured 14.11 s; intermediate and later runs measured 8.00 s and 3.92 s. These are observations at different development stages and cannot isolate the causal effect of a particular optimization.

### Streaming results

| Example | Text chunks | Total elapsed time |
| --- | ---: | ---: |
| General greeting | 2 | 0.72 s |
| General ML explanation, three sentences | 4 | 1.43 s |
| General deep learning explanation, about 150 words | 9 | 3.57 s |
| Manual document Q&A, supervised learning with example | 7 | 2.54 s (backend event timing) |
| Automatic mode, types of machine learning, browser console | 8 | 3.42 s (browser timing) |

These observations show incremental response delivery, not sustained throughput. One earlier raw Gemini request returned provider 503 after some chunks; the application emitted a terminal error event without a successful completion marker. Retry configuration and local error handling improve resilience, but external service failures and quota limits remain possible.

## 4. Frontend build and lint

Final local production build:

| Metric | Result |
| --- | ---: |
| Build status | Successful |
| Vite build time | 2.08 s |
| Main JS bundle | 672.54 kB (211.12 kB gzip) |
| CSS bundle | 28.47 kB (6.30 kB gzip) |
| Oxlint | 0 errors, 5 warnings |

The large-chunk build warning and five lint warnings (two Fast Refresh export warnings, three synchronous-state-in-effect warnings) are recorded honestly and left as future cleanup rather than changing the validated frontend solely to remove warnings.

## 5. Reproducibility and remaining evaluation

Evidence comprises the reported local test outputs, manual integration checks and small retrieval benchmark gathered during development. No independent external audit or broad production test is claimed.

Future improvements could include a larger and more diverse annotated retrieval corpus, answer/citation correctness evaluation, repeated latency measurements with p50/p95, concurrent load tests, and a clean-machine dependency-lockfile installation check. Public deployment also requires access-control and security review.
