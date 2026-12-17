# 📝 Changelog

All notable changes to blinda-claude are listed here. Newest first.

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
  Startup folder, PowerShell profile, git hooks, MCP servers and plugins, global npm packages, launchd), configuration
  files of [Claude Code](https://github.com/anthropics/claude-code), the shell and git, irreversible git, GitHub and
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
