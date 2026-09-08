# ADR-003: Agent execution and the approval boundary

Date: 2026-09-07. Status: accepted.

## Context

The point of the tool is that agents do the work and the human checks the report. Company policy, the original spec and the user's own standing rule all require a human in the loop before anything is sent externally. The user also wants work done by one vendor's model to be checkable by the other vendor's model.

## Decision

**Three authority bands.** Read runs automatically. Prepare runs automatically and publishes nothing. Publish waits for an approval record that carries the exact payload, and the connector posts that payload and nothing else. The bands are configured per connector and per action in the policy file. Defaults: Slack posts are always handed to the user paste-ready because the connector stamps every message; email becomes a draft in the user's mailbox; Jira, GitHub and Confluence are posted by the system after approval.

**One run per WORK item, in its own worktree.** A run is a separate process with a tool allowlist that denies every send tool, an append-only log, and a context package built for the task's profile. Runs are parallel because WORK items are independent. Two runs on the same repository get two worktrees. Two WORK items touching the same files is a scheduling decision shown to the user at dispatch.

**The report is the interface.** Seven parts in a fixed order: what was understood and what done means, verdict, what was done, evidence with what each item proves, how to check in two minutes, what was not done and assumed, and the independent check. Part 1 comes first so a misread is caught before any work is judged.

**Verification is a lever.** Settings off, cross-vendor, always. Set per workspace, overridable per task family and per dispatch. The verifier is a read-only run with the review profile plus the report and the same evidence. It returns agrees, disputes with specifics, or cannot tell. Cross-vendor picks a runner whose vendor differs from the worker's. If none is configured, the report says "checked by the same vendor" rather than silently skipping. Disputed reports sort first in the inbox.

**Inbox actions.** Verified, send back with a note, reject. Verified unlocks the proposed messages for approval, one by one.

## Consequences

The runner protocol carries a vendor. Phase 1 ships the protocol, a fake runner and the report schema. Phase 2 ships the Claude Code runner, the Codex runner, dispatch and verification. Nothing in Phase 1 can send anything anywhere.
