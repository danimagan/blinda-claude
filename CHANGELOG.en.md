# 📝 Changelog

[Español](CHANGELOG.md) · **English**

All notable changes to blinda-claude are listed here. Newest first.

## 🩹 0.1.2 - 2026-12-17

### 🔒 Security

- **Hooks folder on Windows**: if [Claude Code](https://github.com/anthropics/claude-code) ever ran as administrator,
  [Python](https://github.com/python/cpython) created a `__pycache__` folder next to the hooks. Because of the
  `CREATOR OWNER` rule of `Program Files`, that folder stayed writable by the user, who could leave code there that
  [Python](https://github.com/python/cpython) would load instead of the protected `.py` files. Now:
  - the hooks run with `python -B` and do not write `__pycache__`;
  - the Windows installer makes the Administrators group the owner of the installed folders and files (the owner
    can always change the permissions) and gives them explicit permissions without `CREATOR OWNER`: full control for
    Administrators and SYSTEM, read for users;
  - both installers remove anything that is not theirs from the hooks folder, without following links;
  - `scripts/status.py` warns if anything like that is left.
- **Interpreter of the hardened hooks**: it was looked up as `python3` or `python` in the PATH. A fake `python3` in a
  folder the user can write, such as `~/.local/bin` (which on many systems comes before `/usr/bin`), silently switched
  the hardened hooks off; the `deny`/`ask` rules and the auto mode rules still applied. Now:
  - the hardened hooks run the **absolute path** of the interpreter, fixed at install time; in WSL, with the Windows
    install, always `/usr/bin/python3`;
  - if that interpreter is missing, the hook that runs before each tool exits with code 2 and
    [Claude Code](https://github.com/anthropics/claude-code) blocks the action instead of running it unprotected; the
    other hooks exit with 1 (a visible error that does not block), because 2 in the `Stop` hook would keep Claude from
    ever finishing its answer;
  - the installers refuse to install if anyone other than an administrator or root can change the interpreter or the
    folders it is in. New options to go on anyway, with a warning: `-AllowUserWritablePython` (Windows) and
    `--allow-user-writable-python` (Linux, WSL and macOS). `install-unix.sh --wsl-log` also checks `/usr/bin/python3`;
  - in the hardened mode, writing to `~/.local/bin` or `~/bin` (folders that often come first in the PATH) with the
    file tools asks for confirmation;
  - `scripts/build_managed.py` accepts `--python` and `--wsl-python`;
  - `scripts/status.py` shows the hooks interpreter and warns if the hooks look it up in the PATH (an install from an
    older version).

  In basic mode, the plugin hooks still use the `python3` or `python` found in the PATH.
- **Log on Windows**: the installer stops if it cannot set the permissions of the action log, instead of going on
  silently.

  If you already had the hardened mode, run the installer again: `scripts/status.py` tells you if it is needed.

### 📝 Documentation

- **New documents**: the [technical documentation](docs/TECNICO.en.md) (files, hook events, how each thing is
  detected, configuration, managed settings, Windows and WSL, the installers step by step, the log,
  `scripts/status.py`, tests and development) and the [security guide](docs/SEGURIDAD.en.md) (threat model, layers of
  defence, what the hardened mode guarantees, remaining risks, good practices, how to check the install yourself, and
  this finding explained step by step). Both also in Spanish.
- **README reorganized** so you find straight away how to install, configure, check, update and uninstall, with a new
  «Update» section and a version badge. The technical details move to the new documents.
- `SECURITY.en.md` links to the security guide, and the setup skill reminds you never to run
  [Claude Code](https://github.com/anthropics/claude-code) as administrator or root.

## 🩹 0.1.1 - 2026-12-17

### ✨ Added

- **Plugin icon**: `.claude-plugin/icon.png` (1024 px), with its source in `assets/icon.svg` (a turquoise shield
  with a padlock). It also heads the README.
- **Marketplace description**, and `plugin.json` declares `network.hosts: []`: the plugin does not connect to
  anything. `claude plugin validate` now only warns about the name.

### 🔧 Changed

- **Decoy as a folder**: the documentation and the setup skill now suggest adding the whole `~/.aws` folder to
  `decoy_paths`, not only `~/.aws/credentials`, if you do not use AWS. Then any access raises the alarm (for
  example `ls ~/.aws`), not only reading the file.

### 🐛 Fixed

- **Recursive deletion outside the project** (security fix). The command is now followed piece by piece, in order:
  - Variables take the value they had **before** the deletion. Before, the last assignment in the command was
    used, so `T=/etc; rm -rf "$T"; T=build` did not ask.
  - An assignment in front of the command (`T=build rm -rf "$T"`) does not count, because the shell expands `$T`
    before it applies: it asks.
  - `cd`, `pushd` and `Set-Location` change the folder that paths are seen from: `cd / && rm -rf build` now asks,
    and `$PWD` means that folder.
  - What cannot be known counts as outside and asks: unknown variables, `cd` to something variable or inside a
    subshell, and `popd`.
- **No more false «long base64 block» warnings** when Claude reads images and PDFs: the Read tool returns them as
  base64.
- **Folders in `decoy_paths` and `extra_credentials`** are now fully covered in the hardened install: the deny
  rules include their contents (`path/**`), not only the exact path.

## 🎉 0.1.0 - 2026-12-17

First public release.

### ✨ Added

- **[Claude Code](https://github.com/anthropics/claude-code) plugin** with its own marketplace: install it with
  `/plugin marketplace add danimagan/blinda-claude` and `/plugin install blinda-claude@blinda-claude`.
- **Denied always:** credentials (SSH and GPG keys, key files, [Claude Code](https://github.com/anthropics/claude-code)
  credentials, the [GitHub CLI](https://github.com/cli/cli) token, git credentials, `.env` files, cloud and registry
  credentials, browser profiles, the system credential store), decoy files, becoming root or administrator, and
  changes to blinda-claude itself.
- **Asks always:** download-and-run, printing the environment, persistence (cron, systemd, scheduled tasks, registry,
  Startup folder, [PowerShell](https://github.com/PowerShell/PowerShell) profile, git hooks, MCP servers and plugins,
  global npm packages, launchd), configuration files of [Claude Code](https://github.com/anthropics/claude-code), the shell and git, irreversible git, GitHub and
  disk actions, recursive deletion outside the project, git remotes and pushes to untrusted owners, running as
  administrator, and connectors that send, share, publish or delete.
- **Tainted sessions:** once a session has read external content and private data, network sends, URLs that carry
  data, very long searches and connector writes ask first.
- **Warnings after each tool:** injection phrases in English and Spanish, fake system tags, dangerous commands, long
  base64 blocks and invisible Unicode text, which is also removed before Claude reads it.
- **Session rules** injected at the start of every session, and a **🛡️ security summary** at the end of each
  response.
- **Action log** in JSON lines.
- **Hardened mode:** installers for Windows (which also covers WSL) and for Linux, WSL and macOS. They add a
  managed settings drop-in with permission rules, auto mode rules and bypass mode disabled, copy the hooks to a
  system folder and create an append-only log.
- **`/blinda-claude:setup` skill** to configure the plugin, check its state and guide the hardened install.
- **Messages in English and Spanish** (`language` setting).
- Tests on Ubuntu, Windows and macOS with [Python](https://github.com/python/cpython) 3.10 and 3.14.
