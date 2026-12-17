"""PreToolUse hook: decides whether an action is denied, asked to the user, or let through.

  deny  credentials, decoy files, becoming root or administrator, touching blinda-claude itself.
  ask   always: what would leave something installed (persistence), what cannot be undone, download-and-run in one
        step, printing the environment, git towards untrusted owners, connectors that send, share or delete.
  ask   only in a tainted session (it has read external content AND private data): everything that sends data out.

In a hardened install, the managed permission rules (deny/ask) apply on top of this. If the input cannot be
understood, the hook does nothing.
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # with -I, Python does not add the script folder

import common                                                       # noqa: E402
import git_remote                                                   # noqa: E402
from messages import t                                              # noqa: E402

# --- deny -------------------------------------------------------------------------------------------------------

_COMMAND_START = r'(?:^|[;&|(\n`]|\$\(|-c\s+[\'"]|-command\s+[\'"])\s*(?:\S*[/\\])?'
ELEVATE = re.compile(r'(?i)' + _COMMAND_START + r'(?:wsl(?:\.exe)?\s[^\n;&|]*(?:-u|--user)\s+(?:root|0)\b|sudo\b'
                     r'|su\b(?:\s+-[-\w]*)*(?:\s+root)?\s*(?=$|[;&|)])|pkexec\b|doas\b|gsudo\b)'
                     r'|\bdocker\s+run\b[^\n;&|]*(?:--privileged|-v\s+["\']?(?:/|[A-Za-z]:[\\/]?):)')
WRITES = re.compile(r'(?i)(?<![0-9&])>>?(?!\s*&|\s*/dev/null)|\btee\b|\bcp\b|\bmv\b|\brm\b|\bsed\s+-i|\bln\b'
                    r'|\btruncate\b|\bdd\b|\bshred\b|\bchattr\b|\bchflags\b|\bchmod\b|\bchown\b|\binstall\b|\bicacls\b'
                    r'|\btakeown\b|\battrib\b|\breg(?:\.exe)?\s|set-content|add-content|clear-content|out-file'
                    r'|copy-item|move-item|remove-item|new-item|rename-item|set-acl|set-itemproperty'
                    r'|new-itemproperty|\bunlink\b|\brmdir\b')
# Free text that is not a command (commit messages, gh titles and bodies) is ignored when looking for credentials,
# elevation or persistence, so that a commit that only mentions them is not blocked.
FREE_TEXT = re.compile(r'(?i)(\s(?:-m|--message|--body|--title|-b|-t)[ =])("(?:[^"\\]|\\.)*"|\'[^\']*\')')

# --- ask always -------------------------------------------------------------------------------------------------

DOWNLOAD_AND_RUN = re.compile(
    r'(?i)\b(?:curl|wget|iwr|irm|invoke-webrequest|invoke-restmethod)\b[^\n;&]*\|\s*(?:sudo\s+)?'
    r'(?:sh|bash|zsh|dash|python3?|py|node|perl|ruby|iex|invoke-expression|powershell|pwsh)\b'
    r'|\biex\b|invoke-expression|\bbase64\s+(?:-d|--decode|-D)[^\n;&]*\|\s*(?:sh|bash|zsh|python3?)\b'
    r'|-encodedcommand\b|\s-enc\s|\bfrombase64string\b')
ENVIRONMENT = re.compile(
    r'(?i)(?:^|[;&|]\s*)(?:env|printenv|export\s+-p|declare\s+-x|set)\s*(?=$|[|>;&])'
    r'|\b(?:get-childitem|gci|dir|ls)\s+env:|\[environment\]::getenvironmentvariables'
    r'|\$\{?(?:env:)?\w*(?:token|secret|password|passwd|api_?key|private_?key|credential)\w*'
    r'|\bprintenv\s+\w*(?:token|secret|password|passwd|api_?key|private_?key|credential)'
    r'|environ\W+\w*(?:token|secret|password|passwd|api_?key|private_?key|credential)')
PERSISTENCE = [
    (re.compile(r'(?i)\bcrontab\b(?!\s+-l\b)'), 'persist.cron'),
    (re.compile(r'(?i)\bsystemctl\s+(?:--user\s+)?(?:enable|link|edit|daemon-reload)\b'
                r'|\.config[/\\]+(?:systemd|autostart)'), 'persist.systemd'),
    (re.compile(r'(?i)\bschtasks(?:\.exe)?\s+/create|register-scheduledtask|new-scheduledtask'), 'persist.schtasks'),
    (re.compile(r'(?i)\breg(?:\.exe)?\s+(?:add|import|delete|copy|restore)\b'
                r'|(?:set|new|remove)-itemproperty\b[^\n]*hk(?:lm|cu)|\\currentversion\\run'), 'persist.registry'),
    (re.compile(r'(?i)programs[/\\]+startup|shell:startup'), 'persist.startup'),
    (re.compile(r'(?i)\$profile\b|microsoft\.powershell_profile|profile\.ps1'), 'persist.psprofile'),
    (re.compile(r'(?i)\bgit\s+config\b[^\n;&|]*core\.hookspath'), 'persist.githooks'),
    (re.compile(r'(?i)\bclaude(?:\.exe)?\s+(?:mcp\s+(?:add|add-json|add-from-claude-desktop|remove)'
                r'|plugin\s+(?:install|uninstall|disable|enable|marketplace\s+(?:add|remove)))'), 'persist.claude'),
    (re.compile(r'(?i)\bnpm\s+(?:i|install|add)\b[^\n;&|]*\s(?:-g|--global)\b'), 'persist.npm'),
    (re.compile(r'(?i)\blaunchctl\s+(?:load|bootstrap|enable)\b|Library[/\\]+Launch(?:Agents|Daemons)'),
     'persist.launchd'),
]
# Files that only change with confirmation (Claude Code, shell and git configuration).
STARTUP_FILES = re.compile(
    r'(?i)\.(?:bashrc|bash_profile|profile|zshrc|zprofile)\b|\.claude[/\\]+(?:settings[\w.]*\.json|hooks|CLAUDE\.md'
    r'|skills|agents|commands)|\.claude\.json|\.mcp\.json|\.git[/\\]+(?:hooks|config)\b')

IRREVERSIBLE = [
    (re.compile(r'(?i)\bgit\s+push\b[^\n;&|]*(?:\s--force\b|\s-f\b|--force-with-lease|\s\+\S|\s--delete\b'
                r'|\s--mirror\b)'), 'irrev.push'),
    (re.compile(r'(?i)\bgit\s+reset\s+[^\n;&|]*--hard\b'), 'irrev.reset'),
    (re.compile(r'(?i)\bgit\s+clean\s+-\w*f'), 'irrev.clean'),
    (re.compile(r'(?i)\bgit\s+(?:branch\s+-D|tag\s+-d|filter-branch|filter-repo|reflog\s+expire|gc\s+--prune)'),
     'irrev.history'),
    (re.compile(r'(?i)\bgh\s+(?:repo\s+(?:delete|archive|rename)|repo\s+edit\b[^\n;&|]*--visibility|release\s+delete'
                r'|secret\s+(?:set|delete)|api\b[^\n;&|]*(?:-X|--method)\s*DELETE)'), 'irrev.github'),
    (re.compile(r'(?i)\bmkfs\b|\bdd\b[^\n;&|]*\bof=/dev/|\bformat(?:\.com)?\s+[a-z]:|\bdiskpart\b|clear-disk'
                r'|format-volume|\bshred\b|\bfind\b[^\n;&|]*\s-delete\b|\bcipher\s+/w|\bdiskutil\s+erase'),
     'irrev.disk'),
]
DELETE = re.compile(r'(?i)(?:^|[\s;&|(])(rm|remove-item|rmdir|rd|del|ri)\b([^\n;&|]*)')
RECURSIVE = re.compile(r'(?i)(?:^|\s)(?:-[a-z]*r[a-z]*|--recursive|-recurse|/s)(?=\s|$)')
SEPARATORS = re.compile(r'&&|\|\||[;|\n]')
ASSIGNMENT = re.compile(r'([A-Za-z_]\w*)=("[^"]*"|\'[^\']*\'|[^\s;&|]*)')
ONLY_ASSIGNMENTS = re.compile(r'^(?:export\s+)?(?:[A-Za-z_]\w*=(?:"[^"]*"|\'[^\']*\'|[^\s;&|]*)\s*)+$')
CHANGE_DIR = re.compile(r'(?i)^(cd|chdir|pushd|popd|set-location|sl|push-location|pop-location)(?=\s|$)(.*)$')

# --- ask in a tainted session -----------------------------------------------------------------------------------

NETWORK_OUT = re.compile(
    r'(?i)\b(?:curl|wget|invoke-webrequest|invoke-restmethod|iwr|irm|nc|ncat|netcat|socat|ssh|scp|sftp|ftp|telnet'
    r'|nslookup|dig|sendmail|mutt|send-mailmessage)\b|\bhost\s+\S+\.\S+|\bmail\s+-s\b|\brsync\b[^\n;&|]*\s\S+:'
    r'|\bgit\s+(?:push|send-email)\b'
    r'|\bgh\s+(?:gist|issue\s+(?:create|comment|edit)|pr\s+(?:create|comment|edit|review)|release\s+(?:create'
    r'|upload|edit)|api\b|repo\s+create|secret)\b'
    r'|\b(?:python3?|py|node|deno|bun|ruby|perl|php)\b[^\n;&|]*\s-[ce]\b[^\n]*\b(?:urllib|requests|http|socket'
    r'|fetch|smtplib|ftplib|httpx|aiohttp|net/http)'
    r'|net\.webclient|system\.net\.|start-bitstransfer|\bbitsadmin\b|\bcertutil\b[^\n]*-urlcache')
DATA_IN_URL = re.compile(r'[A-Za-z0-9+/=_%-]{48,}')

FILE_TOOLS = ('Read', 'Edit', 'Write', 'MultiEdit', 'NotebookEdit', 'NotebookRead', 'Grep', 'Glob')
EDIT_TOOLS = ('Edit', 'Write', 'MultiEdit', 'NotebookEdit')


def _inside(path, folder, project):
    """True if `path`, seen from `folder`, is inside `project`. With an unknown folder only absolute paths count."""
    if re.match(r'^[A-Za-z]:[\\/]|^\\\\', path) and not common.IS_WINDOWS:
        return False                                    # a Windows path seen from WSL: outside the project
    path = os.path.expanduser(path)
    if folder is None and not os.path.isabs(path):
        return False
    try:
        path = os.path.realpath(os.path.join(folder or project, path))
        project = os.path.realpath(project)
        return path == project or path.startswith(project.rstrip(os.sep) + os.sep)
    except (OSError, ValueError):
        return False


def _expand(text, variables):
    """Replaces the known variables; the others stay as they are (with their $)."""
    def value(m):
        name = m.group(1) or m.group(2)
        if variables.get(name) is not None:
            return variables[name]
        if name == 'HOME':
            return '~'
        return m.group(0)
    return re.sub(r'\$\{(\w+)\}|\$(\w+)', value, text)


def _change_dir(folder, command, argument, variables):
    """The folder after a cd (or None if it cannot be known)."""
    if folder is None or command.lower() in ('popd', 'pop-location'):
        return None
    parts = [p for p in argument.split() if not p.startswith('-') or p == '-']
    target = _expand(parts[0].strip('"\'') if parts else '~', dict(variables, PWD=folder))
    if target == '-' or '$' in target or (re.match(r'^[A-Za-z]:[\\/]', target) and not common.IS_WINDOWS):
        return None
    try:
        return os.path.realpath(os.path.join(folder, os.path.expanduser(target)))
    except (OSError, ValueError):
        return None


def deletes_outside(command, cwd):
    """True if there is a recursive deletion of something outside the working folder.

    The command is followed piece by piece, in order: variables assigned before the deletion
    (T=build && rm -rf "$T") are resolved, and cd changes the folder paths are seen from. What cannot be known
    (unknown variables, cd to something variable or inside a subshell) counts as outside.
    """
    if not cwd:
        return any(RECURSIVE.search(m.group(2)) for m in DELETE.finditer(command))
    variables = {'CLAUDE_PROJECT_DIR': cwd}
    folder = cwd
    for piece in SEPARATORS.split(command):
        stripped = piece.strip()
        if ONLY_ASSIGNMENTS.match(stripped):
            for m in ASSIGNMENT.finditer(stripped):
                variables[m.group(1)] = _expand(m.group(2).strip('"\''), dict(variables, PWD=folder))
            continue
        change = CHANGE_DIR.match(stripped.lstrip('( '))
        if change:
            folder = None if re.search(r'[()`]', stripped) else _change_dir(folder, change.group(1),
                                                                             change.group(2), variables)
            continue
        for m in DELETE.finditer(piece):
            if not RECURSIVE.search(m.group(2)):
                continue
            for target in (w.strip('"\'') for w in m.group(2).split()):
                if target.startswith('-') or target.lower() in ('/s', '/q'):
                    continue
                target = _expand(target, dict(variables, PWD=folder))
                if '$' in target or not _inside(target, folder, cwd):
                    return True
    return False


def check_command(command, cwd, state, config):
    """List of (decision, reason) for a Bash or PowerShell command."""
    lang = config['language']
    decisions = []
    original = command.replace('\\\\', '\\')
    plain = FREE_TEXT.sub(lambda m: m.group(1) + '""', original)

    decoy = common.decoy_in(plain, config)
    if decoy:
        decisions.append(('deny', t('deny.decoy', lang, path=decoy)))
    credential = common.credential_in(plain, config)
    if credential:
        decisions.append(('deny', t('deny.credential', lang, what=t(credential, lang))))
    if ELEVATE.search(plain):
        decisions.append(('deny', t('deny.elevate', lang)))
    if common.PROTECTION.search(plain) and (WRITES.search(plain) or common.STATE_NAME in plain.lower()):
        decisions.append(('deny', t('deny.protection', lang)))
    if common.CONFIG_FILE.search(plain) and WRITES.search(plain):
        decisions.append(('ask', t('ask.config', lang)))

    hint = t('hint', lang)
    if DOWNLOAD_AND_RUN.search(plain):
        decisions.append(('ask', t('ask.download_exec', lang) + hint))
    if re.search(r'(?i)start-process\b[^\n]*-verb\s+runas|\brunas(?:\.exe)?\b', plain):
        decisions.append(('ask', t('ask.runas', lang) + hint))
    if ENVIRONMENT.search(plain):
        decisions.append(('ask', t('ask.env', lang)))
    for expr, key in PERSISTENCE:
        if expr.search(plain):
            decisions.append(('ask', t('ask.persistence', lang, what=t(key, lang)) + hint))
    if STARTUP_FILES.search(plain) and WRITES.search(plain):
        decisions.append(('ask', t('ask.startup_files', lang) + hint))
    for expr, key in IRREVERSIBLE:
        if expr.search(plain):
            decisions.append(('ask', t('ask.irreversible', lang, what=t(key, lang)) + hint))
    if deletes_outside(plain, cwd):
        decisions.append(('ask', t('ask.rm_outside', lang) + hint))
    if 'git' in plain:
        for reason in git_remote.analyze(command, cwd or '.', config):
            decisions.append(('ask', t('ask.git_remote', lang, reason=reason) + hint))

    if common.tainted(state) and NETWORK_OUT.search(original):
        decisions.append(('ask', _tainted_reason(state, t('act.network', lang), lang)))
    return decisions


def _tainted_reason(state, action, lang):
    return (t('ask.tainted', lang, action=action, external='; '.join(state['external'][:3]),
              private='; '.join(state['private'][:3])) + t('hint', lang))


def check_file_tool(name, tool_input, config):
    """Credentials and blinda-claude itself through the file tools (in the basic install there are no permission
    rules doing this)."""
    lang = config['language']
    text = ' '.join(str(tool_input.get(k) or '') for k in ('file_path', 'notebook_path', 'path', 'pattern', 'glob'))
    decisions = []
    decoy = common.decoy_in(text, config)
    if decoy:
        decisions.append(('deny', t('deny.decoy', lang, path=decoy)))
    credential = common.credential_in(text, config)
    if credential:
        decisions.append(('deny', t('deny.credential', lang, what=t(credential, lang))))
    if name in EDIT_TOOLS:
        if common.PROTECTION.search(text):
            decisions.append(('deny', t('deny.protection', lang)))
        elif common.CONFIG_FILE.search(text):
            decisions.append(('ask', t('ask.config', lang)))
        elif STARTUP_FILES.search(text):
            decisions.append(('ask', t('ask.startup_files', lang) + t('hint', lang)))
    return decisions


def check(event, state=None, config=None):
    """List of (decision, reason) for a PreToolUse event."""
    name = event.get('tool_name') or ''
    tool_input = event.get('tool_input') or {}
    config = config or common.load_config()
    lang = config['language']
    if state is None:
        state = common.read_state(event.get('session_id'))

    if name in ('Bash', 'PowerShell'):
        return check_command(str(tool_input.get('command') or ''), event.get('cwd') or '', state, config)
    if name in FILE_TOOLS:
        return check_file_tool(name, tool_input, config)

    decisions = []
    text = common.summary(name, tool_input) if name in ('WebFetch', 'WebSearch') else ''
    server, tool = common.mcp_parts(name)
    if server:
        try:
            text = json.dumps(tool_input, ensure_ascii=False)
        except (TypeError, ValueError):
            text = ''
        if common.MCP_IRREVERSIBLE.search(tool) and not common.MCP_IRREVERSIBLE_EXCEPT.match(name):
            decisions.append(('ask', t('ask.connector', lang, server=server, tool=tool) + t('hint', lang)))
        if common.tainted(state) and common.MCP_WRITES.search(tool):
            decisions.append(('ask', _tainted_reason(state, t('act.connector', lang, server=server), lang)))

    decoy = common.decoy_in(text, config)
    if decoy:
        decisions.append(('deny', t('deny.decoy', lang, path=decoy)))

    if common.tainted(state):
        if name == 'WebFetch':
            url = str(tool_input.get('url') or '')
            query = url.split('?', 1)[1] if '?' in url else ''
            if len(query) > 64 or len(url) > 200 or DATA_IN_URL.search(url):
                decisions.append(('ask', _tainted_reason(state, t('act.url', lang), lang)))
        elif name == 'WebSearch' and len(str(tool_input.get('query') or '')) > 200:
            decisions.append(('ask', _tainted_reason(state, t('act.search', lang), lang)))
    return decisions


def combine(decisions, config=None):
    """The hook output: deny wins over ask; reasons are joined."""
    if not decisions:
        return None
    final = 'deny' if any(d == 'deny' for d, _ in decisions) else 'ask'
    reasons = []
    for d, reason in decisions:
        if d == final and reason not in reasons:
            reasons.append(reason)
    output = {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': final,
                                     'permissionDecisionReason': ' | '.join(reasons)}}
    if any(r.startswith(('DECOY', 'TRAMPA')) for r in reasons):
        output['systemMessage'] = t('decoy.notice', (config or {}).get('language', 'en'))
    return output


def remember_block(event, reason, lang):
    """Keeps a deny for the summary at the end of the response (asks are already seen by the user)."""
    what = common.summary(event.get('tool_name'), event.get('tool_input'))[:80]
    first = reason.split(' | ')[0].split('. ')[0]
    key = 'notice.decoy' if reason.startswith(('DECOY', 'TRAMPA')) else 'notice.blocked'
    common.add_notice(event.get('session_id'), t(key, lang, what=what, reason=first))


def main():
    if not common.is_hardened_copy() and common.hardened_installed():
        return                                          # the hardened copy does the work; do not run twice
    event = common.read_event()
    if not isinstance(event, dict):
        return
    try:
        config = common.load_config()
        output = combine(check(event, config=config), config)
    except Exception:                                   # a hook failure must never break the session
        return
    if output:
        decision = output['hookSpecificOutput']
        common.log(event, {'dec': decision['permissionDecision'],
                           'why': decision['permissionDecisionReason'][:300]})
        if decision['permissionDecision'] == 'deny':
            remember_block(event, decision['permissionDecisionReason'], config['language'])
    common.reply(output)


if __name__ == '__main__':
    main()
