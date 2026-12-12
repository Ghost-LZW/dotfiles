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
