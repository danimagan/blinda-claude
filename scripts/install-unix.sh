#!/bin/sh
# blinda-claude, hardened install for Linux, WSL and macOS. Run it yourself, as root:
#
#   sudo sh install-unix.sh                 install (uses your ~/.config/blinda-claude/config.json)
#   sudo sh install-unix.sh --config FILE   install with another configuration file
#   sudo sh install-unix.sh --wsl-log       WSL with the Windows hardened install: only create the action log
#   sudo sh install-unix.sh --uninstall     remove everything this script installed
#   --allow-user-writable-python            install even if a non-root user can change the interpreter (not advised)
#
# What it does:
#   1. copies the hooks and your configuration to <system folder>/blinda-claude (owner root, read-only for you);
#   2. writes <system folder>/managed-settings.d/50-blinda-claude.json (permissions, auto mode rules and hooks);
#   3. creates an append-only action log (Linux: chattr +a; macOS: chflags sappnd).
# System folder: /etc/claude-code on Linux and WSL, /Library/Application Support/ClaudeCode on macOS.
# Claude Code cannot change any of it: only root can.
#
# Run it from a copy you trust: root runs this script and copies the hooks from the folder it is in. Install before
# letting Claude work on untrusted content, or check first that the copy has not changed (git status, git log).
set -eu

HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
ROOT=$(dirname "$HERE")
MODE=install
CONFIG=
ALLOW_USER_PYTHON=no

while [ $# -gt 0 ]; do
    case "$1" in
        --config) CONFIG=$2; shift 2 ;;
        --uninstall) MODE=uninstall; shift ;;
        --wsl-log) MODE=wsl-log; shift ;;
        --allow-user-writable-python) ALLOW_USER_PYTHON=yes; shift ;;
        -h|--help) sed -n '2,20p' "$0"; exit 0 ;;
        *) echo "Unknown option: $1" >&2; exit 2 ;;
    esac
done

if [ "$(id -u)" -ne 0 ]; then
    echo "Run it as root: sudo sh $0 $*" >&2
    exit 1
fi

PYTHON=$(command -v python3 || true)
if [ -z "$PYTHON" ]; then
    echo "python3 is needed (3.10 or newer)." >&2
    exit 1
fi

# The hooks run one exact interpreter (its absolute path goes into the managed settings; in WSL with the Windows
# install it is /usr/bin/python3). If a user other than root can change it or a folder above it (a per-user or
# Homebrew install, for example), anything running as that user could switch the protection off: refuse.
CHECK_PYTHON='
import os, stat, sys
problems = []
for start in (os.path.abspath(sys.argv[1]), os.path.realpath(sys.argv[1])):
    path = start
    while True:
        try:
            st = os.lstat(path)
        except OSError:
            problems.append(path + ": missing")
            break
        # The owner can always change the item; a link has no mode of its own; in a sticky folder (/tmp) others
        # cannot rename or remove what root owns.
        if st.st_uid != 0:
            problems.append(path + ": not owned by root")
        elif not stat.S_ISLNK(st.st_mode) and st.st_mode & (stat.S_IWGRP | stat.S_IWOTH) and \
                not (stat.S_ISDIR(st.st_mode) and st.st_mode & stat.S_ISVTX):
            problems.append(path + ": writable by group or others")
        if path == "/":
            break
        path = os.path.dirname(path)
if problems:
    sys.exit("\n".join(sorted(set(problems))))
'
check_python() {
    if ! "$PYTHON" -I -c "$CHECK_PYTHON" "$1"; then
        echo "The interpreter $1 can be changed by a user other than root: the hooks run it, so anything running as" \
             "that user could switch the protection off. Use a system Python owned by root." >&2
        [ "$ALLOW_USER_PYTHON" = yes ] || exit 1
        echo "Continuing because of --allow-user-writable-python." >&2
    fi
}

USER_NAME=${SUDO_USER:-root}
USER_HOME=$("$PYTHON" -I -c 'import pwd, sys; print(pwd.getpwnam(sys.argv[1]).pw_dir)' "$USER_NAME")
USER_GROUP=$(id -gn "$USER_NAME")

# Copies files as root without following links: the sources are in folders the user (and anything running as the
# user) can write, so a planted symbolic or hard link must not make root copy another file into a readable place.
# Usage: safe_copy files TARGET ALLOWED_DIR FILE...  |  safe_copy config TARGET ALLOWED_DIR CONFIG_FILE
SAFE_COPY='
import json, os, stat, sys
mode, target, allowed = sys.argv[1], sys.argv[2], os.path.realpath(sys.argv[3])
def read(path, limit=1 << 20):
    if not os.path.realpath(os.path.dirname(os.path.abspath(path))).startswith(allowed + os.sep) and \
            os.path.realpath(os.path.dirname(os.path.abspath(path))) != allowed:
        sys.exit("Refusing " + path + ": it is not inside " + allowed)
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0))
    except OSError as error:
        sys.exit("Refusing " + path + ": " + error.strerror + " (symbolic links are not followed)")
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_nlink != 1 or st.st_size > limit:
            sys.exit("Refusing " + path + ": not a plain file (link, device or too large)")
        data = b""
        while len(data) < st.st_size:
            chunk = os.read(fd, st.st_size - len(data))
            if not chunk:
                break
            data += chunk
        return data
    finally:
        os.close(fd)
def write(data, dest):
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o644)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
if mode == "config":
    data = json.loads(read(sys.argv[4]).decode("utf-8-sig"))
    if not isinstance(data, dict):
        sys.exit("The configuration is not a JSON object")
    write(json.dumps(data, indent=2, ensure_ascii=False).encode("utf-8") + b"\n", os.path.join(target, "config.json"))
else:
    for path in sys.argv[4:]:
        write(read(path), os.path.join(target, os.path.basename(path)))
'
safe_copy() { "$PYTHON" -I -c "$SAFE_COPY" "$@"; }

if [ "$(uname -s)" = Darwin ]; then
    PLATFORM=macos
    SYSTEM="/Library/Application Support/ClaudeCode"
    LOGDIR=/Library/Logs/blinda-claude
else
    PLATFORM=linux
    SYSTEM=/etc/claude-code
    LOGDIR=/var/log/blinda-claude
fi
TARGET="$SYSTEM/blinda-claude"
DROPIN="$SYSTEM/managed-settings.d/50-blinda-claude.json"
LOG="$LOGDIR/actions.jsonl"

unlock_log() {
    [ -f "$LOG" ] || return 0
    if [ "$PLATFORM" = macos ]; then chflags nosappnd "$LOG"; else chattr -a "$LOG" 2>/dev/null || true; fi
}

make_log() {
    mkdir -p "$LOGDIR"
    chown root:"$USER_GROUP" "$LOGDIR"
    chmod 0750 "$LOGDIR"
    touch "$LOG"
    chown root:"$USER_GROUP" "$LOG"
    chmod 0660 "$LOG"
    if [ "$PLATFORM" = macos ]; then
        chflags sappnd "$LOG"
    elif ! chattr +a "$LOG" 2>/dev/null; then
        echo "Warning: this file system does not support chattr +a; the log is not append-only." >&2
    fi
    echo "Action log: $LOG (append-only)"
}

case "$MODE" in
uninstall)
    unlock_log
    rm -rf "$TARGET" "$LOGDIR"
    rm -f "$DROPIN"
    rmdir "$SYSTEM/managed-settings.d" 2>/dev/null || true
    echo "blinda-claude hardened install removed. Restart Claude Code."
    exit 0 ;;
wsl-log)
    # The Windows install runs the hooks in WSL with /usr/bin/python3: check that it exists and only root can change it.
    check_python /usr/bin/python3
    make_log
    exit 0 ;;
esac

# Before copying anything: if the interpreter is refused, the installed copy stays exactly as it was.
check_python "$PYTHON"

[ -n "$CONFIG" ] || CONFIG="$USER_HOME/.config/blinda-claude/config.json"
if [ ! -f "$CONFIG" ]; then
    echo "No configuration at $CONFIG: using the defaults (no trusted git owners, English)."
    echo "Run /blinda-claude:setup in Claude Code first to create one, or pass --config FILE."
    CONFIG=
fi

mkdir -p "$TARGET" "$SYSTEM/managed-settings.d"
# Leftovers such as a __pycache__ created while Claude Code ran as root: Python would load them instead of the .py.
find "$TARGET" -mindepth 1 -maxdepth 1 ! -name '*.py' ! -name config.json -exec rm -rf {} +
safe_copy files "$TARGET" "$ROOT/hooks" "$ROOT"/hooks/*.py
rm -f "$TARGET/config.json"
if [ -n "$CONFIG" ]; then
    safe_copy config "$TARGET" "$(dirname "$CONFIG")" "$CONFIG"
    CONFIG="$TARGET/config.json"
fi
"$PYTHON" -I -B "$ROOT/scripts/build_managed.py" --platform "$PLATFORM" ${CONFIG:+--config "$CONFIG"} --out "$DROPIN" \
    --python "$PYTHON"
chown -R root:"$(id -gn root)" "$TARGET" "$SYSTEM/managed-settings.d"
chmod 0755 "$SYSTEM" "$TARGET" "$SYSTEM/managed-settings.d"
chmod 0644 "$TARGET"/* "$DROPIN"
unlock_log
make_log

echo "Installed in $TARGET and $DROPIN."
echo "Restart Claude Code, then check it with /status (managed settings) and /blinda-claude:setup."
