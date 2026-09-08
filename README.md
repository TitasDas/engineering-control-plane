# Engineering Control Plane

One work layer over the tools an engineering team already uses. You state a task once. Agents work it in parallel, each in its own worktree, and report back in a fixed shape. You read the report instead of doing the task. Nothing leaves the machine without your yes.

Status: release 0.1 in progress. Today the store, the `ecp` command and the MCP server exist. Dispatch, verification and the inbox follow.

## What it is not

Not another chat window and not another to-do list. Your ticket system stays the ticket system, your chat stays where your team talks. The ECP remembers the work across all of them and hands that memory to whichever coding agent you point at it.

## Install

You need Python 3.10 or newer and [uv](https://docs.astral.sh/uv/).

```bash
git clone <this repo> ~/work/engineering-control-plane
cd ~/work/engineering-control-plane
uv sync --extra dev
uv run ecp init            # creates ~/.config/ecp/config.toml and the SQLite store
uv run pytest              # everything green before you trust it
```

Copy `ecp.example.toml` if you want to change the store path or the policy. Secrets are read from the environment only. If one is missing, the error names the variable.

## First five minutes

```bash
uv run ecp new "Review PR 289, Entra retry" --family review --goal "GitHub review with each finding proven"
uv run ecp attach WORK-1 github pr Example-Client/client-portal#289 --url https://github.com/Example-Client/client-portal/pull/289
uv run ecp add-question WORK-1 "Should the retry budget be configurable?" --for alex
uv run ecp context WORK-1 --profile review          # what an agent would receive
uv run ecp show WORK-1 --json
```

## Give it to Claude Code or Codex

The MCP server exposes the same memory as tools, so any agent session can say "continue WORK-1".

```bash
claude mcp add ecp -- uv run --directory ~/work/engineering-control-plane ecp-mcp
```

Tools: `work_search`, `work_get`, `work_get_context`, `work_add_source`, `work_add_requirement`, `work_add_decision`, `work_add_question`, `work_report`.

## The report

Every agent run ends in one report with the same parts, in this order.

1. What I understood the task to be, and what done means.
2. Verdict: done, done with caveats, blocked, needs a decision.
3. What I did.
4. Evidence, each item labelled with what it proves.
5. How to check it yourself in two minutes.
6. What I did not do, and what I assumed.
7. Independent check, when verification is on: a model from the other vendor says where it agrees and where it disputes.

Then the messages it proposes to send, each marked post or paste, and any questions it needs you to answer.

## Layout

```
src/ecp/domain      WORK, sources, requirements, decisions, questions, runs, reports, approvals, profiles
src/ecp/store       repository protocol and the SQLite implementation
src/ecp/context     builds the context package for a profile
src/ecp/connectors  connector protocol and a fake for tests
src/ecp/runners     runner protocol with a vendor per runner, and a fake
src/ecp/policy      read / prepare / publish per connector and action
src/ecp/cli.py      the ecp command
src/ecp/mcp_server.py
docs/adr            decisions that took a conversation
```

## Decisions

See `docs/adr/`. Start with ADR-001 (boundaries), ADR-002 (WORK versus Tasks) and ADR-003 (agent execution and the approval boundary).
