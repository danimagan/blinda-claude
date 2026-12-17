# 🔒 Security policy

[Español](SECURITY.md) · **English**

blinda-claude is a security tool, so a flaw in it matters. Thank you for reporting it privately.

> [!NOTE]
> This document is the **policy**: how to report, which versions are supported, what is in scope, and the history of
> reviews. The **security model** (threats, layers of defence, what the hardened mode guarantees, remaining risks,
> good practices and how to check the install yourself) is in the [security guide](docs/SEGURIDAD.en.md).

## 📮 Reporting a vulnerability

Use GitHub's **private vulnerability reporting**:
[report a vulnerability](https://github.com/danimagan/blinda-claude/security/advisories/new) (or the
**Security** tab of the repository, then **Report a vulnerability**).

> [!CAUTION]
> Do not open a public issue or pull request for a vulnerability: a public bypass helps attackers before it is fixed.

Please include:

- the blinda-claude version and your system (Windows, Linux, WSL or macOS);
- the mode: basic (plugin only) or hardened (managed settings);
- the exact command, tool call or content that shows the problem;
- what happened and what you expected.

This is a small project maintained on a best-effort basis. You will get an answer as soon as possible, and we will
agree with you when to publish the details. You will be credited in the advisory if you want.

## ✅ Supported versions

| Version | Supported |
|---|---|
| 0.1.x (latest) | ✅ |
| Older | ❌ |

## 🎯 Scope

| | In scope |
|---|---|
| ✅ | A way for Claude, a project or a plugin to switch off, change or work around the **hardened install** (managed settings, hooks in the system folder, append-only log) without the user's action. |
| ✅ | Installer mistakes: files or folders writable by the user, a log that is not append-only, permissions wider than documented. |
| ✅ | A simple, realistic command that reads a **listed credential** or sends data out of a **tainted session** without being denied or asked. |
| ✅ | Input that makes a hook run code, write outside its state and log folders, or break the session. |
| ✅ | Invisible text that reaches Claude without being removed, or visible text that is removed by mistake. |

| | Out of scope |
|---|---|
| ❌ | Heavily obfuscated commands that slip past the patterns: this is a known limit (see [remaining risks](docs/SEGURIDAD.en.md#-remaining-risks-and-limits)). Reports with a simple fix are still welcome as normal issues. |
| ❌ | Switching off the basic mode in `/plugin`: the basic mode is not meant to resist the user. |
| ❌ | Attacks that already need administrator or root rights, including `wsl.exe -u root` against a hardened install made only inside WSL. |
| ❌ | Prompt injections that a model follows without needing anything blinda-claude should have blocked or asked. |
| ❌ | Vulnerabilities in [Claude Code](https://github.com/anthropics/claude-code) itself: report them to Anthropic as its [security policy](https://github.com/anthropics/claude-code/security/policy) explains. |

## 🚧 Limits

blinda-claude is one layer of protection, not a guarantee: patterns can be bypassed, there is no sandbox, a hook that
fails lets the action through, and nothing resists an administrator or root. The full list, with what the hardened mode
guarantees and what it does not, is in the [security guide](docs/SEGURIDAD.en.md#-remaining-risks-and-limits).

## 🧪 Security reviews and tests

### Automated tests

`tests/test_hooks.py` has 45 tests (many with sub-cases) that run on every push in GitHub Actions on Linux, Windows
and macOS, with [Python](https://github.com/python/cpython) 3.10 and 3.14. They check, among other things:

| Area | What is tested |
|---|---|
| Credentials | Every entry of the credential list is denied in shell commands and in the file tools; look-alikes (`.env.example`, `key.rs`, commit messages that mention `.env` or `sudo`) are not. |
| Decoy | A configured decoy file or folder is denied with an alarm, also when a command only lists the folder; the hardened deny rules cover what is inside a folder (`path/**`); nothing happens without a decoy. |
| Root and administrator | `sudo`, `su`, `wsl -u root`, `pkexec`, `doas`, `gsudo` and privileged containers are denied. |
| Self-protection | Writing to the managed settings, the hardened folder, the log, the session state or the plugin files is denied; changing the configuration file asks. |
| Always asks | Download-and-run, environment dumps, persistence, irreversible git, GitHub and disk actions, recursive deletion outside the project. The command is followed in order: variables take the value they had before the deletion, an assignment in front of `rm` does not count, `cd` changes the folder, and unknown variables or folders ask. |
| [Git](https://github.com/git/git) remotes | Untrusted owners ask; configured owners and local paths do not. |
| Tainted session | The full sequence: external content, then private data, then a network send that asks; the notice reaches the end-of-response summary. |
| Injection | English and Spanish phrases, fake system tags, dangerous commands, invisible Unicode text (removed from the output, keeping its shape); emoji flags, ZWJ sequences and the base64 of images and PDFs are not flagged. |
| Managed settings | The generated drop-in for Windows, Linux and macOS: deny rules, bypass mode disabled, hook paths, `wslInheritsWindowsSettings` only on Windows. Every hook command, the plugin's included, uses `python -I -B`. The hardened ones use an interpreter with an absolute path (never one from the PATH) and exit with code 2 if it is missing, and relative paths or paths with dangerous characters are refused. |
| Robustness | A bad or missing configuration gives the defaults; bad input makes the hooks do nothing. |

The plugin was also tried in a real [Claude Code](https://github.com/anthropics/claude-code) session
(`claude --plugin-dir .`): the rules arrived at session start, and `crontab -e` was stopped with the expected reason.

### Findings in use, 2026-12-17 (fixed in version 0.1.2)

| # | Severity | Finding | Risk | Fix |
|---|---|---|---|---|
| 1 | 🟠 Medium | **Writable `__pycache__` folder.** While installing the hardened mode on Windows, a `__pycache__` folder appeared next to the installed hooks. [Python](https://github.com/python/cpython) created it when it ran the hooks from a [Claude Code](https://github.com/anthropics/claude-code) started as administrator and, because of the `CREATOR OWNER` rule inherited from `Program Files`, the user had full control over it even without elevation. | A program running as the user, without administrator rights, could leave code there that [Python](https://github.com/python/cpython) would load instead of the `.py` files, and change what the hooks do. Claude could not: the rules deny it any write to that folder. | ✅ Hooks run with `python -B`; the installer sets the Administrators group as owner and explicit permissions without `CREATOR OWNER`, and removes anything that is not its own without following links; `scripts/status.py` warns. [Full explanation](docs/SEGURIDAD.en.md#-finding-1-in-012-the-__pycache__-folder). |
| 2 | 🟠 Medium | **Interpreter looked up in the PATH.** The hardened hooks were started with `python3` or `python`, whichever the PATH found first. | A fake `python3` in a folder the user can write, such as `~/.local/bin`, which on many systems comes before `/usr/bin`, silently switched the hardened hooks off. The `deny`/`ask` rules and the auto mode rules still applied. | ✅ The hooks run the absolute path of the interpreter, fixed at install time (in WSL, `/usr/bin/python3`); if it is missing, the action is blocked; the installers refuse to install if anyone other than an administrator or root can change the interpreter or its folders; `scripts/status.py` shows the interpreter and warns if it is looked up in the PATH. [Full explanation](docs/SEGURIDAD.en.md#-finding-2-in-012-the-interpreter-from-the-path). |

### Review of 2026-12-17 (version 0.1.0)

**Scope:** the setup skill (`skills/setup/SKILL.md`) and the scripts it runs or tells the user to run:
`scripts/status.py`, `scripts/build_managed.py`, `scripts/install-unix.sh` and `scripts/install-windows.ps1`.

**Method:** a focused source review with the [security-audit](https://github.com/cloudflare/security-audit-skill)
skill in its guidance mode (one reviewer, not a full audit). The question was whether a process running as the user,
for example Claude after a prompt injection, could use the skill or the installers, which run as root or
administrator, to cross a boundary.

| # | Severity | Finding | Status |
|---|---|---|---|
| 1 | 🟠 Medium | The installers copied the user's configuration and the hooks with root or administrator rights and followed symbolic links. A link planted in the configuration folder (for example, to a protected system file) would have been copied into a world-readable place. | ✅ Fixed: files are opened without following links, must be plain files with a single link and under 1 MB, must be inside the expected folder, and the configuration is parsed and written back as JSON. On Windows, reparse points are refused in the file and in its folders. |
| 2 | 🟡 Low | `install-unix.sh` found the user's home folder with `eval`. | ✅ Fixed: it reads the password database. |
| 3 | 🟡 Low | The installers run code from a folder the user can write (the plugin folder), as any installer started from a user folder does. Something that changed those files before the install would run as root or administrator. On Windows, a [Python](https://github.com/python/cpython) installed only for the user is in the same situation. | 📝 Documented: the README and the setup skill say to install from a trusted copy, before Claude works on untrusted content, and the Windows installer warns about a per-user [Python](https://github.com/python/cpython). |
| 4 | ⚪ Info | When a hardened copy exists, the plugin hooks stay quiet to avoid running twice. If [Claude Code](https://github.com/anthropics/claude-code) does not load the managed file (for example, an old version in WSL that ignores `wslInheritsWindowsSettings`), no hook runs. | 📝 Accepted: `scripts/status.py` and `/status` show whether the managed file is loaded. |
| 5 | ✅ None | `SKILL.md` has no hidden or invisible characters; `allowed-tools` is limited to `Read` and the status script; it never tells Claude to run the installers or any elevated command. | — |

These reviews lower the risk; they do not prove that there are no defects. Reports are welcome (see above).
