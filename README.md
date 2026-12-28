# My AI coding setup

[![CI](https://github.com/jungdo-lee/ai-code-setup/actions/workflows/ci.yml/badge.svg)](https://github.com/jungdo-lee/ai-code-setup/actions/workflows/ci.yml)

Jungdo Lee, December 2026

This is the setup I use every day for backend work. I split it into four parts: what the AI knows before it starts (context), the environment and limits it works in (harness), how results feed the next task (loops), and how knowledge and steps are connected (graphs). The tool is Claude Code. The records live in an Obsidian notes vault.

```mermaid
flowchart LR
  subgraph H[Harness: hooks, sandbox and tools apply to every step]
    direction LR
    C[1. Context<br/>rules, vault summary, memory] --> W[2. Work and check<br/>edit, test, fix]
    W --> R[3. Record<br/>decisions and lessons]
    R -.->|next session reads past lessons| C
    G[Graphs<br/>code graph, workflow gates] --> W
  end
```

| Part | The question it answers | What I use |
|---|---|---|
| Context engineering | What does the AI know when it starts? | `CLAUDE.md`, a notes vault, per-project memory |
| Harness engineering | In what environment and under what limits does it work? | Hooks, sandbox, skills, MCP |
| Loop engineering | How do results change the next task? | Test loops, vault records, 4 scheduled tasks |
| Graph engineering | What is connected, and in what order do steps run? | A code graph, a multi-agent workflow |

## Context engineering: what the AI reads before it works

Context engineering decides what the AI knows at the start of a task. It is the equivalent of the work rules, handover notes and status board you give a new colleague.

| Source | Like | Content | When it is read |
|---|---|---|---|
| Global `CLAUDE.md` | Work rules | Work order, code rules, things never to do, where to record | Every session start |
| Project `CLAUDE.md` | Team rules | Rules for one repository | When working in that folder |
| Notes vault | Handover notes | Decisions, lessons from mistakes, work history | Summary at the start, search on demand |
| Per-project memory | A note on the desk | Short facts that matter only in that repository | Session start in that project |
| Pinned rules | A notice on the wall | 9 core rules, such as "never commit unasked" | Right after the conversation is compacted |

The standard is to give the AI as much as it needs and no more.

- **Summary first, source later.** A session starts with only the goals, the topic list and recent changes from the vault, under a fixed size budget of about 9 kB. The AI searches for the full notes when a task needs them.
- **One note per work domain.** Lessons and decisions are split by domain, so a task reads only the domain it touches.
- **Ready for compaction.** When a long conversation is summarized, detailed rules can drop out. A hook backs up the conversation just before compaction, with tokens, passwords and phone numbers masked, and another puts the core rules back in just after.
- **One store of record.** When records disagree, the vault wins. A separate wiki holds daily summaries and documents written for people.

## Harness engineering: the environment and the safeguards

Harness engineering designs what surrounds the AI. `CLAUDE.md` is a request to the AI. Hooks and the sandbox are run by a program, so they do not depend on what the AI remembers.

### Hooks: things that run on their own at fixed points

| When | What runs |
|---|---|
| Session start | Passes the vault summary to the AI |
| Request received | Looks for 7 kinds of signal, such as a decision, an incident or a win, and says where to record it |
| Before a command runs | Blocks git commands that discard uncommitted changes or remote history |
| After a file is edited | Checks required fields and links in vault notes, and tells the AI when new text breaks the writing rules |
| Before compaction | Backs up the conversation with secrets masked |
| Response ends | Checks the vault for things to tidy and reports them with the next request |

The wiki has its own hook: editing a wiki note runs a linter, and the AI gets the result back so that it fixes the problem in the same turn.

### Safeguards: limits on what can run

- **Sandbox.** Shell commands write only to allowed folders and reach only allowed sites. The SSH key folder cannot be read.
- **Secret files are refused.** Claude's file tools and sandboxed commands cannot read `.env` files, production settings, private keys or certificate stores. Example files such as `.env.example` stay readable.
- **Dangerous git commands are blocked.** `git reset --hard`, force pushes, `git clean -f`, and the forms of `git checkout` and `git restore` that discard edits are refused before they run. The hook is [`hooks/git-guard.py`](hooks/git-guard.py).
- **Few things are approved in advance.** There is no blanket approval for commands such as `git push`, `rm` or `curl`. A weekly audit checks this.
- **A person decides.** Commits, pushes and merges happen only when I ask. Decision, security and policy records in the vault become official only after I approve them.

### Tools: one kind for each job

| Kind | Like | What I use |
|---|---|---|
| Skills | A work manual | Step-by-step instructions for recurring tasks such as code review, PR writing and API specifications |
| Commands | A shortcut button | 21 vault commands, such as a morning standup and an end-of-day wrap-up |
| Agents | An assistant with one role | 10 vault agents for linking notes, checking facts and rebuilding past discussions |
| Plugins | A bundle of features | Team rules are packaged as plugins and shared across the team |
| MCP | A line to an outside service | The vault, the wiki, the issue tracker, chat and design tools |

## Loop engineering: results feed the next task

Loop engineering builds the cycles that check a result and carry it into the next task. I run four, each on its own period.

| Period | What repeats | When it ends |
|---|---|---|
| Within a task | Edit, test, fix what failed, check again | Tests pass. A failure that remains is reported as it is |
| Between sessions | Record the result and the lesson in the vault; the next session looks them up | One record per task |
| Daily | Standup, work summary and lesson promotion run on a schedule | That day's items are handled |
| Weekly | A read-only audit of the whole AI setup | One audit report |

### Four scheduled tasks

| When | Task | Result |
|---|---|---|
| Every morning | Standup | Writes today's priorities into the daily note |
| Every evening | Work summary | Summarizes the day's requests in the wiki |
| Every evening | Lesson promotion | Picks the lessons worth keeping from the inbox and copies them into long-term notes. Decisions, security and policy wait for my approval first |
| Every Monday | Setup audit | Reports broken links, risky approval rules and stalled work |

### Measuring whether it works

The weekly audit also measures whether the loops are used. Values for December 19 to 26, 2026:

- **Past records looked up:** 21 of 28 work sessions (75%). Three weeks earlier it was 6 of 24 (25%).
- **Tool calls per request:** median 5. 1 of 250 requests went over the budget of 50.
- **Same lesson learned twice:** 1.

## Graph engineering: connected knowledge and ordered steps

I use graphs in two ways: a knowledge graph to find things, and an execution graph to divide work.

### Knowledge graph: a map to follow

A code graph answers "if I change this class, what else is affected?". It is built by static analysis of the code, so building it costs no LLM calls. It covers the backend codebases I work on, each with thousands of files and tens of thousands of classes and functions.

The graph is a map, not evidence. About one edge in ten is inferred, so the AI opens the source and confirms before it changes code.

Notes in the vault are linked to each other in the same way, so one decision leads to the related work and lessons.

### Execution graph: the order of work for several agents

For server changes I wrote a workflow that divides the work among several agents. The order and the pass conditions are fixed in code, not left to the agents.

```mermaid
flowchart LR
  A[Scout the code] --> G1
  B[Scout past lessons] --> G1
  G1[Gate 1: plan<br/>checked before any edit] --> I[Implement<br/>only one agent writes]
  G1 -.->|unclear request: stop and ask| Q[Question to me]
  I --> V[Review from 3 angles]
  I --> T[Compile and test]
  V --> F[Fix<br/>once at most]
  T --> F
  F --> G2[Gate 2: final check<br/>12 items]
  G2 --> R[Record and report<br/>1 vault record]
  R --> P[Person<br/>reviews and commits]
```

- **Gate 1** stops the run when the request is unclear or when a file to be changed already has uncommitted edits.
- **Gate 2** has 12 items. Code decides 6 of them. An agent that took no part in the implementation decides the other 6. Whether tests passed is not taken from an agent's report: it is checked against the build tool's result files by [`scripts/gradle_test_evidence.py`](scripts/gradle_test_evidence.py).
- If any item fails, the run reports `needs-attention`. It never commits.
- The workflow starts only when I ask for it.

## One task from start to end

When I ask for a change to a server feature, the four parts are used in this order.

1. The session starts and reads the rules and the vault summary. (context)
2. It looks up related decisions and past mistakes in the vault. (context)
3. It finds the affected classes in the code graph, then opens the code to confirm. (graph)
4. It edits the code inside the sandbox. (harness)
5. It tests, fixes what failed and checks again. (loop)
6. I review the result and decide whether to commit. (harness)
7. It records the work and the lesson in the vault. (loop)
8. The evening task copies lasting lessons into long-term notes, and the next session looks them up. (loop)

## Files in this repository

| File | What it does |
|---|---|
| [`hooks/git-guard.py`](hooks/git-guard.py) | Runs before every shell command. It splits the command line into simple commands, follows `bash -c`, `eval`, `$(...)`, backticks and heredocs fed to a shell, and refuses the git commands that discard uncommitted work or overwrite a remote branch |
| [`scripts/gradle_test_evidence.py`](scripts/gradle_test_evidence.py) | Reads Gradle's JUnit XML results and reports which test classes really ran after the last edit, and which cases failed |
| [`tests/`](tests) | 32 command lines that must be blocked, 23 that must pass, and the cases for the evidence script |

Run the tests with Python 3 (tested with 3.12). They need no packages.

```bash
python3 -m unittest discover tests
```

To use the git guard, copy it to `~/.claude/hooks/`, make it executable, and add it to `~/.claude/settings.json`:

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash",
        "hooks": [{ "type": "command", "command": "$HOME/.claude/hooks/git-guard.py", "timeout": 5 }]
      }
    ]
  }
}
```
