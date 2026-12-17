"""Shows how blinda-claude is installed on this machine. Reads only; changes nothing.

    python3 -I status.py          (python -I status.py on Windows)
"""
import json
import os
import platform
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'hooks'))

import common                                                        # noqa: E402

DROPINS = [
    'C:/Program Files/ClaudeCode/managed-settings.d/50-blinda-claude.json',
    '/mnt/c/Program Files/ClaudeCode/managed-settings.d/50-blinda-claude.json',
    '/etc/claude-code/managed-settings.d/50-blinda-claude.json',
    '/Library/Application Support/ClaudeCode/managed-settings.d/50-blinda-claude.json',
]
LOGS = [
    'C:/ProgramData/ClaudeCode/blinda-claude/actions.jsonl',
    '/var/log/blinda-claude/actions.jsonl',
    '/Library/Logs/blinda-claude/actions.jsonl',
]


def mark(ok):
    return 'yes' if ok else 'no'


def main():
    in_wsl = 'microsoft' in platform.release().lower()
    system = 'WSL' if in_wsl else {'Windows': 'Windows', 'Darwin': 'macOS'}.get(platform.system(), 'Linux')
    print(f'System:        {system}, Python {platform.python_version()}')
    print(f'Plugin folder: {ROOT}')

    user_config = common.user_config_path()
    print(f'User config:   {user_config} (exists: {mark(os.path.isfile(user_config))})')
    config = common.load_config(user_config)
    print('  language:', config['language'])
    print('  trusted_git_owners:', ', '.join(config['trusted_git_owners']) or '(none: every git remote asks)')
    for key in ('project_dirs', 'personal_dirs', 'external_dirs', 'extra_credentials'):
        print(f'  {key}:', len(config[key]))
    print('  decoy_paths:', len(config['decoy_paths']))

    hardened = [d for d in common.HARDENED_DIRS if os.path.isfile(os.path.join(d, 'pre_tool.py'))]
    dropins = [d for d in DROPINS if os.path.isfile(d)]
    print(f'Hardened:      {mark(hardened)}' + (f' ({", ".join(hardened)})' if hardened else ''))
    print(f'Managed file:  {mark(dropins)}' + (f' ({", ".join(dropins)})' if dropins else ''))
    if hardened:
        hardened_config = os.path.join(hardened[0], 'config.json')
        same = False
        try:
            with open(hardened_config, encoding='utf-8-sig') as a, open(user_config, encoding='utf-8-sig') as b:
                same = json.load(a) == json.load(b)
        except (OSError, ValueError):
            pass
        if '/mnt/' in hardened[0] and not os.path.isfile(user_config):
            print('  installed config: the Windows one (%APPDATA%\\blinda-claude\\config.json); run this script on'
                  ' Windows to compare it.')
        else:
            print(f'  installed config matches the user config: {mark(same)}'
                  + ('' if same else ' (run the installer again to apply changes)'))
        print('  the plugin hooks stay quiet: the hardened copy does the work.')
        # The hooks must run an absolute interpreter fixed at install time, never «python3» looked up in the PATH
        # (older versions did): a fake python3 in a folder the user can write would switch them off.
        try:
            with open(dropins[0], encoding='utf-8-sig') as f:
                command = json.load(f)['hooks']['PreToolUse'][0]['hooks'][0]['command']
            interpreters = sorted(set(re.findall(r'exec "([^"]+)" -I -B', command)))
            print(f'  hooks interpreter: {", ".join(interpreters) or "?"}')
            if re.search(r'exec python', command) or not interpreters:
                print('  WARNING: the hooks look up python in the PATH (an older version). Run the installer again.')
        except (IndexError, OSError, ValueError, KeyError, TypeError):
            print('  WARNING: could not read the hooks command from the managed file.')
        # Anything else in the hooks folder (a __pycache__ left by Claude Code running as administrator or root)
        # could hold code that Python loads instead of the protected .py files.
        leftovers = sorted(n for n in os.listdir(hardened[0]) if n != 'config.json' and not n.endswith('.py'))
        if leftovers:
            print(f'  WARNING: unexpected items in the hooks folder: {", ".join(leftovers)}. Run the installer again'
                  ' to remove them, and do not run Claude Code as administrator or root.')
        if os.name != 'nt' and '/mnt/' not in hardened[0] and os.access(hardened[0], os.W_OK):
            print('  WARNING: your user can write to the hooks folder. Run the installer again.')
    logs = [p for p in LOGS if os.path.isfile(p)]
    print(f'Action log:    {", ".join(logs) if logs else "none (basic mode logs in the user state folder)"}')
    mode = 'hardened' if hardened and dropins else ('incomplete hardened install' if hardened or dropins else 'basic')
    print(f'Mode:          {mode}')


if __name__ == '__main__':
    main()
