# ADR-001: Boundaries of the Engineering Control Plane

Date: 2026-09-07. Status: accepted.

## Context

The engineer's day runs across Slack, Jira, Confluence, GitHub, Outlook, Teams, Azure, Keboola, Snowflake, coding agents and a set of local automations. The cost is not writing code. It is rebuilding context, choosing the next step, remembering decisions, supervising agents and reporting back. Two personal tools already exist: Command Center, a GTK terminal launcher that reads `primer --json`, and `loops`, which derives commitments from three note files and never claims anything is done.

The tool is to be installable by any team, so nothing in the core may depend on one machine.

## Decision

The ECP owns work memory, context building, dispatch, reports, verification, policy and approvals. It does not own tickets, chat, code or commitments.

- Provider systems stay authoritative for their own artefacts. The store keeps summaries, links and content hashes, never copies.
- Tasks is the commitment layer. It is fed by task sources: Jira issues assigned to the user, PR reviews owed, next actions the ECP proposes, and a `notes` source that wraps `loops`. Completing a task never completes a WORK item.
- Command Center is a launcher. It gets one card that opens the ECP's web UI. The UI is served by the ECP's API so it runs anywhere.
- Connectors, runners and task sources are plugins behind documented protocols. The core imports none of them.
- Configuration is a file. Secrets are environment variables only. A missing secret fails with the variable's name.
- Storage sits behind a repository protocol. SQLite for one person, Postgres for a team. Every row carries a workspace id and a user id from day one. No tenant isolation logic yet.
- Three front doors: CLI, REST API, MCP server.

## Consequences

The first version is Python, one process, SQLite, MCP over stdio. Azure, a message bus and multi-tenancy are deferred until a second user asks. `loops` and Command Center are not rewritten; each gains one connection.
