# ADR-002: WORK versus Tasks

Date: 2026-09-07. Status: accepted.

## Context

There were already three lists, plus Jira, plus a weekly rundown, plus a diary. Every one of them captures and none of them closes. `loops` was built to answer one question, what is still open and for how long, by reading what was already written and refusing to guess that anything was finished. The ECP must not become a fourth list.

## Decision

Two concepts, linked, never merged.

**WORK** answers "what outcome does this engineering effort represent, and what do we know about it?" It holds goal, requirements, decisions, assumptions, open questions, sources, runs, reports and approvals. It has a small status set: inbox, triaging, needs_clarification, ready, implementing, blocked, review, ready_to_publish, done, cancelled.

**Task** answers "what commitment or next action is still outstanding, and how old is it?" Tasks come from sources. Each task carries its source and a join key so the same commitment from two sources is shown as a near-duplicate, not counted twice. A task is closed by the user, by the source (a deleted line, a resolved ticket), or when the linked report is verified. Never by inference.

A task links to at most one WORK item with a relation: next_action, waiting_for, review, decision, follow_up, reminder. Completing a task does not complete the WORK. Completing a WORK prompts the user to close linked tasks.

## Consequences

Phase 1 stores task links only. The Tasks layer itself is Phase 4, where `loops` becomes the `notes` task source and keeps its command as an alias.
