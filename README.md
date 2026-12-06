# Playbook API

FastAPI backend for the Playbook Tauri client — quick-information agent powered by the Perplexity Agent API, with Supabase JWT auth.

## Prerequisites

- Python 3.11+
- [Poetry](https://python-poetry.org/docs/#installation)
- A [Perplexity API key](https://perplexity.ai/account/api)
- A Supabase project (for JWT verification), unless auth is disabled for local development

## Setup

```bash
# Install dependencies
poetry install

# Copy env template and fill in your values
cp .env.example .env
```

### Environment variables

| Variable | Required | Default | Description |
| --- | --- | --- | --- |
| `PERPLEXITY_API_KEY` | yes | — | Perplexity API key |
| `SUPABASE_URL` | when auth is on | `""` | Project URL, used to load JWKS from `{SUPABASE_URL}/auth/v1/.well-known/jwks.json` |
| `AUTH_DISABLED` | no | `false` | Skip JWT checks and treat every caller as `dev-user`. Do not enable in production. |
| `CORS_ORIGINS` | no | Tauri dev server and webview origins | JSON list of allowed origins, e.g. `["http://localhost:1420"]` |
| `RATE_LIMIT` | no | `5/minute` | SlowAPI limit for `POST /api/agent`, keyed by user id (or client IP when no user is set) |

With auth enabled, `SUPABASE_URL` must be set. The server loads signing keys at startup and will fail to start if that URL is empty or unreachable. Later requests reuse that cache. If a token's key id is missing from it, or the cache has expired, the keys are fetched again. If that fetch fails, verification continues with the keys already cached.

## Run

```bash
poetry run uvicorn app.main:app --reload --port 8000
```

The server starts at `http://localhost:8000`.

## Endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| GET | `/api/health` | no | Health check. Returns `{"status": "ok"}`. |
| POST | `/api/agent` | yes | Streaming agent via SSE. Rate limited (default `5/minute`). |

### Authentication

`POST /api/agent` expects a Supabase access token:

```
Authorization: Bearer <supabase-jwt>
```

The token is verified locally against the project's JWKS. The signing key is chosen by the token's `kid`, and the token must use that key's algorithm. Audience must be `authenticated`, and `exp` and `sub` are required. The user id is the `sub` claim.

| Status | When |
| --- | --- |
| 403 | Missing token |
| 401 | Invalid or expired token, or a token missing `exp` or `sub` |
| 503 | No signing keys are cached and the JWKS endpoint could not be reached |
| 429 | Rate limit exceeded |

Set `AUTH_DISABLED=true` to skip verification during local development. Requests are then attributed to `dev-user`.

### POST /api/agent

Request body:

```json
{
  "messages": [
    { "role": "user", "content": "What is Rust?" },
    {
      "role": "assistant",
      "content": "Rust is a systems programming language..."
    },
    { "role": "user", "content": "How does it compare to Go?" }
  ],
  "game": {
    "id": "356875762940379136",
    "name": "World of Warcraft",
    "version": "12.1.5"
  },
  "effort": "fast"
}
```

- `messages` — conversation history. Only `user` and `assistant` roles are accepted, and the list must contain at least one message. The latest user message is last. The request sends `instructions`, which replaces the preset prompt: `docs/fast-prompt.md` when `effort` is `fast`, and `docs/effort-prompts.md` otherwise. Messages are sent unchanged. The response is not stored for later retrieval.
- `effort` — one of `fast`, `low`, `medium`, `high`, `xhigh`, `ultra`. This is the Agent API preset for the request. Omitted requests use `fast`.
- `game` — optional. The game running for this request. Omit it when none was detected. `id` and `name` are required when `game` is present; `version` may be `null`. When a game is present, its name and version replace the placeholders in the Game section of that prompt. With no game, that section is left out.

Response is an SSE stream of JSON events:

```
data: {"type": "content_delta", "content": "Go and Rust"}
data: {"type": "content_delta", "content": " are both modern"}
data: {"type": "done"}
```

On a streaming failure the stream emits an error event and then ends:

```
data: {"type": "error", "content": "An internal error occurred."}
```

Citation markers such as `[1]` and `[web:1]`, and any URLs, are removed from `content_delta` text before it is sent. The stream has no source list.
