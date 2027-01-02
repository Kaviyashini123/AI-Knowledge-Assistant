# System architecture

[Back to README](../README.md) · [API reference](api.md) · [Testing and evaluation](evaluation.md)

## 1. Logical architecture

![Local Nexus AI system architecture](diagrams/architecture.png)

Nexus AI separates the browser workspace, HTTP contracts, agent orchestration, document/index operations, and conversation persistence. It is a custom Python implementation: no LangChain, LangGraph or PostgreSQL dependency is required.

| Component | Responsibility |
| --- | --- |
| React workspace | Chat input and streaming render, citations, sidebar history, documents, diagnostics, user preferences |
| FastAPI | Request validation, JSON/SSE responses, document and conversation APIs |
| IntentClassifier | Distinguish general chat, ordinary knowledge queries, explicit document Q&A, document summaries and document listing |
| AgentRouter / ToolRegistry | Prepare the selected response workflow and record intent, tool, routing reason and timing |
| AdaptiveRAG | Retrieve, assess evidence, plan optional recovery, merge evidence and prepare a grounded answer |
| ConversationAgent / ContextResolver | Fetch and resolve recent conversation context, persist complete turns and report memory metadata |
| RAGPipeline | Retrieve chunks from the index and prepare source-aware prompts |
| DocumentIngestionService | Extract text, split chunks, embed and index documents |
| EmbeddingService / GeminiService | Query embedding cache, batching, shared provider client, generation and streaming |
| VectorStore | Persistent ChromaDB collection, cosine search, document metadata and deletion |
| ConversationStore | SQLite transactions, history, listing and cascading message deletion |
| Streaming layer | Typed SSE events, disconnect handling and cancellation checkpoints |

### Deployment boundary

The current validated setup is a Vite development server on port 5173 and FastAPI on 127.0.0.1:8000. A production frontend build exists, but no deployed full-stack endpoint has been verified. In a production setup the browser must reach the same API routes via a correctly configured proxy or equivalent architecture, without buffering the SSE stream.

## 2. Data ingestion

```text
PDF / DOCX / TXT
        |
Validate extension, nonempty file and 10 MB size limit
        |
Assign document ID; save UUID-based filename
        |
Extract text -> chunk text -> Gemini document embeddings
        |
Store vectors, chunk text and metadata in ChromaDB
```

Each indexed chunk contains a document identifier, display name and chunk index. Query embeddings use the retrieval query task type; document embeddings use the retrieval document task type. The configured output dimension is 768. The original uploaded file and index records are kept separately.

The application accepts text-based PDF, DOCX and TXT inputs, not OCR for image-only scans. Deletion removes indexed chunks and attempts to remove the associated original upload. Upload validation and exception handling are implemented, but file-type validation alone is not a content security guarantee.

## 3. Automatic agent workflow

![Intent classification and agent routing through a streamed response and cancellation-aware completion](diagrams/agent-routing.png)

The automatic route is explicitly selected with `mode: "auto"`. If memory is enabled or an existing conversation ID is passed, the conversation agent first prepares the question from up to 10 recent messages. Simple casual messages can skip costly context resolution and intent classification model calls.

| Intent | Action |
| --- | --- |
| `general_chat` | Prepare a general Gemini prompt |
| `list_documents` | Produce a deterministic list from indexed document metadata |
| `document_summary` | Select document content and prepare a summary prompt |
| `document_qa` | Use adaptive RAG, without a general-knowledge fallback |
| `knowledge_query` | Use adaptive RAG; permit a clearly labeled general fallback only when evidence is insufficient |

The manual modes bypass this automatic routing:

- `general`: direct generation without persistent memory or document retrieval.
- `rag`: standard semantic retrieval and document-grounded prompt preparation, not the adaptive evidence-recovery workflow.

Both manual modes support normal JSON responses and streaming.

## 4. Adaptive retrieval and recovery

![Evidence-aware adaptive retrieval flow](diagrams/adaptive-retrieval.png)

The standard retrieval configuration used in the evaluation is top-k = 3 and maximum cosine distance = 0.35. These are development defaults, not universally calibrated confidence thresholds. A smaller distance indicates greater similarity under the configured cosine metric; distance is not a probability that an answer is correct.

1. Generate or reuse a query embedding and search ChromaDB.
2. Evaluate initial evidence as sufficient, partial or insufficient.
3. If evidence is incomplete, the index is nonempty, and recovery is eligible, ask the Recovery Planner for one strategy. If no initial chunks are found, explicit document Q&A can still attempt recovery; ordinary knowledge queries may skip empty recovery.
4. For query rewriting, retrieve one focused query. For query decomposition, batch-embed focused subquestions and retrieve each.
5. Merge by document ID and chunk index. Reassess when newly retrieved chunks expand evidence.
6. Generate a grounded answer, provide a partial answer with explicit missing information, abstain from explicit document Q&A, or use the labeled general fallback for ordinary knowledge queries.

The recovery planner is bounded to one round in the current workflow. Two earlier query-rewriter/decomposer modules are retained in the source tree but are not used by the active recovery path.

Retrieved-source identifiers (e.g. `[S1]`) map to chunks supplied as context. Returned sources can include chunks that are not directly cited by the answer. The LLM is instructed to use relevant citations rather than inventing identifiers, but citations and generated claims still need human verification for consequential use.

## 5. Streaming and cancellation

The frontend POSTs a chat request and consumes SSE events from a response stream. Status events expose user-facing processing stages, delta events carry text fragments, and final events contain sources, metadata and the completion marker.

The backend separates evidence preparation from answer generation and coordinates cancellation with the stream and memory transaction. When a request is disconnected before commit, cancellation checks prevent an incomplete turn from becoming saved history; a new conversation and its first pair of messages are saved atomically. Existing saved turns remain intact. A successful commit before disconnection is not rolled back retroactively.

The frontend Stop action aborts its active browser request, preserves the question for manual restoration, and suppresses stale callbacks. Neither closing a browser stream nor a cancellation token guarantees cancellation of network/provider work that has already begun. The 10 dedicated cancellation tests cover the supported transactional and disconnect scenarios.

## 6. Persistence and privacy

| Location | Content | Behavior |
| --- | --- | --- |
| `uploads/` | Original document files with generated filenames | Local; excluded from Git |
| `chroma_db/` | Document chunks, embeddings and metadata | Persistent local ChromaDB |
| `data/conversations.db` | Conversation IDs, titles, timestamps, message text and roles | Persistent SQLite |
| In-process query cache | Query strings and embeddings | Bounded cache; resets when the process restarts |
| Browser preferences | Local settings and active conversation selection | Local browser state |

Conversation history contains message text, not saved citation objects or agent execution traces. The frontend displays diagnostics for current agent responses. Data stored locally can still be transmitted to Gemini when it is used for embeddings, context resolution, evidence evaluation or generation.

## 7. Design trade-offs

- Custom orchestration makes the routing and recovery path inspectable without another framework dependency, at the cost of implementing the logic and tests explicitly.
- A bounded recovery attempt avoids unbounded LLM/search loops; it may not recover every missing fact.
- Batching query embeddings reduces the number of provider requests but the resulting vector searches still run per query.
- SSE improves perceived responsiveness by revealing progress and delivering text incrementally; it does not eliminate pre-generation retrieval or model latency.
- SQLite and persistent local ChromaDB simplify a single-workspace demo but do not provide multi-tenant authorization or high-availability storage.

## Diagram sources

The included PNG diagrams render directly on GitHub without additional tooling. Editable Graphviz sources are stored alongside them in `docs/diagrams/`. To regenerate a diagram with Graphviz installed:

```powershell
dot -Tpng docs/diagrams/architecture.dot -o docs/diagrams/architecture.png
dot -Tpng docs/diagrams/agent-routing.dot -o docs/diagrams/agent-routing.png
dot -Tpng docs/diagrams/adaptive-retrieval.dot -o docs/diagrams/adaptive-retrieval.png
```
