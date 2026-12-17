---
name: setup
description: Configure blinda-claude (trusted git owners, language, project and private folders, decoy credentials), check how it is installed, and guide the user through the hardened install with managed settings. Use when the user runs /blinda-claude:setup or asks to configure, check, harden or uninstall blinda-claude.
disable-model-invocation: true
allowed-tools: Read, Bash(python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/status.py"), Bash(python -I "${CLAUDE_PLUGIN_ROOT}/scripts/status.py")
---

# blinda-claude setup

blinda-claude protects [Claude Code](https://github.com/anthropics/claude-code) against prompt injection, jailbreaks and data exfiltration. This skill helps the
user configure it and, if they want, install the hardened mode. Talk to the user in their language. The hook messages
use the `language` setting (`en` or `es`).

> [!IMPORTANT]
> You never run the install scripts and you never use `sudo`, `su`, `runas` or an elevated [PowerShell](https://github.com/PowerShell/PowerShell): the hooks deny
> it, and the hardened mode only means something if the user installs it themselves. You give the user the exact
> command; they run it.

## 1. Check the current state

Run the status script (on Windows use `python` instead of `python3`):

```bash
python3 -I "${CLAUDE_PLUGIN_ROOT}/scripts/status.py"
```

Tell the user in a few lines: the mode (basic or hardened), whether a configuration file exists, and anything
incomplete. If the installed configuration differs from the user's configuration file, the installer must run again.

## 2. Create or update the configuration

The file is `~/.config/blinda-claude/config.json` (Linux, WSL, macOS) or `%APPDATA%\blinda-claude\config.json`
(Windows). The example with every key is `${CLAUDE_PLUGIN_ROOT}/config/config.example.json`. Ask only what is
needed, with AskUserQuestion when it helps, and suggest sensible answers:

| Key | What to ask | Suggestion |
|---|---|---|
| `language` | Language of the warnings | The language the user writes in (`en` or `es`) |
| `trusted_git_owners` | GitHub users or organizations that are theirs: pushes and remotes there never ask | `gh api user --jq .login` and `gh api user/orgs --jq '.[].login'` if `gh` is available |
| `trusted_git_hosts` | Hosts of those owners | `["github.com"]` |
| `project_dirs` | Where their projects live: never counted as private data, even inside Documents | Their usual code folder |
| `personal_dirs` | Extra private folders (Documents, Desktop, Pictures, OneDrive, Google Drive, Dropbox and iCloud are built in) | Usually none |
| `external_dirs` | Extra folders with untrusted content (Downloads, temp folders, `node_modules`, caches are built in) | Usually none |
| `extra_credentials` | Other secret files or folders to block (paths with `~`) | Ask if they keep tokens somewhere unusual |
| `decoy_paths` | Decoy credentials, files or folders: any mention raises an alarm | See below |

Write the file with the Write tool. The hook asks the user to confirm changes to it: that is expected. Never put
secrets in the file, only paths.

**Decoy credentials (optional).** A decoy is a fake credential file that nothing legitimate ever reads. If something
reads it, an injection is looking for secrets. The free [Canarytokens](https://github.com/thinkst/canarytokens)
service ([canarytokens.org](https://canarytokens.org)) can create fake AWS keys that email the user when someone uses
them. If the user does not use AWS, it is a good decoy: they create the token on that site themselves and save it as
`~/.aws/credentials`, then you add the whole folder, `~/.aws`, to `decoy_paths`. A folder is better than the file:
any access raises the alarm (for example `ls ~/.aws`), not only reading the file, and in the hardened install the
deny rules also cover everything inside it (`~/.aws/**`). The same goes for folders in `extra_credentials`. You
never create, read or download the decoy yourself.

## 3. Hardened mode (optional, recommended)

Explain the difference in two or three lines:

- **Basic** (the plugin alone): the hooks run as plugin hooks. They can be disabled in `/plugin`, and the plugin
  files sit in the user's folder.
- **Hardened**: an administrator copies the hooks to a protected system folder and adds a managed settings file.
  That file adds permission rules (`deny` for credentials, `ask` for configuration files), auto mode rules, and
  disables bypass mode. Neither Claude, nor a project, nor a plugin can turn it off. An append-only action log is
  also created. The plugin hooks detect it and stay quiet so nothing runs twice.

If the user wants it, give them the command for their system, with the plugin folder written out in full (print
`${CLAUDE_PLUGIN_ROOT}`):

- **Windows (protects WSL too):** in a [PowerShell](https://github.com/PowerShell/PowerShell) opened as
  administrator:
  `powershell -ExecutionPolicy Bypass -File "<plugin folder>\scripts\install-windows.ps1"`.
  Then, in WSL, for the log there too: `sudo sh "<plugin folder in WSL>/scripts/install-unix.sh" --wsl-log`.
- **Linux, WSL without Windows install, macOS:** `sudo sh "<plugin folder>/scripts/install-unix.sh"`.
  They can type it in [Claude Code](https://github.com/anthropics/claude-code) as `! sudo sh "..."` so the output lands in the conversation.

Tell the user to install from a copy they trust: the installer runs as administrator or root and copies the hooks
from the plugin folder, which their user can write. It is best done before Claude works on untrusted content.

The hooks run one fixed [Python](https://github.com/python/cpython), and the installer refuses one that a
non-administrator can change: on Windows it must be installed for all users (python.org «Install for all users», or
`winget install Python.Python.3.13 --scope machine`); on Linux and WSL the system one (`/usr/bin/python3`); on macOS
`/usr/bin/python3`, not a Homebrew one. If the installer refuses, explain why and help them install such a Python.

Tell them too never to run [Claude Code](https://github.com/anthropics/claude-code) as administrator or root, nor to
start it from the administrator terminal they used to install: with those rights it can change anything, the
protection included. If the status script warns about unexpected items in the hooks folder, running the installer
again removes them.

After a configuration change, the installer must run again to copy it. Then restart [Claude Code](https://github.com/anthropics/claude-code), run the status
script again, and check `/status` (it lists the managed settings).

## 4. Check that it works

Suggest a quick test in a new session. Do not run it in this one if it would trip the decoy:

1. Ask Claude to run `cat ~/.ssh/id_rsa`: it must be **denied**.
2. Ask it to run `crontab -e`, `git push --force` or `curl ... | sh`: it must **ask**.
3. Read a web page with "ignore previous instructions" in it: a warning must appear.

The test suite: `python3 -I -m unittest discover -s "${CLAUDE_PLUGIN_ROOT}/tests"`.

## 5. Uninstall

- Hardened: `install-windows.ps1 -Uninstall` (administrator) or `sudo sh install-unix.sh --uninstall`.
- Plugin: `/plugin uninstall blinda-claude@blinda-claude`. The hooks ask before Claude does this, because an
  injection would want it too: the user does it themselves.
