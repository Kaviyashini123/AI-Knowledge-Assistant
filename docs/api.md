# API reference

[Back to README](../README.md) · [Architecture](architecture.md) · [Testing and evaluation](evaluation.md)

Backend base URL in development: `http://127.0.0.1:8000`. For the running application, use FastAPI's interactive docs at `http://127.0.0.1:8000/docs` and its schema at `/openapi.json`. The examples below use the validated local route layout; no authentication is currently implemented.

## 1. Service routes

| Method | Route | Successful response |
| --- | --- | --- |
| GET | `/` | Welcome message and `status: "running"` |
| GET | `/health` | `status: "healthy"` and service name |

The health response confirms that the web service responds; it does not independently check Gemini credentials or quota.

## 2. Chat

**POST `/api/chat`** returns a full JSON response. **POST `/api/chat/stream`** returns an SSE stream for the same chat modes.

### Request parameters

| Field | Type | Behavior |
| --- | --- | --- |
| `message` | string, required | 1–10,000 characters; whitespace-only values are rejected |
| `mode` | `"auto"`, `"general"`, `"rag"`, or null | Required explicitly for streaming; optional for JSON chat |
| `enable_memory` | boolean | Defaults to false |
| `conversation_id` | string or null | Existing saved conversation ID, max 100 characters |
| `use_knowledge_base` | boolean | Legacy JSON-chat routing option, defaults to true |

If JSON chat omits the mode, memory or an existing conversation ID selects automatic mode; otherwise the legacy option selects RAG (true) or general (false). Enabling memory or providing any conversation ID requires automatic mode. An existing conversation ID implies memory even if `enable_memory` is false.

### Request example

```json
{
  "message": "According to my documents, what is supervised learning?",
  "mode": "auto",
  "enable_memory": true
}
```

The first successful memory-enabled response returns a new conversation ID. Pass that ID in a follow-up request to continue the same conversation.

### JSON response fields

| Field | Meaning |
| --- | --- |
| `answer` | Generated text or deterministic tool response |
| `model` | Configured generation model identifier |
| `sources` | Retrieved source descriptors |
| `retrieved_chunks` | Number of chunks provided by the selected workflow |
| `mode` | Executed chat mode |
| `conversation_id` | Conversation ID or null |
| `agent_metadata` | Automatic agent diagnostics or null |
| `memory_metadata` | Context resolution and history diagnostics or null |

A source has `citation_id`, `document_name`, `document_id`, `chunk_index` and `distance`. Citation IDs are response-scoped. A source list describes retrieved context and is not a list of independently verified claims.

Agent metadata includes request ID, intent, tool used, status, execution time, routing reason, best distance where available, and optional retrieval metadata. Retrieval metadata includes initial/final evidence status, reason, supporting chunk IDs, chunk counts, retry count, additional searches, strategy, rewritten query and subqueries. Memory metadata contains original/resolved questions, whether context was used, history-message count, resolution reason, new-conversation flag and total execution time.

### Standard response errors

| HTTP status | Typical condition |
| --- | --- |
| 400 | Blank message or incompatible memory mode |
| 404 | Conversation not found |
| 422 | Invalid or missing request fields |
| 429 | Gemini usage/rate limit |
| 503 | Retryable provider failure after applicable SDK retries |
| 502 | Other provider or unexpected backend failure |

Error bodies carry a `detail` message. Provider errors are mapped to user-facing messages instead of returning raw provider diagnostics.

## 3. Streaming protocol

The stream uses `text/event-stream`. Each event consists of an `event:` line and a JSON `data:` line, followed by a blank line. POST is used so that the request can include JSON; the browser client reads the Fetch response body, rather than using the GET-only EventSource interface.

| Event | Data fields |
| --- | --- |
| `start` | `request_id`, `mode` |
| `status` | `stage`, `message` |
| `delta` | `text` |
| `sources` | `sources` array |
| `metadata` | `model`, `mode`, `retrieved_chunks`, `agent_metadata`, `memory_metadata` |
| `done` | `request_id`, `execution_time_ms`, `conversation_id` |
| `error` | `message`, `code`, `retryable` |

Illustrative successful stream (values simplified):

```text
event: start
data: {"request_id":"example","mode":"general"}

event: status
data: {"stage":"generation","message":"Generating your response..."}

event: delta
data: {"text":"Hello"}

event: delta
data: {"text":"! How can I help?"}

event: sources
data: {"sources":[]}

event: metadata
data: {"model":"configured-model","mode":"general","retrieved_chunks":0,"agent_metadata":null,"memory_metadata":null}

event: done
data: {"request_id":"example","execution_time_ms":1000,"conversation_id":null}

```

Clients concatenate text deltas, use stage events for progress and read final metadata on completion. Treat `done` as successful completion and `error` as a terminal failure, even if HTTP initially returned 200. An interrupted/disconnected stream may end without either terminal event. Do not treat a missing terminal event as success. Do not automatically append a fresh retry to an interrupted partial answer.

The stream validation itself returns normal HTTP errors (400/422) before streaming begins. Streaming after response headers uses SSE error codes such as `rate_limit`, `provider_unavailable`, `provider_configuration_error`, `provider_error`, `conversation_not_found` or `stream_error`.

### PowerShell streaming example

Run against the local backend. This example creates a temporary UTF-8 JSON file and deletes it afterwards.

```powershell
$path = Join-Path $env:TEMP "nexus-example-$([guid]::NewGuid().ToString('N')).json"
$payload = @{
    message = "Explain machine learning in three sentences."
    mode = "auto"
    enable_memory = $false
} | ConvertTo-Json
[IO.File]::WriteAllText($path, $payload, [Text.UTF8Encoding]::new($false))
try {
    curl.exe -N -sS --max-time 120 `
        -X POST "http://127.0.0.1:8000/api/chat/stream" `
        -H "Content-Type: application/json" `
        --data-binary "@$path"
} finally {
    Remove-Item -LiteralPath $path -ErrorAction SilentlyContinue
}
```

## 4. Documents

| Method | Route | Behavior |
| --- | --- | --- |
| POST | `/api/documents/upload` | multipart/form-data field `file` |
| GET | `/api/documents/` | `total_documents`, `total_chunks`, `documents` |
| DELETE | `/api/documents/{document_id}` | Delete indexed chunks and associated upload |

Upload accepts PDF, DOCX and TXT, up to 10 MB per file. The response includes a success message, document ID and name, total/stored chunk counts and ingestion status. A listing shows each document ID, name and total chunk count.

Example with a repository evaluation document:

```powershell
$file = Get-Item "tests\evaluation\ml_fundamentals.txt"
curl.exe -sS -X POST "http://127.0.0.1:8000/api/documents/upload" `
    -F "file=@$($file.FullName)"

Invoke-RestMethod "http://127.0.0.1:8000/api/documents/"
```

Upload failures include invalid/empty files (400), oversized files (413), missing multipart field (422) or ingestion failure (500). Delete accepts a 32-character lowercase hexadecimal document ID and returns the deleted-chunk count; an invalid ID returns 400, a missing document returns 404.

## 5. Conversations

| Method | Route | Details |
| --- | --- | --- |
| POST | `/conversations` | Body `{"title":"New conversation"}`; successful status 201 |
| GET | `/conversations` | List metadata and message counts, most recently updated first |
| GET | `/conversations/{conversation_id}` | Metadata for one conversation |
| GET | `/conversations/{conversation_id}/messages` | Most recent messages returned in chronological order |
| DELETE | `/conversations/{conversation_id}` | Delete conversation with associated messages |

A conversation title is 1–100 characters, trimmed and checked for nonempty content. Metadata includes `conversation_id`, `title`, `created_at` and `updated_at`. Message records include `message_id`, `role`, `content` and `created_at`. The history endpoint accepts `limit` from 1 to 100 (default 50). Deleting a missing conversation returns 404.

Creating an empty conversation explicitly is optional. The chat endpoint can create one automatically with memory enabled; it saves the initial user/assistant pair after generation succeeds.

Example history flow (while backend is running):

```powershell
$first = @{
    message = "What is machine learning?"
    mode = "auto"
    enable_memory = $true
} | ConvertTo-Json

$response = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/chat" `
    -Method Post -ContentType "application/json" -Body $first
$id = $response.conversation_id

if ($id) {
    $followup = @{
        message = "What are its types?"
        mode = "auto"
        conversation_id = $id
        enable_memory = $true
    } | ConvertTo-Json
    Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/chat" `
        -Method Post -ContentType "application/json" -Body $followup
    Invoke-RestMethod "http://127.0.0.1:8000/conversations/$id/messages?limit=100"
}
```

Do not expose this API publicly as-is: the current local workspace lacks access control and user isolation. For deployment, implement those controls before allowing access to documents or conversation records.
