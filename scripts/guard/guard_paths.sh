#!/usr/bin/env bash
# PreToolUse guard for file edits (Claude: matcher "Edit|Write|MultiEdit|NotebookEdit";
# Copilot and OpenCode: any call that carries a file path). Denies edits to
# protected or generated files and content that looks like a secret.
set -uo pipefail
# shellcheck source=scripts/guard/_lib.sh
source "$(dirname "$0")/_lib.sh"

path="$(guard_field path)"
[ -z "$path" ] && exit 0

GUARD_PATH="$path" GUARD_CONTENT="$(guard_field content)" GUARD_OLD="$(guard_field old)" python3 - <<'PY'
import json
import os
import re
import sys
from pathlib import Path

root = Path(os.environ["GUARD_ROOT"]).resolve()
raw = Path(os.environ["GUARD_PATH"])
target = (raw if raw.is_absolute() else root / raw).resolve()
content = os.environ.get("GUARD_CONTENT", "")
old = os.environ.get("GUARD_OLD", "")


def deny(reason: str) -> None:
    print(json.dumps({"permissionDecision": "deny", "permissionDecisionReason": reason}))
    print(f"BLOCKED by guard_paths.sh: {reason}", file=sys.stderr)
    sys.exit(2)


try:
    rel = target.relative_to(root).as_posix()
except ValueError:
    deny(f"{target} is outside the repository; agents edit only this checkout.")

name = target.name
if name.startswith(".env") or "/.lox/" in f"/{rel}/":
    deny("Credential files are off limits.")

GENERATED = {
    ".github/copilot-instructions.md": "Generated: edit AGENTS.md, then run `uv run python scripts/sync-agent-files.py`.",
}
if rel in GENERATED:
    deny(GENERATED[rel])
if name == "CLAUDE.md":
    deny("CLAUDE.md is exactly '@AGENTS.md'. Put rules in AGENTS.md.")
if name in {"CLAUDE.local.md", "AGENTS.override.md", ".hermes.md", "HERMES.md"}:
    deny(f"{name} would shadow AGENTS.md for some tools; personal notes belong in your user-level config.")

OWNER_ONLY = ("LICENSE", "NOTICE", "AI_POLICY.md", ".pre-commit-config.yaml", ".gitleaks.toml", "uv.lock",
              ".claude/settings.json", "opencode.json", ".github/CODEOWNERS")
OWNER_ONLY_DIRS = (".github/workflows/", ".github/hooks/", "scripts/guard/", ".opencode/plugins/")
if (rel in OWNER_ONLY or rel.startswith(OWNER_ONLY_DIRS)) and target.exists():
    # Creating one of these for the first time (repository bootstrap) is allowed; changing it is not.
    deny(f"{rel} is owner-maintained (guardrails, licence, policy, lockfile). Propose the change in your reply instead.")

if rel.startswith("tests/fixtures/recorded/") and target.exists():
    deny("Recorded captures are immutable evidence. Add a new capture folder instead of editing this one.")

if rel == "CHANGELOG.md" and target.exists():
    text = target.read_text(encoding="utf-8")
    match = re.search(r"^## \[?\d", text, flags=re.MULTILINE)
    if match:
        released = text[match.start():]
        if old and old in released and old not in text[: match.start()]:
            deny("Released CHANGELOG sections are history. Add your entry under '## Unreleased'.")
        if content and not old and released not in content:
            deny("This rewrite changes released CHANGELOG sections. Only '## Unreleased' may change.")

SECRET_PATTERNS = [
    (r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}", "a JWT"),
    (r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----", "a private key"),
    (r"(?i)(?:authwithtoken|getjwt|gettoken|refreshjwt|checktoken|killtoken|sps/ios|checkuservisupwd)/[0-9a-f]{40,}",
     "a Loxone auth or visualisation hash"),
    (r"(?i)[\"'](?:lastcode|lasttag)[\"']\s*:\s*[\"'](?![\"']|<|\*|REDACTED|redacted|x+[\"'])[^\"']+[\"']",
     "an NFC code or tag value"),
]
if not rel.startswith("tests/"):
    SECRET_PATTERNS.append(
        (r"(?i)(?:password|passwd|visu_?pass(?:word)?|token)\s*[:=]\s*[\"'][^\"'<>{}$\s]{6,}[\"']", "a hard-coded credential"))
for pattern, what in SECRET_PATTERNS:
    if re.search(pattern, content):
        deny(f"The new content contains what looks like {what}. Redact it (skill untrusted-input) or use a placeholder.")
# Clean-room block (WP-R 3), same switch as guard_bash.sh: an R.3 implementer
# neither edits nor reads the reference implementation or the imported history.
if os.environ.get("AIOLXONE_CLEAN_ROOM") == "1":
    CLEAN_ROOM_DENIED = ("legacy/", "pyloxone_api", "PyLoxone", "pyloxone-gaps.md", "upstream-proposal.md", "HANDOFF.md")
    if any(part in rel for part in CLEAN_ROOM_DENIED):
        deny(f"clean-room run: {rel} is the reference implementation or the imported history (WP-R section 3).")

sys.exit(0)
PY
