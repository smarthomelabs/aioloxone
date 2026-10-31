#!/usr/bin/env bash
# prek/pre-commit hook "protected-files": refuse a commit that edits protected
# files. Binding for humans and agents alike; the owner changes these files on
# purpose with `ALLOW_PROTECTED_EDIT=1 git commit ...` (agents are denied that
# variable by guard_bash.sh), and CODEOWNERS review covers the PR.
set -uo pipefail

[ "${ALLOW_PROTECTED_EDIT:-}" = "1" ] && exit 0
git rev-parse --verify --quiet HEAD >/dev/null || exit 0  # first commit

status=0
fail() {
    echo "protected-files: $1" >&2
    status=1
}

while IFS=$'\t' read -r change path rest; do
    [ -z "${change:-}" ] && continue
    case "$change" in R* | C*) path="$rest" ;; esac
    case "$path" in
        tests/fixtures/recorded/*)
            case "$change" in
                A) ;;
                *) fail "$path: recorded captures are immutable; add a new capture folder instead ($change)." ;;
            esac
            ;;
        LICENSE | NOTICE | AI_POLICY.md)
            case "$change" in
                A) ;;  # first creation (repository bootstrap) is allowed
                *) fail "$path: licence and policy files change only by the owner." ;;
            esac
            ;;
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
