<p align="center"><img src="desktop/ecp.svg" width="72" height="72" alt="The Engineering Control Plane logo"></p>

# Engineering Control Plane

One work layer over the tools an engineering team already uses. It keeps your tasks and the memory of each piece of work on your own machine, and hands that memory to whichever coding agent you point at it.

![A short tour: the Today view, a report with its evidence, messages waiting for approval, and the board](docs/screenshots/overview.gif)

![The Today view: the counts for the day, a report and two messages waiting on you, and the open tasks grouped by kind](docs/screenshots/today.png)

The screenshots on this page use invented demo data.

## Status

Release 0.1 is in progress. The version in `pyproject.toml` is `0.1.0a0`.

What exists today:

- the SQLite store
- the `ecp` command
- the MCP server
- the local app, shown in the screenshots on this page
- task sync from the sources listed further down

What follows:

- Dispatch. The plan is that you state a task once and agents work it in parallel, each in its own worktree. Today an agent session files its report through the MCP server or `ecp report`.
- The independent check, where a model from the other vendor reviews a report.
- Connectors that post an approved message. Today approving a message records your yes and sends nothing.

## What it is not

It does not replace your chat window or your to-do list. Your ticket system stays the ticket system, and your chat stays where your team talks. The ECP remembers the work across them.

## Quick start

You need Python 3.10 or newer and [uv](https://docs.astral.sh/uv/).

1. Clone the repository.

   ```bash
   git clone https://github.com/TitasDas/engineering-control-plane.git ~/work/engineering-control-plane
   cd ~/work/engineering-control-plane
   ```

2. Run the installer.

   ```bash
   ./install.sh
   ```

3. Pull your tasks and look at them.

   ```bash
   ecp sync      # pull every enabled source
   ecp tasks     # what you owe, oldest first
   ```

4. Open the app.

   ```bash
   ecp-launch
   ```

The installer syncs dependencies, then creates the config and the store. It puts `ecp` and `ecp-launch` on your path. It also adds an application-menu entry with its icon. Run it again after a pull, since it is idempotent.

The `ecp` on your path expects the repository at `~/work/engineering-control-plane`. If you cloned it somewhere else, set `ECP_REPO` to that folder.

`./install.sh --uninstall` removes what the installer put on your path and in the application menu. It leaves your data alone.

To skip the desktop side entirely, run `uv sync --extra dev && uv run ecp init`.

### Try it on a throwaway store

You can point everything at a temporary store, so your real one is untouched.

```bash
export ECP_CONFIG=/tmp/ecp-demo/config.toml
export ECP_DB=/tmp/ecp-demo/ecp.sqlite
uv run ecp init
uv run ecp new "Add rate limiting to the API"
uv run ecp list
```

`ecp --config PATH` and `ecp --db PATH` do the same for one command.

### Pin it to the panel

On Cinnamon, `./install.sh --pin` also puts it on the panel, next to whichever app you name.

```bash
./install.sh --pin code.desktop     # sits just after VS Code
```

It backs up the panel config into `~/.local/state/ecp/` before touching it. On any other desktop, pin it by hand from the application menu.

### Configuration

The config lives at `~/.config/ecp/config.toml`, and `ecp init` creates it from `ecp.example.toml`. Edit it to change the store path or the policy. The organisations and the sources are set there too.

Secrets are read from the environment only. If one is missing, the error names the variable.

## Open it

| Where | How |
|---|---|
| Menu or panel | **Engineering Control Plane**. Right-click for Stop and Open launcher log |
| Shell | `ecp-launch` starts it if needed and opens the app window |
| Directly | `ecp ui`, or `ecp ui --port 9000 --no-open` |

The app opens in a native GTK window with no address bar. It has its own taskbar entry and its own icon, and it remembers its size. A link that points anywhere other than the local app opens in your real browser, so the window stays on the app. Ctrl-R or F5 reloads. Ctrl-W closes.

The Theme button switches between dark, light and the system setting.

![The Today view in the dark theme](docs/screenshots/dark.png)

That window is [bin/ecp-window](bin/ecp-window). It runs on the system Python instead of the project venv, because WebKit is reached through PyGObject and apt is the only thing that supplies it here. On Debian and Ubuntu that is `python3-gi` and `gir1.2-webkit2-4.1`, and both are usually installed already. Nothing is added to the project's own dependencies.

If PyGObject is missing, the launcher falls back to a browser in app mode. It looks for these, in this order:

- Chrome
- Chromium
- Edge
- Brave

The browser gets a profile of its own under `~/.local/state/ecp/window`, so it stays out of your everyday browsing session. If none of those is installed, it opens a normal tab.

The launcher is safe to run twice. If the server is already up, it just opens the window. The server listens on 127.0.0.1 only.

## The board

The Board tab shows your tasks in columns. You move a task with the buttons on its card, or you drag it. The arrows set the order you will do them in. Moving a task to Done closes it, and moving it back reopens it.

![The board, with To do, In progress, Done and Not assigned to me columns, and the move buttons on each card](docs/screenshots/board.png)

A task that someone else owns sits in its own column, Not assigned to me.

The same board is in the shell:

```bash
ecp board
ecp move-task <task-id> doing     # todo | doing | done
```

## Organisations

Work is split by organisation, and the switcher in the header moves between them. The example config ships with three:

- a client
- your own products
- personal

Change them in `config.toml`.

A task's org is decided by rules. Its wording is never read for this.

- GitHub: a repository in the client's GitHub org is client work, and everything else is your own. This is the rule `worksplit` already uses.
- Notes: the split `loops` already makes is kept. The advance notes are client work, the hobby journal is your own products. The to-do list is personal.
- Jira: matched on the project key.

Anything no rule claims lands in the default org. It stays visible there.

```bash
ecp orgs                         # what is open in each
ecp tasks --org example-client   # one organisation
ecp new "A client fix" --org example-client
```

The selected org sticks between sessions. It is also in the URL, so `?org=example-client` is bookmarkable.

## Where the task list comes from

`ecp sync` pulls every enabled source and reconciles what you owe. The app does the same on a timer, and it has a Sync now button. There is no sample data, so the first list you see is your own.

![The Tasks tab: every open task, oldest first, with filters for state and source](docs/screenshots/tasks.png)

| Source | Reaches it how | Gives you |
|---|---|---|
| `notes` | the `loops` command, if you have it | commitments derived from your own journals and to-do list, already aged |
| `github` | the `gh` CLI, using the login on the machine | reviews other people are waiting for, and your own open pull requests |
| `jira` | REST, with `ATLASSIAN_SITE`, `ATLASSIAN_EMAIL` and `ATLASSIAN_API_TOKEN` in the environment | issues assigned to you and not done |
| Slack | no headless source | an agent session that has Slack tools pushes what it finds through the `task_push` tool |

`ecp sources` says which of them this machine can reach, and why not when it cannot. A source that is unreachable never causes tasks to disappear.

**The one rule worth knowing.** A task that stops appearing in its source is marked *gone quiet*, never *done*. Only three things close a task:

- you close it
- the source closes it, for example a merged PR or a resolved ticket
- the report it belongs to is verified

Nothing here concludes that a commitment was met.

![Real output of ecp orgs, ecp tasks, ecp board and ecp inbox against the demo store](docs/screenshots/cli.png)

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

`ecp --help` lists every command. Every read takes `--json`.

## Give it to Claude Code or Codex

The MCP server exposes the same memory as tools, so any agent session can say "continue WORK-1".

```bash
claude mcp add ecp -- uv run --directory ~/work/engineering-control-plane ecp-mcp
```

| Tool | What it does |
|---|---|
| `work_search` | search WORK items |
| `work_get` | everything on one WORK item |
| `work_get_context` | the context package for a profile |
| `work_create` | create a WORK item |
| `work_add_source` | attach a source |
| `work_add_requirement` | add a requirement |
| `work_add_decision` | add a decision |
| `work_add_question` | add an open question |
| `task_push` | push a task from a system the ECP cannot reach itself |
| `tasks_list` | what you still owe, oldest first |
| `work_report` | file the report |

## The report

Every agent run ends in one report with the same parts, in this order.

1. What I understood the task to be, and what done means.
2. Verdict: done, done with caveats, blocked, needs a decision.
3. What I did.
4. Evidence, each item labelled with what it proves.
5. How to check it yourself in two minutes.
6. What I did not do, and what I assumed.
7. Independent check, when verification is on: a model from the other vendor says where it agrees and where it disputes.

After those come the messages it proposes to send, each marked post or paste. It can also carry questions it needs you to answer.

![A report in the Inbox, with its seven numbered parts, a question, and two proposed messages waiting for approval](docs/screenshots/inbox-report.png)

Filing a report creates one pending approval per proposed message and sends nothing. A Slack message is always handed back as paste-ready text for you to post yourself.

## What you are learning

The Learning tab tracks courses you are working through, and it stores none of it. A course already has a folder with the work in it, so point the ECP at that folder and it reads what is there.

![The Learning tab: one course with its progress, and each week with the items to tick](docs/screenshots/learning.png)

```toml
[[learning.courses]]
path = "~/courses/my-course"
render = "bin/render"     # optional, run after a tick so the repo's own files stay in step
note = "~/notes/my-course.md"
org = "personal"                 # a label only: the org switcher does not filter this tab
```

The folder needs `data/syllabus.json` and `data/progress.json`. `data/plan.json` is optional, and it adds the goal and the hours per week.

Ticking an item writes to that folder's progress file and runs `render`. The repo and the tab then agree, and so does any note generated from them. Nothing is discovered by scanning the disk. The app reads and writes only inside folders you listed here.

```bash
ecp learning                                   # every course, week by week
ecp learning-tick my-course 1 slides
ecp learning-tick my-course 1 slides --undo
```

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

See `docs/adr/`. Start with ADR-001 (boundaries) and ADR-002 (WORK versus Tasks). ADR-003 covers agent execution and the approval boundary.
