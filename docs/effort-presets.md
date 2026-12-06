# Agent API presets: `fast`, `low`, `medium`, `high`

Current values from Perplexity's [Effort](https://docs.perplexity.ai/docs/agent-api/effort) page. A preset is the `effort` parameter. It is separate from `reasoning.effort`, which is one field inside the preset.

Calling `effort="fast"` (or `low`, `medium`, `high`) uses the whole bundle. Perplexity can change it without a code change. The request body chooses `effort`. The API also sends `instructions`, which replaces only the system prompt: `docs/fast-prompt.md` when `effort` is `fast`, and `docs/effort-prompts.md` for every other preset. The model, tools, step limit, search settings, and reasoning level still come from the preset.

`fast`, `low`, and `medium` do not publish a version id on this page. `high` does: `high@2026-12-01.0`.

## Comparison

| | `fast` | `low` | `medium` | `high` |
| --- | --- | --- | --- | --- |
| For | One fact or a short summary. Latency matters. No multi-step research. | Everyday questions that need a little current research. | Several rounds of search and reasoning across many sources. | Deep, source-heavy research. Completeness over latency. |
| Model | `openai/gpt-6-luna` | `openai/gpt-6-luna` | `openai/gpt-6-luna` | `openai/gpt-6.1-terra` |
| Fallback model | `openai/gpt-5.6-luna` | none published | none published | none published |
| Reasoning | `none` | `minimal` | `medium` | `medium` |
| Max steps | 1 | 5 | 15 | 40 |
| Search type | `fast` | `fast` | `fast` | not set on the published tools |
| Max results | 10 | 15 | 15 | not set |
| Search `max_tokens` | not set | 4000 | 4000 | not set |
| `max_tokens_per_page` | not set | 4000 | 4000 | not set |
| Tools | `web_search` | `web_search`, `fetch_url` | `web_search`, `fetch_url` | `web_search`, `fetch_url`, `sandbox`, called from code |
| `fetch_url` limit | — | 1 URL per call | 1 URL per call | not set |
| Service tier | `priority` | not set | not set | not set |
| Output tokens | up to 128,000 per generation | same | same | same |
| Total output budget | none | none | none | none |
| Prompt cache key | `fast` | `low` | `medium` | `high` |
| System prompt | the `fast` prompt | shared research prompt | same shared prompt | same shared prompt |
| Parallel tool calls | off | off | not stated | not stated |
| Step-budget reminders | not stated | on | on | on |

`fast` search is the lower-latency search path. The other path is `search_type: "web"`. None of these four presets select `web`.

## `fast`

One search, then the answer. Reasoning is `none`, so the model does not take a reasoning pass before that search.

- Models: `openai/gpt-6-luna`, then `openai/gpt-5.6-luna` if the first is unavailable.
- `max_steps`: 1. One tool call, then the answer.
- `reasoning.effort`: `none`.
- `service_tier`: `priority`.
- Tool: `web_search` with `search_type: "fast"` and `max_results: 10`.
- No `max_tokens` or `max_tokens_per_page` on that tool.
- Output: up to 128,000 tokens per generation. No `max_output_tokens`, so earlier steps do not reduce that cap.
- Prompt cache key: `fast`.
- Parallel tool calls are off. That switch is not part of the public request schema, so a frozen copy of the preset does not keep it.
- System prompt: Perplexity's `fast` instructions. The text this API sends is `docs/fast-prompt.md`, which replaces that prompt. The Game section in that file is ours. The preset does not include it.

## `low`

Light multi-step research. The model can search, read a page, and search again, up to 5 steps.

- Model: `openai/gpt-6-luna`. No fallback is published.
- `max_steps`: 5.
- `reasoning.effort`: `minimal`.
- Tools:
  - `web_search` with `search_type: "fast"`, `max_results: 15`, `max_tokens: 4000`, `max_tokens_per_page: 4000`.
  - `fetch_url` with `max_urls: 1`.
- `fetch_url` budget, outside the public request schema: 10,000 tokens across all fetched URLs. Grep is disabled. Page extraction uses `openai/gpt-6-luna` at reasoning effort `medium`.
- Step-budget reminders are on. Parallel tool calls are off. Neither is in the public request schema.
- Output cap and prompt cache key: same pattern as `fast`, with key `low`. No service tier is published.
- System prompt: the shared research prompt, starting with the current UTC date. `docs/effort-prompts.md` is that text plus our Game section. `low`, `medium`, and `high` publish the same prompt. Perplexity fills in `{{current_date}}` only while its own prompt is in use.

## `medium`

Same tools and search limits as `low`, with more steps and more reasoning.

- Model: `openai/gpt-6-luna`. No fallback is published.
- `max_steps`: 15.
- `reasoning.effort`: `medium`.
- Tools and search limits: same as `low` (`search_type: "fast"`, 15 results, 4000 tokens total, 4000 per page, `fetch_url` max 1 URL).
- `fetch_url` budget: same unpublished settings as `low` (10,000 tokens, grep off, extraction with `openai/gpt-6-luna` at medium reasoning).
- Step-budget reminders are on. The page does not say whether parallel tool calls are on or off.
- Output cap as above. Prompt cache key: `medium`. No service tier is published.
- System prompt: the same shared research prompt as `low`.

## `high`

Long research that runs tools from generated code, including a sandbox. Version `high@2026-12-01.0`.

- Model: `openai/gpt-6.1-terra`. No fallback is published.
- `max_steps`: 40.
- `reasoning.effort`: `medium`. Same reasoning level as `medium`. The extra depth is steps, tools, and the model.
- Code Mode is on. The model calls tools from a program, not as direct tool calls. The published tools are:
  - `programmatic_tool_calling`
  - `web_search` with `allowed_callers: ["programmatic"]`
  - `fetch_url` with `allowed_callers: ["programmatic"]`
  - `sandbox` with `allowed_callers: ["programmatic"]`
- Those `web_search` and `fetch_url` entries do not set `search_type`, `max_results`, `max_tokens`, `max_tokens_per_page`, or `max_urls`. The page says that when the request does not list those options, each program sets them for its own calls.
- A sandbox run is billed for container time.
- A response can include `program` and `program_output` items, and can also include `search_results`.
- Step-budget reminders are on. That setting is outside the public request schema. Parallel tool calls and a `fetch_url` token budget are not stated.
- Output cap as above. Prompt cache key: `high`. No service tier is published.
- System prompt: the same shared research prompt as `low` and `medium`.

## What a preset does not publish

These four presets do not set a sampling temperature, domain or date filters, or a user location. `max_output_tokens` is omitted on the current values. From the `2026-11-11.0` versions onward, each generation can use up to 128,000 output tokens, capped by the model, and earlier steps do not subtract from that.

Input token limits and context compaction are in the family of unpublished effort settings. For these four, the page only spells out the items in the sections above. It does not give an input-token limit. Context compaction is published for `xhigh` (150,000 tokens), not for these four.
