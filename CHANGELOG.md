# Changelog

Appling C is an independent rewrite of Appling. Its history is separate from
the original Appling `main` branch.

## Branches

| Branch | What it is |
|---|---|
| `main` (pushed as `appling_c`) | Current Appling C. New projects build in **direct mode**. Blocks mode is still available on request. |
| `block_branch` | New projects default to **blocks mode**, with interfaces agreed first and a serial fallback. Direct mode can be chosen at setup. |

## 2026-12-18: Appling's Codex chats stay out of the desktop app

**Fixed:** Appling's build conversations (task briefs and JSON results)
appeared in the ChatGPT/Codex desktop app. Appling ran the owner's own Codex
install, and Codex saves every conversation in its home folder (`~/.codex`),
which the desktop app lists.

- Appling now runs Codex with its own folder, `~/.appling/codex`
  (`APPLING_CODEX_HOME` moves it), even when `CODEX_HOME` is set. Its
  conversations, sign-in and Codex settings are kept apart from the owner's.
- Appling therefore needs its own Codex sign-in, once: **Settings → AI
  connections → Sign in to Codex** starts Codex's browser sign-in for that
  folder; its output, including the sign-in link, goes to
  `appling-sign-in.log` there. Sign-in messages now point there instead of
  plain `codex login`.
- The new folder starts with only the default model, effort, approval
  reviewer and service tier from `~/.codex/config.toml`, so builds behave as
  before. No sign-in, projects, plugins, MCP servers or hooks are copied.
- A project whose saved Codex session is not in the new folder (or was
  archived) continues in a fresh session from its saved handoff instead of
  failing, and its token count starts from zero.
- The 417 earlier Appling conversations in Codex's index were archived (not
  deleted). Codex refused 2 because another program was still writing to them
  ("already has an active writer"); they stay listed until archived in the
  desktop app.

**Validation:** `python -m pytest tests` and `cd ui && npm test && npm run
build` pass. Real Codex 0.164.0 checks: ephemeral threads cannot be resumed
after a restart, and archived ones need unarchiving, so neither fits; a
separate folder does. Browser check of the Settings button with a stand-in
`codex`: `docs/evidence/codex-own-folder-sign-in.jpg`. **Not checked:** a real
sign-in and build in the new folder, which needs the owner's sign-in.

## 2026-11-26: Windows support and a Copilot fix

**Fixed:** Copilot "Test connection" failed with "The CLI exited without a
model response", and Copilot builds lost their output. Copilot sends its
answer and then a closing event with no text, and that empty event replaced
the answer.

**New: Appling runs natively on Windows.** Until now it ran only on Linux and
macOS, so on Windows it had to be started inside WSL. The reasons were Unix-only
calls: file locks (`fcntl`), process groups (`os.killpg`, `start_new_session`),
the `ps` command and uvicorn's `fd=` option. What changed:
- `start.bat`, `stop.bat`, `status.bat` and `scripts\setup-browser.bat`.
- One helper, `appling/procs.py`, now starts, stops and locks for every
  program Appling runs. On Windows each program runs in a job object, so
  stopping a task also stops everything it started, and a force-quit Appling
  cannot leave programs running. On Linux and macOS behaviour is unchanged.
- The server receives its reserved socket directly, which works everywhere.
  On Windows the port is held exclusively, so a second program cannot share it.
- npm programs (`codex`, `copilot`, `claude`) are found through PATH and
  started through Node, so prompts are never re-read by `cmd.exe`.
- The Windows settings that programs need to find their sign-ins
  (`USERPROFILE`, `APPDATA` and others) are passed on, with names matched
  whatever their case.
- The server runs Python in UTF-8 mode, so project files are not read in the
  local code page. It runs with a hidden console, so the `git` and `npm`
  commands it starts don't open windows.
- Project file names are compared with forward slashes on every system.
- `.gitattributes` keeps `.sh` files LF and `.bat` files CRLF, so a Windows
  checkout no longer breaks the shell scripts.

**Not done:** Copilot and Claude receive the prompt on the command line, which
Windows limits to 32,767 characters; Codex uses a pipe and is not affected.
Leftover cleanup at start and `appling.recovery` remain Linux and macOS only. On Windows the first isn't needed, because jobs end a force-quit
server's programs.

**Validation:** backend (301) and interface (82) suites pass on macOS. The
server was started, served the page, refused a second program on its port and
shut down cleanly. The Windows-only parsing (npm wrappers, setting names) is
tested on macOS. **Nothing has run on Windows yet**: the job objects, file
locks, `.bat` launchers and the AI programs on Windows are untested.

## 2026-11-25: reliability fixes and a build-mode choice

**Fixes (both branches):**
- A builder that edits approved files (requirements, checks, prototype, block
  plan) no longer leaves the project stuck. Appling puts the approved version
  back and tells the owner.
- Claude and Copilot tasks end after 30 minutes of silence, not 30 minutes in
  total.
- A missing or signed-out Codex, Claude or Copilot is reported in plain words
  before any work starts.
- Planned-mode repair tasks no longer fail with "Task ownership is missing".
- A project whose folder is gone can be deleted. The delete message names the
  real Archive folder.
- Work copies of finished reviews and integrated workers are removed.
- Progress updates count steps from engines other than Codex.
- Apps may not point into Appling's own folder. Files that do are sent back
  to the builder.
- `/change` and `/replan` explain themselves on a direct project.
- Programs left running by a force-quit or crashed Appling (AI programs, test
  commands, phone previews) are stopped at the next start. Appling records
  each program it starts and signals one only when its process id and start
  time both match the record. Anything it cannot prove is its own is left
  running and named in the server log.

**New:** the setup form asks how to build the app: one builder step by step,
or blocks built in parallel. Settings lists blocks mode too.

**Not done:** leftovers from a crash that happened before this fix are not
cleaned, because nothing recorded them. The WhatsApp bridge and helper
processes that share Appling's own process group are not recorded either.

**Validation:** backend and interface test suites pass. The setup form and
Settings were checked in a browser on `block_branch` against a separate
scratch data folder: both choices appear, each one is stored on the new
project, and Settings lists all three modes. Evidence is in
`docs/evidence/build-mode-browser-check-20261125.txt`. No AI model was used
in that check, and the leftover cleanup was exercised with a stand-in
process, not with a real crashed build.

## 0.2.0 beta, 2026-11-21: direct mode is the default again

**What changed:** new projects follow requirements → clickable design → one
builder → independent QA. The builder runs on Codex with its native helpers
turned on, so Codex can start parallel subagents when that helps. Existing
projects keep the mode they were created with.

**Why:** blocks mode worked end to end on two real projects, but nearly every
real run uncovered a new problem in the extra stages: the block plan, the
merge step and library reuse. Small apps don't need those stages, and fewer
moving parts means fewer places to fail. Blocks mode stays in the code, and
`block_branch` keeps it as the default.

## 0.2.0 beta, 2026-11-19 to 2026-11-20: blocks mode

This build mode splits an app into reusable blocks.

**How it works:**
- A planner splits the approved requirements into independent blocks plus a
  project-specific body.
- Blocks are built in parallel. Appling runs each block's own tests itself.
- Blocks that pass are saved to a shared library at `~/.appling/blocks/`. A
  saved block is marked verified once it passes unchanged in a second project.

**Owner controls:**
- A stuck block can be left for later without stopping the rest.
- The owner can type instructions for a stuck block.
- `/change` updates the requirements after a build and rebuilds only the
  parts that changed.

**Fixes from the real runs:**
- Library blocks are installed before they are tested.
- Blocks with hidden imports are not saved to the library.
- A reused block must bring the blocks it depends on.
- The project lockfile is refreshed for workspaces.

**Other changes:**
- Small apps get small plans.
- The requirements writer adds only the checks the owner needs.
- A "decide small questions for me" option, on by default.
- A warning when a browser tab is stale after a restart.

**Tested on real projects:**
- **u_bot:** 28 checks passed and 0 failed. The rest wait on owner accounts.
- **model_check:** a small app that reused two library blocks. 11 checks
  passed and 0 failed.

## 0.1, 2026-11-17 to 2026-11-19: first versions

**Foundation:**
- Started as an independent studio, copying the original interface without
  importing the original code.
- Model connections for Claude, Codex and Ollama, with live model lists and
  a Test button.
- Appling can be started in the background, with stop and status scripts.

**How builds are approved and checked:**
- The owner approves the acceptance criteria. QA results are recorded per
  check, and QA can pass in part.
- The owner decides the scope.
- Progress is described in plain language.
