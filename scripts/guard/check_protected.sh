#!/usr/bin/env bash
# prek/pre-commit hook "protected-files": refuse a commit that changes an
# owner-only path (WP-F.2, finding L-14). Binding for humans and agents alike.
#
# The list is scripts/guard/protected-paths.txt — one list, three gates: the agent
# guards (_policy.py) refuse the same paths in a tool call, this hook refuses them
# in the staged tree, and .github/CODEOWNERS asks the owner to review them in the
# PR. Before WP-F.2 this script knew three policy files and the recorded captures,
# so guard scripts, .claude/settings.json, opencode.json, a CI workflow and the
# lockfile could be staged and committed untouched.
#
# The owner commits one of these on purpose with:
#     ALLOW_PROTECTED_EDIT=1 git commit ...
# (agents are denied that variable name by guard_bash.sh, which is what makes the
# switch a human act), and CODEOWNERS review still covers the pull request.
set -uo pipefail

repo_root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
list="$repo_root/scripts/guard/protected-paths.txt"

# WP-G.3 (finding G-14): a hook environment carries GIT_DIR and GIT_INDEX_FILE, and a
# `git init` that sees a GIT_DIR not ending in `/.git` decides it is bare and writes
# `core.bare = true` into the *common* config — which is how the shared checkout came to
# answer "fatal: this operation must be run in a work tree" for every later command.
# This hook cannot repair that, and it must not run quietly on top of it: the staged
# tree it is judging belongs to a repository git no longer believes has one. Checked
# before the owner's escape, because a flipped core.bare is never what the owner
# intended, and asked of the common directory's own file so the hook's GIT_DIR cannot
# point the question somewhere else.
common_dir="$(git rev-parse --path-format=absolute --git-common-dir 2>/dev/null || true)"
if [ -n "$common_dir" ] &&
    [ "$(git config --file "$common_dir/config" --get core.bare 2>/dev/null)" = "true" ]; then
    echo "protected-files: core.bare is true in $common_dir/config: a scratch repository wrote its" \
        "configuration into a real one (WP-G.3, finding G-14). Set it back to false, and scrub" \
        "GIT_DIR GIT_INDEX_FILE from the script that did it." >&2
    exit 1
fi

[ "${ALLOW_PROTECTED_EDIT:-}" = "1" ] && exit 0
git rev-parse --verify --quiet HEAD >/dev/null || exit 0 # first commit

status=0
fail() {
    echo "protected-files: $1" >&2
    status=1
}

# protected_entry <path> <change> — echo why the staged path is owner-only, or
# nothing. A trailing / in the list means "this directory and everything under
# it". A line starting with + allows a brand-new file under it (change A):
# evidence is added and never edited (AGENTS.md rule 9); every other entry is
# owner-only whether the file exists yet or not, because creating a new file
# under scripts/guard/ is exactly how one switches a guard off.
protected_entry() {
    local path="$1" change="$2" entry line only_new covered
    [ -f "$list" ] || return 0
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%%#*}"
        line="${line#"${line%%[![:space:]]*}"}" # ltrim
        line="${line%"${line##*[![:space:]]}"}" # rtrim
        [ -n "$line" ] || continue
        only_new=0
        if [ "${line:0:1}" = "+" ]; then
            only_new=1
            line="${line:1}"
        fi
        if [ "${line: -1}" = "/" ]; then
            # the directory itself is covered too: a rename of it rewrites it
            [ "$path" = "${line%/}" ] || [ "${path#"$line"}" != "$path" ] || continue
        else
            [ "$path" = "$line" ] || continue
        fi
        if [ "$only_new" = 1 ]; then
            [ "$change" = "A" ] && continue
            echo "$path: owner-only ($line, new files allowed but a change is not; capture folders are immutable, AGENTS.md rule 9)"
        else
            echo "$path: owner-only ($line); commit with ALLOW_PROTECTED_EDIT=1 if the owner intends it"
        fi
        return 0
    done <"$list"
    return 0
}

while IFS=$'\t' read -r change path rest; do
    [ -z "${change:-}" ] && continue
    case "$change" in
        R* | C*) path="$rest" ;;
    esac
    reason="$(protected_entry "$path" "${change:0:1}")"
    if [ -n "$reason" ]; then
        fail "$reason"
    fi
    case "$path" in
        CLAUDE.md | */CLAUDE.md)
            if [ "$(git show ":$path" 2>/dev/null)" != "@AGENTS.md" ]; then
                fail "$path must contain exactly '@AGENTS.md'."
            fi
            ;;
        CLAUDE.local.md | */CLAUDE.local.md | AGENTS.override.md | */AGENTS.override.md | .hermes.md | */.hermes.md | HERMES.md)
            fail "$path shadows AGENTS.md for some tools and must not be committed."
            ;;
    esac
done < <(git diff --cached --name-status -M)

# CHANGELOG.md: everything from the first released heading down is history.
if git diff --cached --name-only | grep -qx 'CHANGELOG.md'; then
    released() { sed -n '/^## \[\{0,1\}[0-9]/,$p'; }
    if [ "$(git show HEAD:CHANGELOG.md 2>/dev/null | released)" != "$(git show :CHANGELOG.md 2>/dev/null | released)" ]; then
        fail "CHANGELOG.md: released sections changed; only '## Unreleased' may change."
    fi
fi

exit "$status"
