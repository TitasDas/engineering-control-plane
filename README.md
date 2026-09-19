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
./install.sh
```

That syncs dependencies, creates the config and store, puts `ecp` and `ecp-launch` on your
path, and adds an application-menu entry with its icon. Run it again after a pull; it is
idempotent. `./install.sh --uninstall` removes the launcher, the entry and the icons and
leaves your data alone.

On Cinnamon, `./install.sh --pin` also puts it on the panel, next to whichever app you name:

```bash
./install.sh --pin code.desktop     # sits just after VS Code
```

It backs up the panel config into `~/.local/state/ecp/` before touching it. On any other
desktop, pin it by hand from the application menu.

To skip the desktop side entirely: `uv sync --extra dev && uv run ecp init`.

Copy `ecp.example.toml` if you want to change the store path or the policy. Secrets are read
from the environment only. If one is missing, the error names the variable.

### Open it

| Where | How |
|---|---|
| Menu or panel | **Engineering Control Plane**. Right-click for Stop and Open launcher log |
| Shell | `ecp-launch` starts it if needed and opens the app window |
| Directly | `ecp ui`, or `ecp ui --port 9000 --no-open` |

The inbox opens in a native GTK window, not a browser tab: no address bar, its own
taskbar entry, its own icon, and it remembers its size. Links that point anywhere other
than the local app open in your real browser instead, so the window stays on the app.
Ctrl-R or F5 reloads, Ctrl-W closes.

That window is [bin/ecp-window](bin/ecp-window), and it runs on the system Python rather
than the project venv, because WebKit is reached through PyGObject and apt is the only
thing that supplies it here. On Debian and Ubuntu that is `python3-gi` and
`gir1.2-webkit2-4.1`, both of which are usually already installed. Nothing is added to
the project's own dependencies.

If PyGObject is missing, the launcher falls back to Chrome, Chromium, Edge or Brave in
app mode, on a profile of its own under `~/.local/state/ecp/window` so it stays out of
your everyday browsing session. Failing that too, it opens a normal tab.

The launcher is safe to run twice: if the server is already up it just opens the window.
It listens on 127.0.0.1 only.

## Organisations

Work is split by organisation, and the switcher in the header is how you move between them. Ships
with three: a client, your own products, and personal. Change them in `config.toml`.

A task's org is decided by rules, never by reading its wording. A repository in the client's GitHub
org is client work and everything else is your own, which is the rule `worksplit` already uses. Notes
keep the split `loops` already makes between the advance notes, the hobby journal and the to-do list.
Jira is matched on the project key. Anything no rule claims lands in the default org and stays visible
there rather than being filed somewhere plausible.

```bash
ecp orgs                              # what is open in each
ecp tasks --org example-client   # one organisation
ecp new "A client fix" --org example-client
```

The selected org sticks between sessions and is in the URL, so `?org=example-client` is
bookmarkable.

## Where the task list comes from

`ecp sync` pulls every enabled source and reconciles what you owe. The app does the same on a timer,
and there is a Sync now button. It ships with no sample data: the first list you see is your own.

| Source | Reaches it how | Gives you |
|---|---|---|
| `notes` | the `loops` command, if you have it | commitments derived from your own journals and to-do list, already aged |
| `github` | the `gh` CLI, using the login on the machine | reviews other people are waiting for, and your own open pull requests |
| `jira` | REST, with `ATLASSIAN_SITE`, `ATLASSIAN_EMAIL` and `ATLASSIAN_API_TOKEN` in the environment | issues assigned to you and not done |
| Slack | no headless source | an agent session that has Slack tools pushes what it finds through the `task_push` tool |

`ecp sources` says which of them this machine can actually reach, and why not when it cannot.
A source that is unreachable never causes tasks to disappear.

**The one rule worth knowing.** A task that stops appearing in its source is marked *gone quiet*,
never *done*. Only three things close a task: you close it, the source closes it (a merged PR, a
resolved ticket), or the report it belongs to is verified. Nothing here concludes that a commitment
was met.

## What you are learning

The Learning tab tracks courses you are working through, and it stores none of it. A course already
has a folder with the work in it, so point the ECP at that folder and it reads what is there.

```toml
[[learning.courses]]
path = "~/work/cs146s-modern-software-dev"
render = "bin/cs146s render"     # optional, run after a tick so the repo's own files stay in step
note = "~/Documents/Obsidian Vault/Learning/CS146S - The Modern Software Developer.md"
org = "personal"                 # a label only: the org switcher does not filter this tab
```

The folder needs `data/syllabus.json` and `data/progress.json`; `data/plan.json` is optional and
adds the goal and hours per week. Ticking an item writes to that folder's progress file and runs
`render`, so the repo, the tab and any note generated from them agree. Nothing is discovered by
scanning the disk: the app reads and writes only inside folders you listed here.

```bash
ecp learning                                   # every course, week by week
ecp learning-tick cs146s-modern-software-dev 1 slides
ecp learning-tick cs146s-modern-software-dev 1 slides --undo
```

## First five minutes

```bash
ecp sync                   # pull your real tasks
ecp tasks                  # what you owe, oldest first
ecp new "Review PR 289, Entra retry" --family review --goal "GitHub review with each finding proven"
ecp attach WORK-1 github pr Example-Client/client-portal#289 --url https://github.com/Example-Client/client-portal/pull/289
ecp add-question WORK-1 "Should the retry budget be configurable?" --for alex
ecp context WORK-1 --profile review          # what an agent would receive
ecp show WORK-1 --json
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
src/ecp/sources     task sources: notes, github, jira, and the registry that enables them
src/ecp/connectors  connector protocol and a fake for tests
src/ecp/runners     runner protocol with a vendor per runner, and a fake
src/ecp/policy      read / prepare / publish per connector and action
src/ecp/cli.py      the ecp command
src/ecp/api.py      local HTTP API, serves the web app on 127.0.0.1
src/ecp/web         the app: Today, Tasks, Inbox, Work, Board, Learning
src/ecp/mcp_server.py
bin/ ecp-launch     start-if-needed launcher used by the menu entry
desktop/            .desktop entry, icon source and rendered PNG sizes
docs/adr            decisions that took a conversation
```

## Decisions

See `docs/adr/`. Start with ADR-001 (boundaries), ADR-002 (WORK versus Tasks) and ADR-003 (agent execution and the approval boundary).
