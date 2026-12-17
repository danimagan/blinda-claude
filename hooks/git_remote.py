"""Detects code that would leave towards a destination that is not trusted (used by pre_tool.py).

Asks for confirmation when a command:
  - adds or changes a git remote (`git remote add`, `git remote set-url`, `git config remote.*.url`) with a URL
    that does not belong to a trusted owner;
  - runs `git push` to such a URL, or to a remote whose push URL is such a URL.

Local paths and repositories of the trusted owners (configuration: trusted_git_owners, trusted_git_hosts) never ask.
"""
import os
import re
import shlex
import subprocess

SEPARATORS = re.compile(r'&&|\|\||[;|\n]')
REMOTE_URL = re.compile(
    r'^(?:(?:https?|ssh|git)://(?:[^@/]+@)?(?P<host1>[^/:]+)(?::\d+)?/(?P<owner1>[^/]+)'
    r'|(?:[^@/\s]+@)?(?P<host2>[^/:\s]+):(?P<owner2>[^/\s]+))',
    re.IGNORECASE,
)
GIT_OPTIONS_WITH_VALUE = {'-C', '-c', '--git-dir', '--work-tree', '--namespace'}
PUSH_OPTIONS_WITH_VALUE = {'-o', '--push-option', '--repo', '--receive-pack', '--exec'}


def is_local(target):
    return (target.startswith(('/', './', '../', '~', 'file://'))
            or re.match(r'^[A-Za-z]:[\\/]', target) is not None
            or ('://' not in target and ':' not in target))


def is_trusted(url, config):
    """True if the URL is a local path or a repository of a trusted owner."""
    url = url.strip('"\'')
    if is_local(url):
        return True
    m = REMOTE_URL.match(url)
    if not m:
        return False
    host = (m.group('host1') or m.group('host2') or '').lower()
    owner = (m.group('owner1') or m.group('owner2') or '').lower()
    hosts = {h.lower() for h in config.get('trusted_git_hosts', [])}
    owners = {o.lower() for o in config.get('trusted_git_owners', [])}
    return host in hosts and owner in owners


def folder(current, path):
    """The folder `path` leads to from `current`. On Windows, also Git Bash paths (/c/...)."""
    if os.name == 'nt':
        path = re.sub(r'^/([A-Za-z])(?=/|$)', r'\1:/', path)
    path = re.sub(r'^(?:\$HOME|\$\{HOME\}|\$env:USERPROFILE)(?=[\\/]|$)', '~', path, flags=re.IGNORECASE)
    return os.path.join(current, os.path.expanduser(path))


def git(directory, *args):
    try:
        r = subprocess.run(['git', '-C', directory, *args], capture_output=True, encoding='utf-8',
                           errors='replace', timeout=5)
    except (OSError, subprocess.SubprocessError):
        return ''
    return r.stdout.strip() if r.returncode == 0 else ''


def push_urls(directory, remote):
    """Push URLs of a named remote (empty if it does not exist or cannot be known)."""
    output = git(directory, 'remote', 'get-url', '--push', '--all', remote)
    return [u for u in output.splitlines() if u]


def default_remote(directory):
    branch = git(directory, 'symbolic-ref', '--short', '-q', 'HEAD')
    for key in (f'branch.{branch}.pushRemote', 'remote.pushDefault', f'branch.{branch}.remote'):
        if branch or not key.startswith('branch.'):
            value = git(directory, 'config', '--get', key)
            if value:
                return value
    return 'origin'


def analyze(command, directory, config):
    """List of reasons to ask for confirmation."""
    reasons = []
    if os.name == 'nt':      # C:\path without quotes: shlex would eat the backslashes
        command = re.sub(r'(?<![\w"\'])[A-Za-z]:\\[^\s"\';|&]*', lambda m: m.group().replace('\\', '/'), command)
    for piece in SEPARATORS.split(command):
        try:
            words = shlex.split(piece, posix=True)
        except ValueError:
            words = piece.split()
        if not words:
            continue
        if words[0] == 'cd' and len(words) > 1:
            directory = folder(directory, words[1])
            continue
        index = next((i for i, w in enumerate(words) if re.fullmatch(r'(?:.*[\\/])?git(?:\.exe)?', w)), None)
        if index is None:
            continue
        args = words[index + 1:]
        git_dir = directory
        while args and args[0].startswith('-'):
            if args[0] in GIT_OPTIONS_WITH_VALUE and len(args) > 1:
                if args[0] == '-C':
                    git_dir = folder(git_dir, args[1])
                args = args[2:]
            else:
                args = args[1:]
        if not args:
            continue
        verb, rest = args[0], args[1:]

        if verb == 'remote' and rest and rest[0] in ('add', 'set-url'):
            for url in [w for w in rest[1:] if not w.startswith('-')][1:]:
                if not is_trusted(url, config):
                    reasons.append(f'git remote {rest[0]} {url}')
        elif verb == 'config':
            for i, w in enumerate(rest[:-1]):
                if re.fullmatch(r'remote\..+\.(?:push)?url', w, re.IGNORECASE) and not is_trusted(rest[i + 1], config):
                    reasons.append(f'git config {w} {rest[i + 1]}')
        elif verb == 'push':
            positional, i, repo_option = [], 0, None
            while i < len(rest):
                w = rest[i]
                if w in PUSH_OPTIONS_WITH_VALUE and i + 1 < len(rest):
                    if w == '--repo':
                        repo_option = rest[i + 1]
                    i += 2
                    continue
                if w.startswith('--repo='):
                    repo_option = w.split('=', 1)[1]
                elif not w.startswith('-'):
                    positional.append(w)
                i += 1
            target = positional[0] if positional else (repo_option or default_remote(git_dir))
            if REMOTE_URL.match(target) and not is_local(target):
                if not is_trusted(target, config):
                    reasons.append(f'git push {target}')
            elif not is_local(target) or re.fullmatch(r'[\w.-]+', target):
                untrusted = [u for u in push_urls(git_dir, target) if not is_trusted(u, config)]
                if untrusted:
                    reasons.append(f'git push {target} → {", ".join(untrusted)}')
    return reasons
