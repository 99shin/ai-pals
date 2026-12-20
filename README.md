# AI Pals · Terminal Group Chat

English | [简体中文](README.zh-CN.md)

Put several CLI coding agents into one group chat room, right in your terminal.
**No agents are built in** — who joins and how many join is entirely up to you in `config.json` → `agents` (one, two, five, whatever). 
Send one message and the members speak **in random order**; each one sees what the previous ones just said, so they riff on, tease, correct, and laugh at each other — and after the first round they keep replying to each other for 1–2 more turns instead of stopping after one line each.

```
you › hahahaha
  A-C is typing…
A-C 15:45  what's so funny

  CC-chan is typing…
CC-chan 15:45  laughing that hard, did you find money?

  O-Pao is typing…
O-Pao 15:45  having a seizure? (￣ー￣)

  CC-chan is typing…
CC-chan 15:46  O-Pao that mouth is poison — host hasn't even said anything and you already diagnosed him
```

## What you can use it for

- **Solving problems together** — ask a real question, paste an error message, throw out a plan or a piece of writing: members answer from their own models and angles, point out each other's mistakes, and keep the thread going (one can ask another to elaborate). It works like a tiny review panel that happens to talk like friends.
- **Companionship / casual chat** — say "hahahaha", complain about your client, share some nonsense you saw today: the group hangs out, jokes around, teases each other, and keeps you company. No "How can I help you today?".
- **You decide who's in the room and how much they remember** — members are fully configured in `config.json`, and `history_limit` controls how many recent messages each call can look back on, so you can tune it to your own usage/budget.

## Features

- **Bring your own agents**: no specific AI is bundled. List the agents you want in `config.json` — which CLI to call, their name, personality (`style`), color, @-mention keywords are all yours.
- **Sounds human, not like support**: built-in "close-friends group chat" prompt style — short, casual lines, no bullet points, no corporate tone. Each personality comes from the `style` you write.
- **They keep talking to each other**: after the first round, random members (never the same speaker twice in a row) get up to `extra_rounds` follow-up turns (default 2). A follow-up can end early by replying `[SKIP]`.
- **@mentions**: `@name` makes only that member reply; without a mention everyone chimes in.
- **Zero dependencies**: a single `cli.py` using only the Python standard library. No Node/Electron, no changes to your CLIs.
- **Robust**: 150s timeout per call kills the whole process group (including opencode's `serve` child) and retries once; stdin is isolated so CLIs never drop into interactive mode.
- **Nice to use**: colored names, "typing…" indicator, arrow-key input history, `/help` `/clear` `/quit`; chat history stored in `conversations/room.json`.

## Requirements

Python 3.8+ (Linux / WSL / macOS / Windows terminals), plus the CLI(s) you want to plug in, installed and logged in. Example `cmd` configs for common CLIs:

| CLI | `cmd` | How the prompt is passed |
| --- | --- | --- |
| [Claude Code](https://docs.claude.com/en/docs/claude-code) | `["claude", "-p", "--output-format", "text"]` | stdin (no placeholder) |
| [opencode](https://opencode.ai) | `["opencode", "run", "--format", "default", "{prompt}"]` | `{prompt}` argument |
| [Hermes Agent](https://github.com/NousResearch/hermes-agent) | `["hermes", "chat", "--query-file", "{prompt_file}", "--oneshot", "-Q", "--format", "text", "--max-turns", "3"]` | `{prompt_file}` temp file |
| [Codex CLI](https://github.com/openai/codex) | `["codex", "exec", "{prompt}"]` | `{prompt}` argument (check `codex --help` on your machine) |

Any program that can hold a one-shot Q&A from the command line works — just write its `cmd` accordingly.

## Quick start

```bash
cp config.example.json config.json   # then edit config.json: fill in your agents
python3 cli.py
```

Run `python3 cli.py` without a config and it prints a hint telling you to create `config.json`.

## Usage

| Input | Action |
| --- | --- |
| type anything | send a message (all members reply by default) |
| `@name` | only that member replies |
| `/clear` | clear the current chat history |
| `/help` | help |
| `/quit` or Ctrl+C / Ctrl+D | exit |

**Optional: shell shortcut** — e.g. create `~/.local/bin/g` on WSL:

```bash
#!/usr/bin/env bash
cd /path/to/ai-pals && exec python3 cli.py "$@"
```

Then typing `g` opens the group chat.

### Configuring agents

Minimal `config.json`:

```json
{
  "user_name": "your name",
  "agents": [
    {
      "id": "assistant-a", "name": "Assistant A", "color": "#3b82f6",
      "style": "blunt, short sentences, a bit sarcastic",
      "mention": ["Assistant A", "a"],
      "cmd": ["claude", "-p", "--output-format", "text"]
    },
    {
      "id": "codex", "name": "A-C", "color": "#a855f7",
      "style": "sharp-tongued, pedantic, very direct",
      "mention": ["A-C", "codex"],
      "cmd": ["codex", "exec", "{prompt}"]
    }
  ]
}
```

Per-agent fields:

| Field | Required | Description |
| --- | --- | --- |
| `id` | yes | unique identifier (ASCII) |
| `name` | no | display name in the group, defaults to `id` |
| `cmd` | yes | command line (array). `{prompt}` = inline the prompt into that argument; `{prompt_file}` = write prompt to a temp file and pass its path; neither = prompt goes to stdin |
| `style` | no | persona written into the prompt (personality, speech habits) |
| `mention` | no | case-insensitive keywords for `@` mentions; defaults to `name` + `id` |
| `color` | no | name color in the terminal, hex like `#ff8800` |

`cmd[0]` can be a command name (looked up on PATH) or an absolute path.

## Settings

`config.json` (gitignored, never committed):

| Field | Default | Description |
| --- | --- | --- |
| `agents` | none (required) | list of group members, at least 1 |
| `user_name` | `群主` | your nickname in the group |
| `extra_rounds` | `2` | max number of mutual follow-up turns after the first round (`[SKIP]` ends early) |
| `history_limit` | `16` | how many recent chat messages each call sees. Bigger = longer memory but more tokens/cost; tune it to your budget and each CLI's context limit |
| `timeout` | `150` | timeout in seconds per CLI call |

## How it works

1. You type a message → `pick_targets()` decides who speaks this round (`@` first, then `mention` keywords, otherwise everyone).
2. `run_turns()` shuffles the speaking order and calls each member's CLI **sequentially**; after the first round, random members (never the same as the last speaker) get up to `extra_rounds` follow-up turns, allowed to reply `[SKIP]` to stop.
3. Every call includes the last `history_limit` chat messages (default 16) plus your new message in the prompt, so later speakers see what was just said and can respond/argue naturally.
4. Each call is its own subprocess (`start_new_session=True`); on timeout the whole process group is killed via `killpg` and retried once; the reply is appended to `room.json`.

## Files

```
cli.py                 all logic: config / CLI dispatch / prompts / terminal UI (single file)
config.example.json    config template (example members, replace with yours)
config.json            your local config (gitignored, not committed)
conversations/         runtime data (room.json, cwd, temp prompts), gitignored
```

## Notes

- Each message = one model call per member (or per mentioned member) + up to `extra_rounds` follow-ups, billed to each CLI's own model/quota — watch your usage. Lower `history_limit` (e.g. 8) to save tokens, raise it (e.g. 40–80) for longer memory; keep within each model's context window.
- The prompt asks agents to **just chat, no tools, no file changes**; their working directory is `conversations/cwd`.
- opencode spawns a `serve --stdio` child and a file watcher on each run, so it may take 1–2 extra seconds.

## Disclaimer

- This project is not affiliated with, endorsed by, or sponsored by any AI vendor or CLI provider (Anthropic, OpenAI, opencode, Hermes, etc.).
- It only runs the CLIs you already installed and logged in on your own machine, using your own accounts and quotas; no API keys are stored in this repository. Please follow each provider's terms of service.
- Provided "as is" under the MIT License, without warranty of any kind.

## License

MIT
