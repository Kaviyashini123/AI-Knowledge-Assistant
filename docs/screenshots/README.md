# Nexus AI — Application screenshots

[Back to project README](../../README.md)

These screenshots are from the running local application. They show actual sample responses and session diagnostics, not design mockups or benchmark averages.

## Workspace

![Dark mode welcome screen with suggested tasks.](01-welcome.webp)

## General Chat

The stateless chat mode generates formatted explanations independently of the document index.

![General Chat explaining computer vision.](02-general-chat.webp)

## Agentic RAG

Automatic mode selects the appropriate workflow and communicates when the retrieved evidence is incomplete.

![Agentic RAG response with partial evidence and inline source references.](03-agentic-rag.webp)

## Conversation memory

A saved conversation includes a follow-up question and a contextual response. History restores text; source cards and execution diagnostics are not persisted with historical turns.

| Initial question and follow-up | Context-dependent answer |
| --- | --- |
| ![Saved conversation and follow-up question.](04-memory-question.webp) | ![Follow-up response containing examples.](05-memory-follow-up.webp) |

## Knowledge Base

Upload PDF, DOCX or TXT documents and view document and indexed-chunk counts.

![Knowledge Base upload workspace with four documents and eight indexed chunks.](06-knowledge-base.webp)

## Document Q&A

The document-only mode returns a source-grounded answer and a list of retrieved chunks' source documents.

![Document Q&A with inline references and source cards.](07-document-qa.webp)

## Agent Insights

Session metrics and response metadata show the selected tool, retrieval activity and adaptive recovery.

![Agent Insights overview displaying one execution and its measured response time.](08-agent-insights.webp)

![Execution pipeline displaying intent classification, semantic retrieval and evidence evaluation.](09-execution-pipeline.webp)

![Adaptive recovery, query rewriting and execution metadata.](10-adaptive-recovery.webp)

![Retrieved source chunks and cosine distances.](11-retrieved-sources.webp)

This sample execution reported partial evidence even after one additional search. Unavailable context or query metadata is displayed as unavailable rather than inferred. The pipeline is reconstructed from returned response metadata; individual stage timings are not recorded. The displayed execution time is one live sample, not a performance guarantee.

## Light theme and settings

![Light-mode settings showing theme choices and AI configuration.](12-light-mode-settings.webp)
