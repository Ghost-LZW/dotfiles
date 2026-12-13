# dotfiles

Shell, git, vim and tmux setup for macOS and Linux (Debian/Ubuntu), managed with
[chezmoi](https://www.chezmoi.io/) and usable by any user: everything personal (name, email, proxy,
machine-only environment) lives in the machine's own chezmoi data file, never in this repository.

What it sets up:

- zsh with [oh-my-zsh](https://ohmyz.sh/) (theme of your choice, autojump, git, vi-mode, autosuggestions,
  syntax highlighting), `PATH` with `~/.local/bin`, `~/bin`, `~/.cargo/bin` and Homebrew first, in
  interactive and non-interactive shells alike.
- `pexec CMD...` to run one command through a proxy, when a proxy is configured.
- git with diff-so-fancy and git-lfs; vim with vim-plug; tmux with [oh-my-tmux](https://github.com/gpakosz/.tmux).
- The packages these need (Homebrew on macOS, apt on Debian/Ubuntu).
- An installed Codex CLI kept at the minimum version in `.chezmoiscripts/run_onchange_after_codex-min-version.sh.tmpl`
  (upgraded the way it was installed: Homebrew cask, npm, or its own updater; never installed where absent). Raise the
  `$min` line there and the next `chezmoi apply` runs it again.
- Claude Code's auto-compact window for each gateway model (see below).

## Claude Code Artifacts

Every `chezmoi apply` runs `.chezmoiscripts/run_after_claude-artifacts.sh.tmpl` with Python 3.
It sets `enableArtifact` to `false` and `env.CLAUDE_CODE_DISABLE_ARTIFACT` to `"1"`, preserving
other settings and environment variables. It runs offline, independently of auto-compact.
To run just this step from a checkout, use `python3 .claude-autocompact/merge.py --disable-artifacts`.

Both hooks use the paths listed below. Fixed settings paths accept any JSON object. Under the
profile globs, an object needs a Claude Code schema, a recognized setting such as `enableArtifact`,
`modelSettings` or `enabledPlugins`, a `hooks` or `permissions` object, or an `env` object with
a `CLAUDE_` or `ANTHROPIC_` key or a top-level `model`. Both hooks skip backup, generated and
expired filenames and profile directories. The Artifacts hook reports malformed JSON and continues.

If no settings are found and Claude Code is on PATH or in a standard install location, the hook
creates `~/.claude/settings.json` with only those two settings (file mode 0600, new directory 0700).
It leaves an existing invalid file in place. Without settings or an installation it does nothing.

## Claude Code auto-compact windows

Claude Code only knows the context windows of Claude models. For other models served through an Anthropic-style
gateway it assumes a window, so long sessions can overflow the real one. At every `chezmoi apply`,
`.chezmoiscripts/run_after_claude-autocompact.sh.tmpl`:

1. runs `.claude-autocompact/generate.py`, which reads `/v1/models` from the gateways this machine already uses (the
   `ANTHROPIC_BASE_URL` and key in its Claude Code settings files, or `~/.config/claude-autocompact/sources.json`)
   and writes `~/.local/state/claude-autocompact/windows.json` on this machine only: for every non-Claude model whose
   window the gateway declares (`max_input_tokens_source` `operator` or `documented`), about 90% of
   `max_input_tokens`, rounded down to 10k, keyed by the id without `[1m]`, bare and with `anthropic-compat/`. A value
   in `~/.config/claude-autocompact/measured.json` (`{"<model id>": <tokens>}`) wins. A gateway that cannot be read
   keeps its previous entries;
2. runs `.claude-autocompact/merge.py`, which writes those values into every Claude Code settings file on the machine
   (`~/.claude/settings.json`, `$CLAUDE_CONFIG_DIR/settings.json`, `~/.config/claude/settings.json` and
   `setting.json`, `~/.claude-ag-settings.json`, `~/.claude-config/settings.json`,
   `~/.config/astergate/claude/settings.json`, `~/.config/agent-profiles/*.json`, `~/.config/claude-ag/*.json`,
   `~/.persona/profiles/*/settings.json`). It changes only `autoCompactWindow` under `modelSettings`, keeps other keys,
   indent, mode and symlinks, keeps a value set lower by hand, lowers one set above the table (a value it wrote itself,
   recorded in `~/.local/state/claude-autocompact/written.json`, follows the table both ways), and caps values at the
   file's own `env.CLAUDE_CODE_AUTO_COMPACT_WINDOW`.

Neither step ever fails the apply (they need `python3`). Model names and windows are never committed here. Where
chezmoi does not run, the same two steps by hand from a checkout: `python3 .claude-autocompact/generate.py && python3
.claude-autocompact/merge.py [FILE ...]`. Sources for `generate.py` (`--source NAME=SPEC` or `sources.json`):
`settings:PATH`, `url:URL` with a key from `env:VAR`, `keychain:SERVICE` or `op:op://…`, `file:PATH` (a saved
`/v1/models` response), or `command:SHELL` (prints the `/v1/models` JSON, e.g. `generate.py --fetch` run where the
gateway is reachable). Keys are read at run time and never printed or written.

`CLAUDE_CODE_AUTO_COMPACT_WINDOW` in a session's environment overrides all of this: Claude Code then uses that one
number for every model and refuses `/autocompact`. `/autocompact` in a session still changes the window for that
session's model.

## Add a machine

1. Install chezmoi (`brew install chezmoi`, or `sh -c "$(curl -fsLS get.chezmoi.io)" -- -b ~/.local/bin`).
   On macOS install [Homebrew](https://brew.sh) first.
2. `chezmoi init https://github.com/Ghost-LZW/dotfiles` asks for your git name and email, an oh-my-zsh theme,
   an optional proxy (`host:port`) and whether to install vim plugins. The answers go to
   `~/.config/chezmoi/chezmoi.toml`.
3. Optional: environment variables only this machine needs go in the same file and are exported by `~/.zshenv`:

   ```toml
   [data.env]
     CLAUDE_CONFIG_DIR = "$HOME/.config/claude"
   ```

4. `chezmoi diff`, look at what would change (back up anything you want to keep), then `chezmoi apply`.
5. `chezmoi verify` exits 0 when the machine matches. Open a new terminal.

To update later: `chezmoi update`.

## Machine-only files

Things that belong to one machine (secrets, tool installers' lines, extra aliases) never go in this repo:

| File | Read by |
| --- | --- |
| `~/.config/zsh/env.d/*.zsh` | every zsh (`~/.zshenv`) |
| `~/.config/zsh/local.d/*.zsh` | interactive zsh (`~/.zshrc`), after oh-my-zsh, so it can override anything |
| `~/.gitconfig.local` | git (included last by `~/.gitconfig`) |
| `~/.vim/plugins.local.vim` | vim (`Plug` lines, inside the vim-plug block of `~/.vimrc`) |

When an installer appends to `~/.zshenv`, `~/.zshrc` or `~/.gitconfig`, `chezmoi diff` shows it: move those lines
into one of these files, then `chezmoi apply`.
