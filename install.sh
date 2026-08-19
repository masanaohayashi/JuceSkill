#!/bin/sh

set -eu

usage() {
    cat <<'EOF'
Install the bundled JUCE skill into Codex's global skills directory.

Usage: ./install.sh [--codex-home PATH] [--force] [--dry-run]

Options:
  --codex-home PATH  Use PATH instead of $CODEX_HOME or ~/.codex.
  --force            Replace a different installation after backing it up.
  --dry-run          Show what would happen without writing anything.
  -h, --help         Show this help.
EOF
}

fail() {
    printf 'install.sh: %s\n' "$*" >&2
    exit 1
}

SCRIPT_DIR=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
SOURCE_DIR="$SCRIPT_DIR/juce"
CODEX_BASE_OVERRIDE=""
FORCE=0
DRY_RUN=0

while [ "$#" -gt 0 ]; do
    case "$1" in
        --codex-home)
            [ "$#" -ge 2 ] || fail "--codex-home requires a path"
            CODEX_BASE_OVERRIDE=$2
            shift 2
            ;;
        --force)
            FORCE=1
            shift
            ;;
        --dry-run)
            DRY_RUN=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        --)
            shift
            break
            ;;
        *)
            fail "unknown option: $1"
            ;;
    esac
done

[ "$#" -eq 0 ] || fail "unexpected argument: $1"
[ -f "$SOURCE_DIR/SKILL.md" ] || fail "missing source skill: $SOURCE_DIR/SKILL.md"
[ -f "$SOURCE_DIR/agents/openai.yaml" ] || fail "missing source metadata: $SOURCE_DIR/agents/openai.yaml"
grep -Eq '^name:[[:space:]]*juce[[:space:]]*$' "$SOURCE_DIR/SKILL.md" \
    || fail "source SKILL.md does not declare name: juce"

if find "$SOURCE_DIR" -type l -print -quit | grep -q .; then
    fail "source skill contains a symbolic link; refusing to install"
fi

if [ -n "$CODEX_BASE_OVERRIDE" ]; then
    CODEX_BASE_DIR=$CODEX_BASE_OVERRIDE
elif [ -n "${CODEX_HOME:-}" ]; then
    CODEX_BASE_DIR=$CODEX_HOME
elif [ -n "${HOME:-}" ]; then
    CODEX_BASE_DIR=$HOME/.codex
else
    fail "cannot determine Codex home; pass --codex-home PATH"
fi

case "$CODEX_BASE_DIR" in
    /*) ;;
    *) CODEX_BASE_DIR="$(pwd)/$CODEX_BASE_DIR" ;;
esac

DEST_ROOT="$CODEX_BASE_DIR/skills"
DEST_DIR="$DEST_ROOT/juce"

if [ "$DEST_DIR" = "$SOURCE_DIR" ]; then
    printf 'Already using the source skill: %s\n' "$SOURCE_DIR"
    exit 0
fi

DEST_EXISTS=0
if [ -e "$DEST_DIR" ] || [ -L "$DEST_DIR" ]; then
    DEST_EXISTS=1
fi

if [ "$DEST_EXISTS" -eq 1 ] \
    && [ ! -L "$DEST_DIR" ] \
    && diff -qr "$SOURCE_DIR" "$DEST_DIR" >/dev/null 2>&1; then
    printf 'JUCE skill is already up to date: %s\n' "$DEST_DIR"
    exit 0
fi

if [ "$DEST_EXISTS" -eq 1 ] && [ "$FORCE" -ne 1 ]; then
    printf 'A different JUCE skill already exists: %s\n' "$DEST_DIR" >&2
    printf 'Re-run with --force to back it up and install this version.\n' >&2
    exit 2
fi

if [ "$DRY_RUN" -eq 1 ]; then
    if [ "$DEST_EXISTS" -eq 1 ]; then
        printf 'Would back up the existing skill and install: %s -> %s\n' \
            "$SOURCE_DIR" "$DEST_DIR"
    else
        printf 'Would install: %s -> %s\n' "$SOURCE_DIR" "$DEST_DIR"
    fi
    exit 0
fi

mkdir -p "$DEST_ROOT"
STAGE_DIR=$(mktemp -d "$DEST_ROOT/.juce-install.XXXXXX") \
    || fail "could not create a staging directory in $DEST_ROOT"

cleanup() {
    if [ -n "${STAGE_DIR:-}" ] && [ -d "$STAGE_DIR" ]; then
        rm -rf "$STAGE_DIR"
    fi
}
trap cleanup 0 1 2 3 15

STAGED_SKILL="$STAGE_DIR/juce"
cp -pR "$SOURCE_DIR" "$STAGED_SKILL"
[ -f "$STAGED_SKILL/SKILL.md" ] || fail "staged copy is incomplete"
[ -x "$STAGED_SKILL/scripts/inspect_juce_project.py" ] \
    || fail "staged diagnostic script is not executable"

BACKUP_DIR=""
if [ "$DEST_EXISTS" -eq 1 ]; then
    BACKUP_DIR="$DEST_DIR.backup.$(date '+%Y%m%d-%H%M%S').$$"
    [ ! -e "$BACKUP_DIR" ] && [ ! -L "$BACKUP_DIR" ] \
        || fail "backup path already exists: $BACKUP_DIR"
    mv "$DEST_DIR" "$BACKUP_DIR"
fi

if ! mv "$STAGED_SKILL" "$DEST_DIR"; then
    if [ -n "$BACKUP_DIR" ] && [ ! -e "$DEST_DIR" ] && [ ! -L "$DEST_DIR" ]; then
        mv "$BACKUP_DIR" "$DEST_DIR" \
            || printf 'install.sh: rollback failed; backup remains at %s\n' "$BACKUP_DIR" >&2
    fi
    fail "installation failed"
fi

rmdir "$STAGE_DIR"
STAGE_DIR=""
trap - 0 1 2 3 15

printf 'Installed JUCE skill: %s\n' "$DEST_DIR"
if [ -n "$BACKUP_DIR" ]; then
    printf 'Previous installation backed up: %s\n' "$BACKUP_DIR"
fi
