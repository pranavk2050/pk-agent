# pk-agent → Production: an honest roadmap

This is a straight answer to "what would it take to make pk-agent a full,
production-grade application?" — not a feature wishlist, but an honest map of the
journey and where the real cliffs are.

## Where pk-agent is today

A credible **single-user CLI** (~1,200 lines of standard-library Python):

- Multi-provider gateway (Groq, OpenRouter, NVIDIA, Ollama) with live model switching
- Streaming replies, save/resume sessions, `MEMORY.md`, skills
- File + search tools, shell commands with a path jail and **optional Docker sandbox**
- Permission modes + allow/deny rules
- Sub-agents (`delegate`) including parallel threads
- An **MCP client** talking to 4 real servers (filesystem, fetch, git, memory)
- 50 unit tests, 16 evals, GitHub Actions CI

For one person on their own machine, it's a genuinely capable tool.

## The one core truth

"Production grade" is **not a missing feature** — it's a **category shift**: from a
local, single-user CLI to a **maintained, multi-tenant service**. That's an
engineering-organization effort, not a repo milestone. Most of the remaining work
is *not* in the agent loop; it's in everything around it.

Each item below is tagged **`[code]`** (buildable in this repo), **`[code+infra]`**
(needs code plus hosting/DB/containers), or **`[org]`** (needs a company, provider,
or legal/operations — not something you can code).

---

## Phase 0 — Harden the single-user core &nbsp;`[code, ~1–2 weeks]`

Worth doing **regardless** of whether pk-agent ever becomes multi-user. This is the
gap between "good personal tool" and "safe, dependable personal tool."

- **Prompt-injection defenses.** ✅ **Implemented** (`injection.py`): MCP/web tool
  output is fenced in an `UNTRUSTED` boundary (data, not instructions), and a taint
  tripwire stops unattended `run_command` in auto mode once untrusted content is in
  context. Still worth pairing with sandbox-by-default below.
- **Sandbox by default.** ✅ **Implemented**: `SANDBOX=auto` (the default) runs
  commands in Docker when it's available and falls back to local otherwise;
  containers already have no network. *(`tools.py:run_command`)*
- **Real secret handling.** Move beyond plaintext `.env`; use the OS keychain and
  never leak keys into MCP server environments. *(`config.py`, `mcp_client.py`)*
- **Anthropic provider + prompt caching + real token counting.** Add native
  Anthropic API support with prompt caching (a large cost/latency win), and replace
  the 4-chars-per-token heuristic with a real tokenizer. *(`gateway.py`,
  `context.py`)*
- **Concurrency cap.** ✅ **Implemented**: `MAX_CONCURRENCY` (a semaphore in
  `agent.py`) bounds simultaneous sub-agent model calls so `delegate_parallel` won't
  trigger rate-limit backoff; lower it to 2 on free tiers.
- **Observability.** ✅ **Implemented** (stdlib version): every model and tool call
  is logged as a JSON line to `telemetry.jsonl` with timings; `/telemetry`
  summarises it. *(`telemetry.py`)* Full OpenTelemetry would add a dependency.
- **Eval gating.** Grow the eval set and run it as a nightly (keyed) CI job.

## Phase 1 — Turn the engine into a service &nbsp;`[code, weeks]`

- Split the **agent engine** from the CLI REPL into a pure
  `run(session, message) -> events` core.
- An **HTTP/WebSocket server** wrapping the engine, streaming events to clients.
- **Externalize state**: sessions, memory, and rules move from flat files to a
  database (SQLite → Postgres).
- A **job model**: long runs become server-side jobs with cancel and resume.

## Phase 2 — Multi-tenancy & isolation &nbsp;`[code+infra, weeks–months]`

**This is the biggest cliff — the true "personal tool → product" line.**

- **Accounts + auth** (OAuth/OIDC, API tokens).
- **Per-user isolation** of workspace, sessions, keys, permission rules, and MCP
  servers — no cross-tenant access, ever.
- **Mandatory per-run container** (not a shared `workspace/`) with per-tenant
  network policy.
- **Quotas & spend caps** — per-user token/cost limits, rate limiting, concurrency
  limits.
- **RBAC** — roles for who can change policy, secrets, or billing.

## Phase 3 — Governance & compliance &nbsp;`[org + code, ongoing]`

- Immutable **central audit log** with retention and export.
- **Admin console** + managed org policy (central allow/deny, model allowlists).
- **SSO** (SAML/OIDC) + **SCIM** provisioning.
- **Secrets vault** (KMS/Vault) + rotation.
- A compliance program: **SOC 2**, data residency, PII handling, DPAs — mostly
  organizational, not code.

## Phase 4 — Scale, reliability & ops &nbsp;`[infra, ongoing]`

- Horizontal scaling, load balancing, queues/workers, autoscaling.
- DB scaling + caching; backups + disaster recovery.
- Monitoring/alerting, on-call, SLAs, incident response.
- CI/CD with staged rollouts and feature flags.

## Phase 5 — Product surface & ecosystem &nbsp;`[code, ongoing]`

- MCP **HTTP/SSE** transport + OAuth for remote servers. *(`mcp_client.py`)*
- Web/desktop UI and IDE extensions.
- Checkpoints/rewind, background tasks, resumable cloud sessions. ✅ **Done:**
  `/rewind`, background commands (`run_background`), a todo list, and custom slash
  commands (`commands/*.md`).
- Plugins/marketplace and a richer hooks ecosystem.

---

## What code *cannot* give you

No amount of Python closes these — they need a provider, an organization, or a team:

- **Frontier-model quality** — a provider relationship (e.g. the Anthropic API).
  Caching and prompts help, but the model itself is the ceiling.
- **Compliance certifications, legal review, security audits.**
- **24/7 support, SLAs, on-call, and ongoing maintenance.**
- **A team to own it.**

## Summary

| Phase | Nature | Rough size | Prereqs |
|---|---|---|---|
| 0 · Harden the core | `code` | 1–2 weeks | none |
| 1 · Engine → service | `code` | weeks | Phase 0 |
| 2 · Multi-tenancy & isolation | `code+infra` | weeks–months | Phase 1, hosting |
| 3 · Governance & compliance | `org + code` | ongoing | Phase 2, an org |
| 4 · Scale, reliability & ops | `infra` | ongoing | Phase 1–2 |
| 5 · Product surface & ecosystem | `code` | ongoing | Phase 1 |

## Bottom line

- **Do Phase 0 regardless.** It turns pk-agent into a genuinely *safe* and
  excellent personal tool, and every item is buildable right here.
- **Phases 1–4 only make sense if you're building a product.** They need sustained
  engineering, infrastructure, and probably funding — not a weekend.
- **Phase 2 (multi-tenancy) is the real line.** Everything before it is a better
  tool; everything from it on is becoming a company.

*Part of pk-agent · by Pranav Kulkarni.*
