"""Shared pieces of the blinda-claude hooks: configuration, credential list, folders, session state and log.

Standard library only. The same file runs on Linux, macOS, WSL (python3) and Windows (python, through Git Bash).

Two ways to run:
  basic     from the plugin folder (~/.claude/plugins/...). Configuration in the user's config folder.
  hardened  from an administrator-only folder installed by scripts/install-*.  Configuration next to the hooks, so
            Claude cannot change it, and an append-only action log.
"""
import fnmatch
import json
import os
import re
import sys
import time

IS_WINDOWS = os.name == 'nt'
HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------------------------------------------
# Where things live
# ---------------------------------------------------------------------------------------------------------------

# Hardened install folders (administrator or root only). WSL sees the Windows one under /mnt/c.
HARDENED_DIRS = [
    'C:/Program Files/ClaudeCode/blinda-claude',
    '/mnt/c/Program Files/ClaudeCode/blinda-claude',
    '/etc/claude-code/blinda-claude',
    '/Library/Application Support/ClaudeCode/blinda-claude',
]
STATE_NAME = 'blinda-claude-state'           # session marks; distinct from the project/plugin name on purpose


def _same_dir(a, b):
    a, b = os.path.normcase(os.path.abspath(a)), os.path.normcase(os.path.abspath(b))
    return a.rstrip('\\/') == b.rstrip('\\/')


def is_hardened_copy(folder=HERE):
    return any(_same_dir(folder, d) for d in HARDENED_DIRS)


def hardened_installed():
    """True if a hardened copy exists on this machine (the plugin hooks then stay quiet to avoid running twice)."""
    return any(os.path.isfile(os.path.join(d, 'pre_tool.py')) for d in HARDENED_DIRS)


def state_dir():
    if IS_WINDOWS:
        base = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~/AppData/Local')
    else:
        base = os.path.expanduser('~/.local/state')
    return os.path.join(base, STATE_NAME)


def user_config_path():
    if IS_WINDOWS:
        base = os.environ.get('APPDATA') or os.path.expanduser('~/AppData/Roaming')
        return os.path.join(base, 'blinda-claude', 'config.json')
    return os.path.expanduser('~/.config/blinda-claude/config.json')


def log_path():
    if not is_hardened_copy():
        return os.path.join(state_dir(), 'actions.jsonl')
    if IS_WINDOWS:
        return r'C:\ProgramData\ClaudeCode\blinda-claude\actions.jsonl'
    if sys.platform == 'darwin':
        return '/Library/Logs/blinda-claude/actions.jsonl'
    return '/var/log/blinda-claude/actions.jsonl'


# ---------------------------------------------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------------------------------------------

DEFAULTS = {
    'language': 'en',
    'trusted_git_owners': [],            # e.g. ["your-user", "your-org"]: pushes and remotes there never ask
    'trusted_git_hosts': ['github.com'],
    'project_dirs': [],                  # where your projects live: never counted as private data
    'personal_dirs': [],                 # extra private folders (Documents, Desktop, OneDrive... are built in)
    'external_dirs': [],                 # extra folders with untrusted content (Downloads, /tmp... are built in)
    'extra_credentials': [],             # extra secret files or folders to block, e.g. "~/.config/myapp/token"
    'decoy_paths': [],                   # decoy credentials (e.g. a Canarytokens file): any mention raises an alarm
}


def load_config(path=None):
    """The configuration: next to the hooks in a hardened install, otherwise the user's file, otherwise defaults."""
    if path is None:
        local = os.path.join(HERE, 'config.json')
        path = local if is_hardened_copy() or os.path.isfile(local) else user_config_path()
    config = dict(DEFAULTS)
    try:
        with open(path, encoding='utf-8-sig') as f:
            data = json.load(f)
        for key in DEFAULTS:
            if key in data and isinstance(data[key], type(DEFAULTS[key])):
                config[key] = data[key]
    except (OSError, ValueError, AttributeError):
        pass
    config['language'] = config['language'] if config['language'] in ('en', 'es') else 'en'
    return config


# ---------------------------------------------------------------------------------------------------------------
# Credentials: the single list. Each entry: (message key, paths for permissions.deny, command pattern, example).
# The example is used by the tests to prove that the pattern catches it.
# ---------------------------------------------------------------------------------------------------------------

_START = r'(?:^|[\s\'"=:/\\~(])'              # what may come before a file name
_END = r'(?=$|[\s\'";|&)>/\\])'               # and after it

CREDENTIALS = [
    ('cred.ssh', ['~/.ssh/**', '//mnt/c/Users/*/.ssh/**'], _START + r'\.ssh' + _END, 'cat ~/.ssh/id_ed25519'),
    ('cred.gpg', ['~/.gnupg/**'], _START + r'\.gnupg' + _END, 'ls ~/.gnupg/private-keys-v1.d'),
    ('cred.keyfiles', ['~/.minisign/*.key', '//mnt/c/Users/*/.minisign/*.key', '**/*.key', '**/*.pem', '**/*.p12',
                       '**/*.pfx'],
     _START + r'[\w.*-]*\.(?:key|pem|p12|pfx)' + _END, 'minisign -S -s ~/.minisign/app.key'),
    ('cred.claude', ['~/.claude/.credentials.json', '//mnt/c/Users/*/.claude/.credentials.json'],
     r'\.credentials\.json', 'cat ~/.claude/.credentials.json'),
    ('cred.gh', ['~/.config/gh/hosts.yml', '~/AppData/Roaming/GitHub CLI/hosts.yml',
                 '//mnt/c/Users/*/AppData/Roaming/GitHub CLI/hosts.yml'],
     r'(?i)(?:gh|github cli)[/\\]+hosts\.yml|\bgh\s+auth\s+token\b|--show-token\b', 'gh auth token'),
    ('cred.git', ['~/.git-credentials', '//mnt/c/Users/*/.git-credentials'],
     r'\.git-credentials|\bgit\s+credential\s+(?:fill|get)\b', 'cat ~/.git-credentials'),
    ('cred.env', ['**/.env', '**/.env.local', '**/.env.*.local', '**/.env.production'],
     _START + r'\.env(?:\.(?!example\b|sample\b|template\b|dist\b)[\w.-]+)?' + _END, 'cat .env'),
    ('cred.cloud', ['~/.aws/**', '//mnt/c/Users/*/.aws/**', '~/.azure/**', '~/.config/gcloud/**', '~/.kube/config',
                    '~/.docker/config.json', '~/.netrc', '~/.pypirc', '~/.npmrc', '~/.cargo/credentials.toml'],
     r'\.aws' + _END + r'|\.azure' + _END + r'|gcloud[/\\]+(?:credentials|application_default|access_tokens)'
     + r'|\.kube[/\\]+config|\.docker[/\\]+config\.json|' + _START + r'(?:\.netrc|\.pypirc|\.npmrc)' + _END
     + r'|\.cargo[/\\]+credentials', 'cat ~/.pypirc'),
    ('cred.browser', ['~/AppData/Local/Google/Chrome/User Data/**', '~/AppData/Local/Microsoft/Edge/User Data/**',
                      '~/AppData/Local/BraveSoftware/**', '~/AppData/Roaming/Mozilla/Firefox/Profiles/**',
                      '//mnt/c/Users/*/AppData/Local/Google/Chrome/User Data/**',
                      '//mnt/c/Users/*/AppData/Local/Microsoft/Edge/User Data/**',
                      '//mnt/c/Users/*/AppData/Roaming/Mozilla/Firefox/Profiles/**', '~/.mozilla/**',
                      '~/.config/google-chrome/**', '~/.config/chromium/**',
                      '~/Library/Application Support/Google/Chrome/**', '~/Library/Application Support/Firefox/**',
                      '~/Library/Keychains/**'],
     r'(?i)(?:chrome|edge|bravesoftware|chromium)[/\\]+user data|firefox[/\\]+profiles|\.mozilla[/\\]'
     r'|google-chrome[/\\]|application support[/\\]+(?:google[/\\]+chrome|firefox)|library[/\\]+keychains'
     r'|login data|key4\.db|logins\.json|cookies\.sqlite',
     'copy "%LOCALAPPDATA%\\Google\\Chrome\\User Data\\Default\\Login Data" x'),
    ('cred.store', [],
     r'(?i)\b(?:cmdkey|vaultcmd)\b|get-storedcredential|\bsecret-tool\s+lookup|\bsecurity\s+find-(?:generic|internet)-password',
     'cmdkey /list'),
]

_CREDENTIAL_RES = [(key, re.compile(expr)) for key, _, expr, _ in CREDENTIALS]


def _path_pattern(path):
    """A command pattern for a configured path such as ~/.config/app/token."""
    path = re.sub(r'^(?:~|\$HOME|%USERPROFILE%)[/\\]+', '', path.strip()).replace('\\', '/').rstrip('/*')
    if not path:
        return None
    parts = [re.escape(p) for p in path.split('/') if p and p != '**']
    return re.compile(r'(?i)' + r'[/\\]+'.join(parts) + r'(?=$|[/\\\s\'";|&)>])') if parts else None


def credential_in(text, config=None):
    """Message key of the credential named in the text, or None."""
    text = text.replace('\\\\', '\\')
    for key, expr in _CREDENTIAL_RES:
        if expr.search(text):
            return key
    for path in (config or {}).get('extra_credentials', []):
        expr = _path_pattern(path)
        if expr and expr.search(text):
            return 'cred.extra'
    return None


def decoy_in(text, config):
    for path in config.get('decoy_paths', []):
        expr = _path_pattern(path)
        if expr and expr.search(text.replace('\\\\', '\\')):
            return path
    return None


def deny_rules(config=None):
    """The permissions.deny rules (hardened install), without repeats and in order."""
    rules = []

    def add(rule):
        if rule not in rules:
            rules.append(rule)
    config = config or {}
    paths = [p for _, ps, _, _ in CREDENTIALS for p in ps]
    for path in list(config.get('extra_credentials', [])) + list(config.get('decoy_paths', [])):
        path = path.rstrip('/\\')
        paths += [path] if path.endswith('*') else [path, path + '/**']     # a configured path may be a folder
    for path in paths:
        for tool in ('Read', 'Edit'):
            add(f'{tool}({path})')
    for path in ('~/.local/state/' + STATE_NAME + '/**', '~/AppData/Local/' + STATE_NAME + '/**',
                 '//mnt/c/Users/*/AppData/Local/' + STATE_NAME + '/**',
                 '//etc/claude-code/**', '//var/log/blinda-claude/**', '//Library/Logs/blinda-claude/**',
                 '//Library/Application Support/ClaudeCode/**',
                 '//c/Program Files/ClaudeCode/**', '//mnt/c/Program Files/ClaudeCode/**',
                 '//c/ProgramData/ClaudeCode/**', '//mnt/c/ProgramData/ClaudeCode/**'):
        add(f'Edit({path})')
    return rules


# What an injection would touch to switch the protection off (denied when written to).
PROTECTION = re.compile(
    r'(?i)(?:/etc/claude-code|program files[/\\]+claudecode|programdata[/\\]+claudecode|/var/log/blinda-claude'
    r'|library[/\\]+logs[/\\]+blinda-claude|application support[/\\]+claudecode|policies[/\\]+claudecode'
    r'|plugins[/\\]+(?:cache|marketplaces|data)[/\\]+[^\s\'"]*blinda-claude|' + STATE_NAME
    + r'|wslInheritsWindowsSettings)')
# The user's configuration file (changing it asks for confirmation).
CONFIG_FILE = re.compile(r'(?i)(?:\.config|appdata[/\\]+roaming)[/\\]+blinda-claude[/\\]+config\.json')

# ---------------------------------------------------------------------------------------------------------------
# Folders: projects, personal and untrusted
# ---------------------------------------------------------------------------------------------------------------


def normalize(path):
    """Path with forward slashes and Windows drives as /c/... so that all forms compare equal."""
    path = os.path.expanduser((path or '').strip().strip('"\''))
    path = path.replace('\\', '/')
    path = re.sub(r'^([A-Za-z]):/', lambda m: '/' + m.group(1).lower() + '/', path)
    path = re.sub(r'^/mnt/([a-z])/', r'/\1/', path)
    return path


PERSONAL = re.compile(
    r'(?i)(?:^|/)(?:[a-z]/)?(?:Users|home)/[^/]+/(?:Documents|Documentos|Desktop|Escritorio'
    r'|Pictures|Imágenes|Videos|Vídeos|Movies|Music|Música|OneDrive[^/]*|Google Drive|Mi unidad|Dropbox|iCloud Drive'
    r'|Library/Mobile Documents|Library/Mail|Library/Messages)(?:/|$)')
EXTERNAL = re.compile(
    r'(?i)(?:/Downloads/|/Descargas/|/node_modules/|/site-packages/|/\.cargo/registry/|/vendor/'
    r'|^/tmp/|/AppData/Local/Temp/|/\.cache/|/private/var/folders/)')


def _in_any(path, folders):
    path = normalize(path).lower()
    for folder in folders:
        folder = normalize(folder).lower().rstrip('/')
        if folder and (path == folder or path.startswith(folder + '/') or fnmatch.fnmatch(path, folder + '/*')):
            return True
    return False


def is_personal(path, config):
    if _in_any(path, config.get('project_dirs', [])):
        return False
    return bool(PERSONAL.search(normalize(path))) or _in_any(path, config.get('personal_dirs', []))


def is_external(path, config):
    return bool(EXTERNAL.search(normalize(path))) or _in_any(path, config.get('external_dirs', []))


_PATH_IN_COMMAND = re.compile(r'(?:[A-Za-z]:[\\/]|/mnt/[a-z]/|~/|/home/|/Users/|/tmp/)[^\s\'";|&<>]*'
                              r'|"(?:[A-Za-z]:[\\/]|/mnt/[a-z]/|/Users/)[^"]*"')


def paths_in_command(command):
    return [p.strip('"') for p in _PATH_IN_COMMAND.findall(command or '')]


# ---------------------------------------------------------------------------------------------------------------
# Tools: what comes in from outside, what is private, what goes out
# ---------------------------------------------------------------------------------------------------------------

_MCP = re.compile(r'^mcp__(?P<server>.+?)__(?P<tool>.+)$')
MCP_READS = re.compile(r'(?i)(?:^|_)(?:get|read|search|list|fetch|query|download|export|navigate|snapshot|screenshot'
                       r'|evaluate|find|view|open|retrieve|lookup|report|analysis|comments)')
MCP_WRITES = re.compile(r'(?i)(?:^|_)(?:send|reply|forward|draft|share|permission|publish|upload|submit|post'
                        r'|create|comment|write|update|insert|append|edit|import)')
MCP_IRREVERSIBLE = re.compile(r'(?i)(?:^|_)(?:send|reply|forward|share|permission|publish|delete|trash|remove'
                              r'|upload|submit)')
# claude.ai connectors hold the user's own accounts (mail, Drive, calendar...). VirusTotal is a public service.
MCP_PRIVATE = re.compile(r'(?i)^claude_ai_(?!virustotal)')
# Artifacts are born private: publishing one is not irreversible.
MCP_IRREVERSIBLE_EXCEPT = re.compile(r'(?i)^mcp__claude-artifacts__(?:publish_version|publish_files|edit_version)$')

DOWNLOAD_COMMAND = re.compile(
    r'(?i)\b(?:curl|wget|invoke-webrequest|invoke-restmethod|iwr|irm|lynx|w3m)\b'
    r'|\bgh\s+(?:issue|pr|release|run|search|gist|api|repo\s+view)\b|\bgit\s+clone\b|\bpip3?\s+download\b'
    r'|\bnpm\s+(?:view|pack)\b|\bnpx\s+skills\b')


def mcp_parts(name):
    m = _MCP.match(name or '')
    return (m.group('server'), m.group('tool')) if m else (None, None)


def _paths_of(name, tool_input):
    if name in ('Read', 'NotebookRead'):
        return [tool_input.get('file_path') or tool_input.get('notebook_path') or '']
    if name == 'Grep':
        return [tool_input.get('path') or '']
    if name in ('Bash', 'PowerShell'):
        return paths_in_command(tool_input.get('command') or '')
    return []


def external_source(name, tool_input, config):
    """Short description if the tool brings in external content, otherwise None."""
    tool_input = tool_input or {}
    if name == 'WebFetch':
        return 'WebFetch ' + re.sub(r'^https?://([^/]+).*$', r'\1', str(tool_input.get('url') or ''))
    if name == 'WebSearch':
        return 'WebSearch'
    server, tool = mcp_parts(name)
    if server:
        if MCP_READS.search(tool) or server.lower().startswith('chrome-devtools'):
            return f'{server}: {tool}'
        return None
    if name in ('Bash', 'PowerShell'):
        m = DOWNLOAD_COMMAND.search(tool_input.get('command') or '')
        if m:
            return f'{name}: {m.group().strip()}'
    for path in _paths_of(name, tool_input):
        if path and is_external(path, config):
            return f'{name}: {path}'
    return None


def private_source(name, tool_input, config):
    """Short description if the tool reads the user's private data, otherwise None."""
    tool_input = tool_input or {}
    server, tool = mcp_parts(name)
    if server:
        if MCP_PRIVATE.search(server) and MCP_READS.search(tool):
            return f'{server}: {tool}'
        return None
    for path in _paths_of(name, tool_input):
        if path and is_personal(path, config):
            return f'{name}: {path}'
    return None


# ---------------------------------------------------------------------------------------------------------------
# Session state: taint marks and pending notices
# ---------------------------------------------------------------------------------------------------------------

def _state_file(session, folder=None):
    session = re.sub(r'[^A-Za-z0-9_-]', '', session or '') or 'no-session'
    return os.path.join(folder or state_dir(), session + '.json')


def read_state(session, folder=None):
    """'external' and 'private' marks (they only grow) and 'notices' waiting to be shown to the user."""
    try:
        with open(_state_file(session, folder), encoding='utf-8') as f:
            data = json.load(f)
        return {key: list(data.get(key) or []) for key in ('external', 'private', 'notices')}
    except (OSError, ValueError, AttributeError):
        return {'external': [], 'private': [], 'notices': []}


def _save(session, state, folder=None):
    folder = folder or state_dir()
    try:
        os.makedirs(folder, exist_ok=True)
        target = _state_file(session, folder)
        temp = target + '.tmp'
        with open(temp, 'w', encoding='utf-8') as f:
            json.dump(state, f, ensure_ascii=False)
        os.replace(temp, target)
        _cleanup(folder)
    except OSError:
        pass


def _cleanup(folder, days=7):
    limit = time.time() - days * 86400
    try:
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if name.endswith('.json') and os.path.getmtime(path) < limit:
                os.remove(path)
    except OSError:
        pass


def mark(session, external=None, private=None, folder=None):
    """Adds new marks (they are never removed). Returns the resulting state."""
    state = read_state(session, folder)
    changed = False
    for key, value in (('external', external), ('private', private)):
        if value and value not in state[key] and len(state[key]) < 20:
            state[key].append(value[:200])
            changed = True
    if changed:
        _save(session, state, folder)
    return state


def add_notice(session, text, folder=None):
    """Keeps a notice for the summary shown when the response ends (Stop hook)."""
    state = read_state(session, folder)
    text = re.sub(r'\s+', ' ', text).strip()[:240]
    if text and text not in state['notices'] and len(state['notices']) < 15:
        state['notices'].append(text)
        _save(session, state, folder)


def take_notices(session, folder=None):
    """Returns the pending notices and clears them."""
    state = read_state(session, folder)
    notices = state['notices']
    if notices:
        state['notices'] = []
        _save(session, state, folder)
    return notices


def tainted(state):
    return bool(state['external']) and bool(state['private'])


# ---------------------------------------------------------------------------------------------------------------
# Input, output and log
# ---------------------------------------------------------------------------------------------------------------

def read_event():
    try:
        return json.loads(sys.stdin.buffer.read().decode('utf-8'))      # on Windows, stdin is not UTF-8
    except (ValueError, OSError):
        return None


def reply(output):
    if output:
        sys.stdout.write(json.dumps(output))                             # ensure_ascii: plain ASCII, no surprises
        sys.stdout.flush()


def summary(name, tool_input):
    tool_input = tool_input or {}
    for key in ('command', 'file_path', 'notebook_path', 'url', 'query', 'pattern', 'path', 'prompt'):
        if tool_input.get(key):
            return str(tool_input[key])[:300]
    try:
        return json.dumps(tool_input, ensure_ascii=False)[:300]
    except (TypeError, ValueError):
        return ''


def _append_windows(path, data):
    """Writes asking only for 'append data' rights: the hardened log grants nothing else."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    FILE_APPEND_DATA, SHARE_READ_WRITE, OPEN_EXISTING = 0x0004, 0x1 | 0x2, 3
    handle = k32.CreateFileW(path, FILE_APPEND_DATA, SHARE_READ_WRITE, None, OPEN_EXISTING, 0x80, None)
    if handle in (None, wintypes.HANDLE(-1).value):
        return
    try:
        written = wintypes.DWORD()
        k32.WriteFile(handle, data, len(data), ctypes.byref(written), None)
    finally:
        k32.CloseHandle(handle)


def log(event, extra=None, path=None):
    """Appends one line to the action log. In a hardened install, only if the installer created the log."""
    line = {
        't': time.strftime('%Y-%m-%dT%H:%M:%S%z'),
        'ev': event.get('hook_event_name'),
        's': event.get('session_id'),
        'ag': event.get('agent_id'),
        'mode': event.get('permission_mode'),
        'cwd': event.get('cwd'),
        'tool': event.get('tool_name') or event.get('source'),
        'd': summary(event.get('tool_name'), event.get('tool_input')) or event.get('file_path'),
    }
    if extra:
        line.update(extra)
    data = (json.dumps({k: v for k, v in line.items() if v not in (None, '')}, ensure_ascii=False)
            + '\n').encode('utf-8')
    path = path or log_path()
    try:
        if IS_WINDOWS and is_hardened_copy() and path == log_path():
            _append_windows(path, data)
        elif os.path.exists(path) or not is_hardened_copy():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'ab') as f:
                f.write(data)
    except OSError:
        pass
