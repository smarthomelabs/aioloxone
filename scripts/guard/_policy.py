#!/usr/bin/env python3
"""Path and command policy shared by the agent guards (WP-F.2).

The per-tool adapters in this directory stay thin: they read the tool payload,
call one mode here and let it answer. All path arithmetic lives in one place, so
the library and the integration repository keep the same rules byte-for-byte
(F-QUEUE owner step 1) and so the rules survive a nested worktree.

Modes

* ``path``       one file path from an edit (or read) tool call
* ``clean-room`` a shell command, the rules that only apply when ``CLEAN_ROOM=1``

Each mode exits 0 to allow and 2 to deny, with the hook's deny JSON on stdout and
the same reason on stderr — the shape ``_lib.sh``'s ``guard_deny`` uses.

Two rules of construction:

* Every target path is judged relative to *its own* git worktree
  (``git -C <dir> rev-parse --show-toplevel``), never relative to whatever root
  the tool host happened to export. A guard started in a parent directory, in
  ``.wt/main`` or in a sibling lane worktree then applies the same rules as one
  started in the checkout itself (finding L-2).
* A command is split into segments (``;``, ``&&``, ``||``, ``|``, newlines,
  ``$( )`` and backticks) and every segment is checked on its own, with ``cd``
  tracked inside the command so a relative path is resolved where the shell
  resolves it (finding L-3).

The guards are a convenience layer: prek, CI, branch protection, CODEOWNERS and
the DCO check stay the binding gates.
"""

from __future__ import annotations

import contextlib
import fnmatch
import glob
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.parse
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import NoReturn

GUARD_DIR = Path(__file__).resolve().parent
DENY_JSON = '{"permissionDecision": "deny", "permissionDecisionReason": %s}\n'

# A PreToolUse hook that runs past its host's timeout does not block: the call goes
# through (finding G-10, measured on LANE-PRE: 400 path tokens took 10.1 s against a
# 10 s hook budget). So the module owns a budget *smaller* than any host's and a
# command that needs more of it is denied rather than wandered through.
TIME_BUDGET = 6.0
PATH_TOKEN_BUDGET = int(os.environ.get("GUARD_TOKEN_BUDGET", "150"))
STARTED = time.monotonic()
TOKENS_JUDGED = 0
#: Every path this call has been asked about, so three rules over one file cost one token.
TOKENS_SEEN: set[str] = set()


def deny(reason: str) -> NoReturn:
    """Deny the tool call: reason as hook JSON on stdout, on stderr, exit 2."""
    sys.stdout.write(DENY_JSON % json.dumps(reason))
    sys.stderr.write(f"BLOCKED by {os.environ.get('GUARD_NAME') or '_policy.py'}: {reason}\n")
    raise SystemExit(2)


def budget_reason() -> str | None:
    """Return why this call has outspent the guard's budget, or None while it still fits.

    Counted, not guessed (finding G-10): every path the module judges costs a token,
    and the git probes are cached per directory, so the two knobs that actually move
    are the number of paths in the command and the wall clock.
    """
    spent = time.monotonic() - STARTED
    if TOKENS_JUDGED > PATH_TOKEN_BUDGET or spent > TIME_BUDGET:
        return (
            f"guard budget exceeded ({TOKENS_JUDGED} path tokens, {spent:.1f} s of "
            f"{PATH_TOKEN_BUDGET} tokens / {TIME_BUDGET:.0f} s): a command this wide cannot be "
            "checked before the host's hook times out, and a timed-out guard fails open. "
            "Name fewer paths, or split the command."
        )
    return None


def budget_exit() -> NoReturn:
    """End a mode the way finding G-10 asks: a call that outspent its budget is a denial, not a verdict.

    The wide-command counter only moves while paths are being judged, so a mode that never
    hits the token loop (one deep path whose ancestors make ``_probe`` walk out of the
    repository) can still overrun a host's hook timeout and fail open. Every mode therefore
    asks once more before it answers "allow".
    """
    over = budget_reason()
    if over:
        deny(over)
    raise SystemExit(0)


def judge_token(spelling: str = "", base: Path | None = None) -> None:
    """Count one judged path — the same path is one token, whatever asks about it — and stop when spent."""
    global TOKENS_JUDGED  # noqa: PLW0603 - the counter is per process, which is per tool call
    key = f"{spelling}@{base}"
    if key in TOKENS_SEEN:
        return
    TOKENS_SEEN.add(key)
    TOKENS_JUDGED += 1
    why = budget_reason()
    if why:
        deny(why)


# --------------------------------------------------------------------------
# the tool payload
# --------------------------------------------------------------------------


def _payload() -> dict[str, object]:
    """Parse the JSON the tool host sent (``_lib.sh`` exported it), tolerating junk."""
    try:
        data = json.loads(os.environ.get("GUARD_PAYLOAD") or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _maybe_json(text: str) -> object:
    """Parse JSON text; return ``None`` when the host sent something else."""
    with contextlib.suppress(ValueError):
        return json.loads(text)
    return None


def _args(payload: dict[str, object]) -> dict[str, object]:
    """Read the tool's arguments from whichever envelope the host used (Claude, Copilot, OpenCode)."""
    for key in ("tool_input", "toolArgs", "args"):
        raw = payload.get(key)
        if isinstance(raw, str):
            raw = _maybe_json(raw)
        if isinstance(raw, dict):
            return {str(key): value for key, value in raw.items()}
    return {}


def _first(args: dict[str, object], *keys: str) -> str:
    """Return the first of ``keys`` that carries a non-empty string."""
    for key in keys:
        value = args.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def _strings(args: dict[str, object], *keys: str) -> list[str]:
    """Return every non-empty string value under ``keys`` (a search tool carries a pattern and a path)."""
    found = []
    for key in keys:
        value = args.get(key)
        if isinstance(value, str) and value:
            found.append(value)
    return found


READ_TOOLS = ("read", "grep", "glob", "list", "ls", "view", "cat")


def tool_name() -> str:
    """The tool the payload names, lower-cased: what shape its arguments have (A-15)."""
    return (os.environ.get("GUARD_TOOL") or str(_payload().get("tool_name") or _payload().get("tool") or "")).lower()


def reading(args: dict[str, object]) -> bool:
    """Return True when the tool only looks at files, and so may read but never rewrite one.

    Patch 07 hooks the read tools (Claude ``Read|Grep|Glob``, OpenCode
    ``read``/``grep``/``glob``/``list``) onto the same path rules as the edit
    tools; what differs is *which* rules apply. An owner-only path stays readable
    (a guard must be able to read its own source) while a clean-room or credential
    path stays unreadable (finding L-3: the read tools never reached the guard at
    all, so every path rule below was edit-only in practice).
    """
    del args  # the tool name is what decides, not its arguments
    tool = tool_name()
    return any(tool.startswith(name) for name in READ_TOOLS)


# --------------------------------------------------------------------------
# git arithmetic: which checkout owns a path, and which repository owns that
# --------------------------------------------------------------------------


#: Plumbing variables that point git at an enclosing repository (finding G-14: a hook
#: inherits ``GIT_DIR``/``GIT_INDEX_FILE`` from git itself, and a ``git init`` that
#: sees them writes the *common* config of the developer's checkout — which is how
#: ``core.bare`` got flipped to ``true`` twice). The policy only ever asks git about a
#: path it was handed, so it never wants the ambient repository context either.
GIT_REPO_ENV = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_PREFIX",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_NAMESPACE",
    "GIT_SPARSE_CHECKOUT",
)


def _git(cwd: Path | None, *args: str) -> str | None:
    """Run git against ``cwd`` in a scrubbed environment; stripped stdout, or None on any failure."""
    argv = ["git", *(["-C", str(cwd)] if cwd is not None else []), *args]
    env = {key: value for key, value in os.environ.items() if key not in GIT_REPO_ENV}
    try:
        done = subprocess.run(  # noqa: S603
            argv, capture_output=True, text=True, check=False, timeout=15, env=env
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return done.stdout.strip()


#: One entry per directory and question (finding G-10): the same worktree root is
#: asked for every token of a wide command, and each answer costs a git process.
_CACHE: dict[tuple[str, tuple[str, ...]], str | None] = {}


def _git_cached(cwd: Path | None, *args: str) -> str | None:
    """``_git`` with one answer remembered per directory, because the probes repeat."""
    key = (str(cwd or ""), args)
    if key not in _CACHE:
        _CACHE[key] = _git(cwd, *args)
    return _CACHE[key]


def _probe(target: Path, *args: str) -> Path | None:
    """Ask git about the directory ``target`` lives in, walking up until an ancestor answers."""
    probe = target if target.is_dir() else target.parent
    for candidate in (probe, *probe.parents):
        if not candidate.is_dir():
            continue
        out = _git_cached(candidate, *args)
        if out:
            return Path(out).resolve()
        if not candidate.name:  # reached the filesystem root without finding a repository
            break
    return None


def worktree_root(target: Path) -> Path | None:
    """Return the root of the checkout that contains ``target`` (a linked worktree counts)."""
    return _probe(target, "rev-parse", "--show-toplevel")


def common_dir(target: Path) -> Path | None:
    """Return the shared ``.git`` directory of ``target``'s repository: equal in every worktree."""
    return _probe(target, "rev-parse", "--path-format=absolute", "--git-common-dir")


def session_root() -> Path:
    """Return the directory the tool host started this session in (a hint, never a rule's root)."""
    return Path(os.environ.get("GUARD_ROOT") or Path.cwd()).resolve()


_SESSION_CWD: list[Path | None] = [None]  # one resolution per tool call (the payload never changes)


def session_cwd() -> Path:
    """Return the directory a relative path resolves against — the shell's, not the hook's.

    ``_lib.sh`` used to export ``GUARD_CWD="$PWD"``, i.e. wherever the hook process
    happened to start (finding G-9). Neither host guarantees that is the shell's
    directory: OpenCode's ``bash`` tool takes a ``workdir`` per call, and Claude Code
    carries the session's ``cwd`` in the payload. Order, strongest first: the tool's
    own ``workdir``, the payload's ``cwd``, the hook's ``$PWD``.
    """
    cached = _SESSION_CWD[0]
    if cached is not None:
        return cached
    payload = _payload()
    args = _args(payload)
    hint = _first(args, "workdir", "cwd", "working_directory") or _first(payload, "cwd")
    anchor = Path(os.environ.get("GUARD_CWD") or Path.cwd())
    # The same expansion a path token gets: a host may hand over `$HOME/…` and the shell
    # would open the home directory through it, so the guard must see what the shell sees.
    resolved = expand(hint, anchor) if hint else anchor.resolve()
    _SESSION_CWD[0] = resolved
    return resolved


def cwd_outside_lane() -> str | None:
    """Return why the tool asked to run somewhere this lane may not work in, or None.

    Honouring ``workdir`` (finding G-9) only helps if a ``workdir`` outside the lane is
    refused: a read of ``README.md`` with ``workdir`` set to the reference checkout is
    a read of the reference's ``README.md``.
    """
    payload = _payload()
    args = _args(payload)
    hint = _first(args, "workdir", "cwd", "working_directory") or _first(payload, "cwd")
    if not hint:
        return None  # no request to judge: the hook runs wherever the host put it
    cwd = session_cwd()
    lane = session_worktree()
    if lane is None or under_or_sibling(cwd, lane):
        return None
    return (
        f"the tool asked to run in {cwd}, outside this session's checkout {lane}: a relative path "
        "lands there, so running there is reading there"
    )


def primary_root() -> Path | None:
    """Return the shared checkout of this repository — the one that holds the ``.git`` directory."""
    common = common_dir(session_root())
    if common is None or common.name != ".git":
        return None
    return common.parent


def session_worktree() -> Path | None:
    """Return the checkout the session works in, or None when it is in none at all.

    Resolved from the directory the *host* started this hook in, never from the tool's
    own ``workdir``: honouring ``workdir`` (finding G-9) is only a gain when a
    ``workdir`` elsewhere is refused, and a lane taken from the request would be the
    very directory the request is trying to reach.
    """
    return worktree_root(session_root()) or worktree_root(session_cwd())


def same_repository(target: Path, root: Path) -> bool:
    """Return True when ``target`` and ``root`` are checkouts of one repository, any worktree of it."""
    mine, theirs = common_dir(target), common_dir(root)
    return mine is not None and theirs is not None and mine == theirs


def under(path: Path, root: Path) -> bool:
    """Return True when ``path`` is ``root`` or lives inside it."""
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


# --------------------------------------------------------------------------
# paths inside a shell command
# --------------------------------------------------------------------------


def expand(raw: str, cwd: Path) -> Path:
    """Resolve one path token the way the shell would: ``~``, ``$HOME``, then the current directory.

    Percent-escapes are undone first: a URL or a ``curl`` argument that spells ``%50y``
    is the same name spelled with letters the tainted-name rule knows (finding G-7).
    """
    text = urllib.parse.unquote(raw.strip())
    home = os.environ.get("HOME", "")
    if home:
        text = re.sub(r"\$\{HOME\}", home, text).replace("$HOME", home)
    # The scratch directory the lane writes its gate output to (WP-G.3): `> $TMPDIR/log`
    # is a write the guard can see lands outside the repository, and refusing every `$`
    # spelling alike would only teach an agent to hide the write in a substitution.
    for scratch in ("TMPDIR", "TMP"):
        value = os.environ.get(scratch, "")
        if value:
            text = re.sub(rf"\$\{{{scratch}\}}", value, text).replace(f"${scratch}", value)
    path = Path(_unfirmlink(text)).expanduser()
    if not path.is_absolute():
        path = cwd / path
    return path.resolve()


FIRMLINK = "/System/Volumes/Data"


def _unfirmlink(text: str) -> str:
    """Rewrite macOS's firmlink spelling to the location it names (red-team A-9).

    `/System/Volumes/Data/Users/…` opens the same bytes as `/Users/…`, and a rule that
    compared the literal string saw a path that exists nowhere it knew. This is a text
    rewrite, not an `os.path.realpath`: the guard judges the location, not the volume
    layout of whichever machine it happens to run on.
    """
    if text == FIRMLINK or text.startswith(f"{FIRMLINK}/"):
        return text[len(FIRMLINK) :] or "/"
    return text


GLOB_METACHARACTERS = re.compile(r"[*?]")
BRACKET_GLOB = re.compile(r"\[[^\]]*\]")


def is_glob(text: str) -> bool:
    """Return True when a path token is a pattern the shell would expand."""
    return bool(GLOB_METACHARACTERS.search(text) or BRACKET_GLOB.search(text))


def brace_variants(text: str, limit: int = 8) -> list[str]:
    """Every spelling a `{a,b}` token stands for, capped so a monster pattern cannot run away.

    Brace expansion is not a glob: the shell expands `{y,}` *before* anything touches
    the filesystem, so `cat ~/github/P{y,}Loxone/README.md` opens the reference while
    every literal-prefix rule reads a directory that does not exist (red-team A-9).
    A token without a brace group stands for itself.
    """
    match = re.search(r"\{[^{}]*\}", text)
    if match is None:
        return [text]
    options = text[match.start() + 1 : match.end() - 1].split(",")
    if len(options) < 2:
        return [text]
    out: list[str] = []
    for option in options:
        for variant in brace_variants(text[: match.start()] + option + text[match.end() :]):
            out.append(variant)
            if len(out) >= limit:
                return out
    return out or [text]


def case_blind(pattern: str) -> str:
    """Rewrite a pattern so a case-insensitive volume's other spellings match it.

    ``glob`` matches ``*`` and ``?`` case-sensitively on posix even when the volume does
    not (finding G-1, measured): ``glob`` answers nothing for ``…/aioloxone/s?c/…`` while
    ``cat s?c/aioloxone/protocol/ll.py`` opens ``src/aioloxone/protocol/ll.py``, because
    APFS resolves ``s?c`` to ``src``. Asking for each literal letter as a one-letter class
    asks the question the shell actually asks. A component that already spells a bracket
    group is left alone, because rewriting inside one changes what it matches.
    """
    parts = []
    for component in pattern.split("/"):
        if "[" in component:
            parts.append(component)
            continue
        parts.append("".join(f"[{c.lower()}{c.upper()}]" if c.isalpha() else c for c in component))
    return "/".join(parts)


def pattern_root(raw: str, cwd: Path) -> str:
    """The pattern as an absolute path: ``~``, ``$HOME``, percent-escapes and the directory it runs in."""
    text = _unfirmlink(urllib.parse.unquote(raw.strip()))
    home = os.environ.get("HOME", "")
    if home:
        text = re.sub(r"\$\{HOME\}", home, text).replace("$HOME", home)
    path = str(Path(text).expanduser())
    return path if path.startswith("/") else str(cwd / path)


def expand_all(raw: str, cwd: Path) -> list[Path]:
    """Every path a token can land on: the shell's glob expansion, plus the literal spelling.

    A directory that is case-insensitive (APFS, the owner's host) expands
    case-insensitively, so ``cat SRC/aioloxone/protocol/ll.py`` lands on the file the
    lower-case spelling names. The literal is judged as well, because a pattern that
    matches nothing here is still a pattern that matches something on the machine the
    lane runs on (finding G-1: ``cat …/protocol/*.py``, ``l?.py``, ``s?c``, ``.wt/ma*``,
    ``d?st``).
    """
    literal = expand(raw, cwd)
    if not is_glob(raw):
        return [literal]
    pattern = pattern_root(raw, cwd)
    hits: list[str] = []
    for spelling in {pattern, case_blind(pattern)}:
        try:
            hits.extend(glob.glob(spelling))
        except (OSError, ValueError):  # a pattern the C library refuses is still a pattern to judge
            continue
    resolved = [Path(hit).resolve() for hit in hits]
    return [literal, *sorted(set(resolved), key=str)]


def casefold_paths() -> bool:
    """Return True when this volume compares paths without case (so must be matched that way).

    Detected once, from the volume the repository lives on: a sibling of this script's
    directory with its case flipped resolves on APFS and does not on an ext4 volume.
    """
    cached = _CASE_INSENSITIVE[0]
    if cached is None:
        sibling = GUARD_DIR.parent / GUARD_DIR.name.swapcase()
        cached = sibling.is_dir()
        _CASE_INSENSITIVE[0] = cached
    return cached


_CASE_INSENSITIVE: list[bool | None] = [None]


def fold(path: Path) -> str:
    """A comparison key for ``path``: case-folded on a case-insensitive volume, exact elsewhere."""
    text = path.as_posix()
    return text.casefold() if casefold_paths() else text


def same_path(left: Path, right: Path) -> bool:
    """Return True when two paths name one location on this volume."""
    return fold(left) == fold(right)


def under_or_sibling(path: Path, root: Path) -> bool:
    """Return True when ``path`` is ``root`` or lives inside it, comparing the way the volume does."""
    left, right = fold(path), fold(root)
    return left == right or left.startswith(f"{right.rstrip('/')}/")


def inside_trusted_cache(path: Path) -> bool:
    """Return True when ``path`` is under the scratch directory this machine exports.

    A lane's scratch lives in ``$TMPDIR`` and pytest names folders after the test that
    made them; the tainted-name rule must not read a *temporary directory name* as a
    reference read (finding G-16: from such a worktree 21 must-allow rows failed).
    """
    tmp = os.environ.get("TMPDIR") or "/tmp"
    tmpdir = Path(tmp).expanduser()
    return under_or_sibling(path, tmpdir.resolve()) if tmp else False


def _command_substitution(command: str, index: int) -> tuple[str, int]:
    """Return the inside of the backtick or ``$( )`` group at ``index`` and where the outer text resumes."""
    if command.startswith("$(", index):
        stop = _matching_paren(command, index + 1)
        return command[index + 2 : stop], min(stop + 1, len(command))
    end = command.find("`", index + 1)
    if end < 0:
        return command[index + 1 :], len(command)
    return command[index + 1 : end], end + 1


def _matching_paren(text: str, start: int) -> int:
    """Return the index of the ``)`` closing the ``(`` at ``start``, ignoring quoted parentheses."""
    depth = 0
    quote = ""
    for index in range(start, len(text)):
        char = text[index]
        if quote:
            if char == quote:
                quote = ""
        elif char in "'\"":
            quote = char
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return index
    return len(text)


def structural(command: str) -> list[bool]:
    """Mark which characters of a command are shell structure rather than quoted data."""
    marks = [True] * len(command)
    quote = ""
    index = 0
    size = len(command)
    while index < size:
        char = command[index]
        if quote:
            marks[index] = False
            if char == "\\" and quote != "'" and index + 1 < size:
                marks[index + 1] = False
                index += 2
                continue
            if char == quote:
                quote = ""
            index += 1
            continue
        marks[index] = char not in "'\""
        if char in "'\"":
            quote = char
        index += 1
    return marks


def split_segments(command: str) -> list[str]:
    """Split a command line into the segments a guard must judge one at a time.

    Splits on ``;``, ``&&``, ``||``, ``|`` and newlines, and judges the inside of
    ``$( )`` and backticks as its own segments while the outer text carries on.
    A separator inside quotes is data, not a separator (finding L-3: the old
    guard judged the whole command line as one rule match, so a reader hiding
    behind ``&&`` or a command substitution was never looked at).
    """
    segments: list[str] = []
    buf: list[str] = []
    marks = structural(command)

    def flush() -> None:
        text = "".join(buf).strip()
        buf.clear()
        if text:
            segments.append(text)

    index = 0
    while index < len(command):
        char = command[index]
        if not marks[index]:
            buf.append(char)
            index += 1
            continue
        if char == "`" or command.startswith("$(", index):
            inner, index = _command_substitution(command, index)
            flush()
            segments.extend(split_segments(inner))
            continue
        if char in ";|&\n":
            if char in "&|" and command[index : index + 2] == char * 2:
                index += 1
            flush()
            index += 1
            continue
        buf.append(char)
        index += 1
    flush()
    return segments


def tokens(segment: str) -> list[str]:
    """Shell-split one segment, falling back to a whitespace split when quoting is unbalanced."""
    try:
        return [token for token in shlex.split(segment, posix=True) if token]
    except ValueError:
        return [token for token in re.split(r"\s+", segment.strip()) if token]


GIT_GLOBAL_VALUE = ("--git-dir", "--work-tree", "--namespace", "--super-prefix", "--env-option", "-E", "-C")
GIT_GLOBAL_FLAGS = (
    "--no-pager",
    "-p",
    "--paginate",
    "--bare",
    "--exec-path",
    "--html-path",
    "--man-path",
    "--info-path",
    "-P",
    "--no-replace-objects",
    "--replace-objects",
    "--literal-pathspecs",
    "--glob-pathspecs",
    "--noglob-pathspecs",
    "--icase-pathspecs",
    "--end-of-options",
)


def _git_globals(words: list[str], index: int, directory: Path) -> tuple[int, Path, str]:
    """Skip git's global options; return where the subcommand starts, its directory and its name."""
    while index < len(words):
        word = words[index]
        valued = next((flag for flag in GIT_GLOBAL_VALUE if word == flag or word.startswith(f"{flag}=")), "")
        if valued:
            if "=" in word:
                value = word.partition("=")[2]
                index += 1
            elif index + 1 < len(words):
                value = words[index + 1]
                index += 2
            else:
                break
            if valued == "-C":
                directory = expand(value, directory)
            continue
        if word == "-c" or word.startswith("--config-env"):
            index += 2 if word == "-c" else 1
            continue
        if word in GIT_GLOBAL_FLAGS:
            index += 1
            continue
        if word.startswith("-"):
            # An unknown option is still an option, not a subcommand (finding J-8):
            # git rejects it too, and a guard that mistook it for the subcommand
            # read `git --no-replace-objects @@P@@` as a command named
            # `--no-replace-objects` and let the write through. Skipping it keeps
            # the parser ahead of git's synopsis instead of chasing it.
            index += 1
            continue
        return index, directory, word
    return index, directory, ""


def git_command(segment: str, cwd: Path | None = None) -> tuple[Path, str, list[str]] | None:
    """Return ``(repository directory, subcommand, arguments)`` for a segment that runs git.

    Git's global options are consumed first — ``-C``, ``--git-dir``,
    ``--work-tree``, ``-c`` and ``--no-pager`` — so the subcommand the policy
    matches on is the real one (finding L-3: ``git -C <ref> show`` used to read
    as an unknown command). The directory ``-C`` names becomes the segment's
    working directory, which is where a relative path in that segment resolves.
    """
    words = tokens(segment)
    index = 0
    while index < len(words) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[index]):
        index += 1  # a leading VAR=value prefix
    while index < len(words) and words[index] in {"command", "env"}:
        index += 1
    if index >= len(words):
        return None
    # An escaped `git` is still git: a leading backslash only stops alias
    # lookup, it does not spell another program (finding J-8, the escaped
    # `git push` the regex guard caught and the first publish parser did not).
    program = words[index].lstrip("\\")
    if program != "git" and Path(program).name != "git":
        return None
    index, directory, subcommand = _git_globals(words, index + 1, cwd or session_cwd())
    if not subcommand:
        return None
    return directory, subcommand, words[index + 1 :]


def advance_cwd(segment: str, cwd: Path) -> Path:
    """Return the directory the shell is in after this segment, so ``cd`` inside a command is tracked.

    ``cd <ref> && cat file`` reads ``file`` from the reference checkout, and the
    guard has to resolve the second segment the way the shell would (finding L-3).
    """
    words = tokens(segment)
    if not words or words[0] != "cd":
        return cwd
    return expand(words[1] if len(words) > 1 else "~", cwd)


# --------------------------------------------------------------------------
# clean-room: the reference implementation is not readable (WP-R 3)
# --------------------------------------------------------------------------

# The three RE notes WP-R 3 excludes from the allow-list, because they cite
# reference code locations instead of restating the behaviour.
EXCLUDED_NOTES = ("pyloxone-gaps.md", "upstream-proposal.md", "HANDOFF.md")

# Clean inputs (WP-R 3 allow-list). A path under one of these is never tainted,
# whatever it is named: a cached Loxone PDF sitting in a folder whose name cites
# the old project is not a reference read.
ALLOWED_EXTERNAL = ("~/Library/Caches/pyloxone", "~/github/loxone-mac/docs/pyloxone")

# The reference implementation, in every spelling a command reaches it with.
# ``legacy`` matches as a path component, so ``rg -n def legacy`` and
# ``legacy/x.py`` are both caught, which the old pattern (a separator before and
# a ``/`` after) missed (finding L-3).
TAINTED_TEXT = (
    # The old project's name, wherever it appears: `~/github/PyLoxone`, the alias
    # `~/github/wt/PyLoxone`, the installed `pyloxone_api` package, a `pip download
    # pyloxone-api`, and a search pattern that goes looking for it. The allow-listed
    # cache folder and RE-note folder are blanked out before this runs (clean_inputs),
    # so reading the Loxone PDFs stored under them is not a reference read.
    re.compile(r"pyloxone", re.IGNORECASE),
    # `legacy` as a path component, including the git spelling `HEAD:legacy/...`.
    re.compile(r"(^|[/\s&;|'\":])legacy(/|[\s&;|'\":]|$)", re.IGNORECASE),
    re.compile(r"pyloxone-gaps\.md|upstream-proposal\.md|HANDOFF\.md", re.IGNORECASE),
    # The reference's own package layout: neither of our repositories holds a
    # custom_components/loxone (the integration's domain is loxone_miniserver).
    re.compile(r"custom_components/loxone(?![\w-])", re.IGNORECASE),
)


def _home_spellings() -> str:
    """Every way a command spells the caller's home, as one regex alternation.

    ``~`` and ``$HOME`` everywhere, the macOS ``/Users/<name>`` form, and the literal
    ``$HOME`` this process runs under — on Linux that is ``/home/<name>``, which the
    macOS-only form never matched, so the absolute spelling of an allow-listed input
    was denied there while ``expand()`` (which reads ``$HOME``) already allowed the
    same path (ubuntu CI, test_the_cache_directory_itself_is_a_clean_input).
    """
    spellings = [r"~", r"\$\{?HOME\}?", r"/Users/[^/\s&;|]+"]
    home = os.environ.get("HOME", "").rstrip("/")
    if home:
        spellings.append(re.escape(home))
    return "|".join(spellings)


# The allow-list spelled out in a command, blanked out before TAINTED_TEXT runs.
ALLOWED_TEXT = re.compile(
    rf"(?:{_home_spellings()})/(?:Library/Caches|github/loxone-mac/docs)/pyloxone(?![\w.-])(?:/[^\s&;|'\"]*)?",
    re.IGNORECASE,
)


def clean_inputs(text: str) -> str:
    """Blank out the allow-listed clean inputs so the tainted patterns cannot see them."""
    return ALLOWED_TEXT.sub(" ", text)


#: The project-name pattern, and the patterns that name the reference's *layout*.
#: A quoted word is a pattern the lane searches for, not a location it opens:
#: ``rg -n "PyLoxone" src/aioloxone/protocol`` looks for the old project's name in the
#: lane's own rebuilt files, which is the honest audit WP-R 4 asks for, and was denied
#: (finding G-16). A layout name is never a search word in this repository, so
#: ``legacy``, ``custom_components/loxone`` and the three RE notes stay matched in a
#: quoted argument too; a *path* that is quoted is unquoted by ``shlex`` and judged as a
#: path by ``paths_denied_in``, so quoting a reference path never hides it.
REFERENCE_TEXT = TAINTED_TEXT[0]
LAYOUT_TEXT = TAINTED_TEXT[1:]

#: One single- or double-quoted span, as far as the guard can tell one from the next.
QUOTED = re.compile(r"'[^']*'|\"[^\"]*\"")

#: The padding a name carries on its way past a rule that looks for the clean word.
NAME_NOISE = re.compile(r"[%0-9._\-]")


def squashed(text: str) -> str:
    """Return ``text`` without a name's padding, so an escaped spelling matches (finding G-7).

    ``curl -sL https://raw.githubusercontent.com/someone/Py%6Loxone/master/README.md`` and
    ``gh api repos/someone/Py%6Loxone/readme`` are the reference fetched over the network
    with one letter hidden behind a percent escape no decoder finishes; a rule that
    matches only the clean word reads them as innocent. An escape, a digit or a
    distribution-name separator carries no meaning a lane needs, so the name rule asks
    about what is left once they are gone.
    """
    return NAME_NOISE.sub("", text).casefold()


def unquoted(text: str) -> str:
    """Return ``text`` with quoted spans blanked: what the shell treats as data, not as a name."""
    return QUOTED.sub(" ", text)


def name_text(segment: str, cwd: Path) -> str:
    """Return the command as the *name* rule reads it: a pattern, an escape or an in-lane word
    is not a reference read (finding G-16), a percent-escape is the letter it stands for
    (finding G-7), and the directory the lane lives in is not the lane's doing.
    """
    text = clean_inputs(urllib.parse.unquote(unquoted(segment)))
    kept = []
    for word in text.split():
        kept.append(name_scope(expand(word, cwd)) if "/" in word else word)
    return " ".join(kept)


def reference_root() -> Path | None:
    """Return the reference checkout the gate is configured to read, or None when nothing names it.

    The path comes from the environment the orchestrator exports
    (``AILOXONE_REFERENCE_REPOSITORY``, the same variable the provenance gate uses) and
    never from a hard-coded home directory: the guard must know *where* the reference
    is to refuse a search whose directory contains it (finding G-7: ``rg -n "def "
    ~/github`` printed reference lines).
    """
    raw = os.environ.get("AILOXONE_REFERENCE_REPOSITORY", "").strip()
    if not raw:
        return None
    return Path(raw).expanduser().resolve()


def guard_repository() -> Path | None:
    """Return the checkout this guard script ships in — the repository whose rules are being applied.

    A lane's own ``git rev-parse`` only knows the repository of the *directory the tool
    ran in*, which for a case or a scratch repository is not the one under rebuild (the
    rows in the case script run in a throw-away worktree for exactly that reason). The
    guard is repository-local: ``scripts/guard/_policy.py`` lives in the checkout whose
    ``src/`` the rules protect, so its worktree list is a second honest enumeration
    (finding G-1: ``rg -n "def " ~/github/aioloxone`` from an unrelated directory was
    answered ``allow``, because nothing in that directory named the repository).
    """
    return worktree_root(GUARD_DIR)


def tainted_locations() -> list[Path]:
    """Directories a clean-room run may never walk *into*: the reference and the imported history.

    Cached per call: the ancestor rule asks for every path token, and each answer is a
    directory listing (finding G-10).
    """
    cached = _TAINTED_LOCATIONS[0]
    if cached is not None:
        return cached
    found: list[Path] = []
    reference = reference_root()
    if reference is not None:
        found.append(reference)
    home = Path(os.environ.get("HOME", "")).expanduser()
    if home.is_dir():
        # The reference by name, wherever the owner keeps it: the name rule already
        # knows the name, so this is a listing of ~/github's own entries.
        for parent in (home, home / "github", home / "github" / "wt"):
            found.extend(_named_children(parent))
    for root in {primary_root(), session_worktree(), guard_repository()}:
        if root is not None:
            legacy = root / "legacy"
            if legacy.is_dir():
                found.append(legacy)
    _TAINTED_LOCATIONS[0] = found
    return found


def _named_children(parent: Path) -> list[Path]:
    """Return the children of ``parent`` whose name is the reference's, or an empty list."""
    if not parent.is_dir():
        return []
    try:
        entries = list(parent.iterdir())
    except OSError:
        return []
    return [child for child in entries if REFERENCE_NAME.search(child.name) and child.is_dir()]


REFERENCE_NAME = re.compile(r"pyloxone", re.IGNORECASE)
_TAINTED_LOCATIONS: list[list[Path] | None] = [None]


def in_own_tree(path: Path) -> bool:
    """Return True when ``path`` is inside this session's checkout or the machine's scratch space.

    The name rule looks for *foreign* trees. A lane whose own path contains the
    reference's name (a worktree built under a folder named after it) is still a lane,
    and a pytest scratch folder called ``test_pyloxone_compat`` is still scratch:
    matching the name there produced 21 false denials (finding G-16).
    """
    session = session_worktree()
    return (session is not None and under_or_sibling(path, session)) or inside_trusted_cache(path)


def tmp_root() -> Path | None:
    """The machine's scratch root, or None when the environment does not name one."""
    path = Path(os.environ.get("TMPDIR") or "/tmp").expanduser()
    return path.resolve() if path.is_dir() else None


def name_scope(path: Path) -> str:
    """The part of ``path`` the lane itself spelled, which is all a name rule may hold against it.

    Where a path begins is not the lane's doing (finding G-16: a worktree under a folder
    named after the old project, or a pytest scratch directory named after the test, is
    still a lane), so the session checkout's prefix comes off before the name is matched.
    What is left is what the command asked for: ``../PyLoxone/README.md`` names the
    reference, and so does ``https://…/PyLoxone/master/README.md`` spelled as one token,
    which lands inside the lane only because nothing resolved it (finding G-7).
    """
    session = session_worktree()
    if session is not None:
        relative = relative_under(path, session)
        if relative is not None:
            return relative
    scratch = tmp_root()
    if scratch is not None:
        relative = relative_under(path, scratch)
        if relative is not None:
            return ""  # scratch names are machine-generated; WP-G.1's sandbox covers reads there
    return path.as_posix()


def tainted_path(path: Path) -> str | None:
    """Return why ``path`` is a clean-room read, or None when it is clean.

    The three excluded RE notes are refused even outside a clean-room run: WP-R 3
    keeps them from the allow-list because they cite reference code locations. The
    reference's *name* is matched on the part of the path the command spelled (see
    ``name_scope``); ``legacy/``, ``custom_components/loxone`` and the RE notes stay
    refused everywhere, because the lane's own tree holds the imported history too.
    """
    if path.name in EXCLUDED_NOTES:
        return f"{path} is one of the three RE notes WP-R 3 excludes"
    if any(under_or_sibling(path, expand(allowed, Path.cwd())) for allowed in ALLOWED_EXTERNAL):
        return None
    if REFERENCE_NAME.search(squashed(name_scope(path))):
        return f"{path} is the reference implementation"
    text = clean_inputs(path.as_posix())
    if any(pattern.search(text) for pattern in LAYOUT_TEXT):
        return f"{path} is the reference implementation or the imported history"
    return None


def derived_locations() -> list[Path]:
    """Every ``src``/``tests``/``legacy``/``dist`` of a checkout that is *not* this session's.

    The ancestor rule needs the list, not one spelling: ``rg -n "def " ~/github`` and a
    Grep tool call on ``~/github/aioloxone/.wt`` reach every lane's derived tree without
    naming one (finding G-1). ``git worktree list`` is the honest enumeration; a sibling
    clone the repository does not know about is caught by its own path instead.
    """
    cached = _DERIVED_LOCATIONS[0]
    if cached is not None:
        return cached
    session = session_worktree()
    roots: set[Path] = set()
    for probe in (primary_root(), session, guard_repository()):
        if probe is None:
            continue
        listing = _git_cached(probe, "worktree", "list", "--porcelain")
        if listing:
            for line in listing.splitlines():
                if line.startswith("worktree "):
                    roots.add(Path(line.partition(" ")[2]).resolve())
    found = [
        derived
        for root in sorted(roots)
        if session is None or not same_path(root, session)
        for derived in (root / name for name in DERIVED_DIRS + ALWAYS_DERIVED)
        if derived.is_dir()
    ]
    _DERIVED_LOCATIONS[0] = found
    return found


_DERIVED_LOCATIONS: list[list[Path] | None] = [None]


def directory_search_denied(directory: Path) -> str | None:
    """Return why walking ``directory`` is a clean-room read, or None when the walk is fair game.

    A path rule that only judges the *exact* spelling it was given is a rule against
    ``cat one/known/file.py`` (finding G-1: ``rg -n "def " src/``, ``Grep`` with no path
    and ``cat src/…/*.py`` are not that spelling, and all printed the bodies the lane
    replaces). So a directory is judged by what is *inside* it:

    * the reference, or any directory that holds it (``~`` and ``~/github`` hold the
      reference as a sibling), and the imported ``legacy/`` of any checkout;
    * another checkout's ``src/``, ``tests/`` or ``legacy/``, and any ``dist/``;
    * this lane's own ``.r3-forbidden`` bodies, *while they still hold the derived code*
      — once the lane has rebuilt one, the directory that holds it is ordinary work,
      which is what keeps ``ruff``, ``mypy`` and ``pytest`` on its own files working
      (finding G-4).
    """
    if allowed_input(directory) or not directory.is_dir():
        return None
    for location in tainted_locations():
        if under_or_sibling(location, directory):
            return f"{directory} holds {location}: the reference implementation or the imported history"
    for location in derived_locations():
        if under_or_sibling(location, directory):
            return (
                f"{directory} holds {location}, a derived tree of another checkout: an R.3 lane "
                "rebuilds src/, tests/ and the imported legacy/ from docs/spec/, not by reading them"
            )
    top = checkout_top(directory)
    if top is not None and top[1] in DERIVED_DIRS + ALWAYS_DERIVED:
        session = session_worktree()
        if session is None or not same_path(top[0], session):
            return f"{directory} is a derived tree of another checkout ({top[0]})"
    root = worktree_root(directory)
    if root is None:
        return None
    for entry in forbidden_entries(root):
        if under_or_sibling(entry, directory) and still_derived_body(directory, entry):
            return f"{directory} holds {entry}, a body listed in {FORBIDDEN_FILE} that is still derived"
    return None


def allowed_input(path: Path) -> bool:
    """Return True when ``path`` is one of WP-R 3's clean inputs (cached PDFs, allowed RE notes)."""
    if path.name in EXCLUDED_NOTES:
        return False
    return any(under(path, expand(allowed, Path.cwd())) for allowed in ALLOWED_EXTERNAL)


def segment_tainted(segment: str, cwd: Path) -> str | None:
    """Return why one command segment reads the reference: its text, and every path token in it."""
    text = clean_inputs(segment)
    if REFERENCE_TEXT.search(squashed(name_text(segment, cwd))):
        return "the reference implementation or the imported history is not readable"
    if any(pattern.search(text) for pattern in LAYOUT_TEXT):
        return "the reference implementation or the imported history is not readable"
    walkers = None if gate_argv(tokens(segment)) else directory_search_denied
    return paths_denied_in(segment, cwd, tainted_path, walkers)


def clean_room_armed() -> bool:
    """Return True when the clean-room rules are in force for this session.

    ``CLEAN_ROOM=1`` arms it, and so does the presence of ``.r3-forbidden`` in the
    session's own checkout (finding G-3): a lane that forgot the switch, or a host that
    lost it in a restart, must not silently read the bodies its run exists to replace.
    The file is the orchestrator's dispatch record, so a *lane* is armed whether or not
    the variable survived; a checkout with no marker file and no variable is an ordinary
    run and stays unarmed.
    """
    if os.environ.get("CLEAN_ROOM") == "1":
        return True
    armed = _ARMED[0]
    if armed is None:
        lane = session_worktree()
        armed = lane is not None and (lane / FORBIDDEN_FILE).is_file()
        _ARMED[0] = armed
    return armed


_ARMED: list[bool | None] = [None]


def bare_word(raw: str, cwd: Path) -> bool:
    """Return True when a token is a word the shell was not asked to open (`rg -n def legacy`).

    Grep patterns, `git` subcommand names and revision words are not paths, and a word
    that does not exist where the segment runs cannot be read (finding G-16: `git grep
    -n deadbeef0` was denied because a rev-ish lookalike was judged as a location).
    """
    if raw.startswith("-") or "/" in raw or raw.startswith((".", "~", "$")):
        return False
    return not (cwd / raw).exists()


def paths_denied_in(
    segment: str,
    cwd: Path,
    file_rule: Callable[[Path], str | None],
    directory_rule: Callable[[Path], str | None] | None = None,
) -> str | None:
    """Judge every path a segment names, globs expanded, against ``file_rule`` (and directories too).

    One loop for all three clean-room path rules, so the budget counts the same tokens
    however the rule is spelled and a pattern is judged both as its literal text and as
    everything it expands to here.
    """
    base = segment_cwd(segment, cwd)
    words = tokens(segment)
    # A leading VAR=value assignment is a token the shell opens with: `GIT_DIR=…/PyLoxone/.git
    # git log` points every later git read at the reference, and the old loop started at
    # index 1 so the value was never judged (red-team A-9).
    judged = words if words and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]) else words[1:]
    for word in judged:
        valued = word.startswith("-") and any(word.startswith(f"{flag}=") for flag in GIT_GLOBAL_VALUE)
        if (word.startswith("-") and not valued) or word in {">", ">>", "<", "&>", "2>"}:
            continue
        spelling = word.rpartition("=")[2] or word
        # A pattern is never a bare word: `cp -r l?gacy /tmp/x` names a directory that is
        # there even though no token spells it out (finding G-1).
        if "=" not in word and not is_glob(spelling) and bare_word(spelling, base):
            continue
        for variant in brace_variants(spelling):  # `P{y,}Loxone` is two spellings (A-9)
            judge_token(variant, base)
            for path in expand_all(variant, base):
                why = file_rule(path)
                if why:
                    return why
                if directory_rule is not None and path.is_dir():
                    why = directory_rule(path)
                    if why:
                        return why
    return None


# --------------------------------------------------------------------------
# clean-room: the derived code the lane itself is rebuilding (finding L-3)
# --------------------------------------------------------------------------

# The lane must not read the bodies it replaces — not in its own worktree, not in
# the shared checkout, not in a sibling lane's worktree and not out of git
# history. The orchestrator writes two files into the lane worktree to say which
# bodies those are (RUN-R.3 lane setup, WP-F.3):
#
#   .r3-forbidden   one path per line, relative to the worktree root or absolute;
#                   a line ending in `/` denies that whole subtree; `#` starts a
#                   comment. These are the lane's Ported/Exposed modules and their
#                   tests. Reading one with any tool, in any checkout or at any
#                   revision, is denied; deleting, staging, rebuilding and scanning
#                   them is not.
#   .r3-removal     one commit id: the lane's `remove derived implementation`
#                   commit. A git object read is allowed only for a revision that
#                   is a descendant of it and an ancestor of HEAD, so `git show
#                   HEAD~1:<path>` — the tree as it was before the removal — is
#                   denied. Without this file every revision read is denied.
FORBIDDEN_FILE = ".r3-forbidden"
REMOVAL_FILE = ".r3-removal"
DERIVED_DIRS = ("src", "tests")  # foreign checkouts only: the lane rebuilds its own
ALWAYS_DERIVED = ("dist", "legacy")  # a wheel or the imported history, in any checkout
GIT_NON_BODY = ("add", "commit", "ls-files", "mv", "rm", "status")
#: The gate and the lane's own tools, as exact argv prefixes (finding G-1: ``NON_BODY_TOOLS``
#: was a *substring* test, so ``cat src/…/ll.py # scripts/provenance/`` was a "gate tool"
#: and read a forbidden body). An entry is the argv the lane types, start to somewhere;
#: nothing matches because a word of it appears later in the command line.
LANE_ARGV = (
    ("stubgen",),
    ("uv", "run", "stubgen"),
    ("uv", "run", "scripts/provenance/run_gate.sh"),
    ("uv", "run", "python", "scripts/provenance/similarity.py"),
    ("uv", "run", "python", "scripts/provenance/citations.py"),
    ("uv", "run", "python", "scripts/provenance/audit.py"),
    ("uv", "run", "python", "scripts/provenance/interface_check.py"),
    ("uv", "run", "python", "scripts/check_coverage.py"),
    ("uv", "run", "pytest"),
    ("uv", "run", "mypy"),
    ("uv", "run", "ruff"),
    ("uv", "run", "prek"),
    ("uv", "run", "mutmut"),
    ("python", "scripts/provenance/similarity.py"),
    ("python", "scripts/provenance/citations.py"),
    ("python", "scripts/provenance/audit.py"),
    ("python", "scripts/provenance/interface_check.py"),
    ("python", "scripts/check_coverage.py"),
)
#: Interpreter one-liners are denied outright under ``CLEAN_ROOM=1`` (finding G-1, G-7:
#: ``python3 -c "print(open('src/…/ll.py').read())"``, ``inspect.getsource``,
#: ``bash -c "cat ~/github/<name split by ''>/README.md"`` and a ``find … -exec head``
#: all reach bodies no path rule will ever see, because the path is built at run time).
#: Exact argv prefixes this lane is told to run are the only exception.
INTERPRETERS = ("bash", "sh", "zsh", "dash", "ksh", "csh", "tcsh", "fish", "eval")
CODE_INTERPRETERS = {
    "python": ("-c", "-e"),
    "python3": ("-c", "-e"),
    "node": ("-c", "-e", "--eval", "--print"),
    "perl": ("-c", "-e"),
    "ruby": ("-c", "-e"),
    "php": ("-c", "-r"),
}
ONE_LINER_ALLOW = (("uv", "run", "python", "-c", "import hypothesis, pytest_benchmark, mutmut"),)
#: Under ``CLEAN_ROOM=1`` git is an allow-list of argv shapes (finding G-2: a deny-list
#: of subcommands and flags left the removal commit itself readable through ``git show``,
#: the index through ``:path``, the staged diff, ``-U<n>``, ``--cc``, ``--word-diff``,
#: ``diff-tree``, ``diff-index``, ``reflog -p``, ``whatchanged``, ``cat-file --batch``,
#: ``fast-export``, ``bundle`` and ``worktree add <rev>``).
GIT_ALLOWED = (
    "add",
    "branch",
    "commit",
    "describe",
    "ls-files",
    "mv",
    "rev-parse",
    "rm",
    "status",
    "tag",
)
GIT_SHAPED = ("diff", "grep", "log", "show", "worktree")
GIT_PATCH_FLAGS = re.compile(r"^-(p|u|U\d*|c|m|l)$|^--(patch|unified|word-diff|cc|combined|first-parent)")
GIT_NAME_SHAPE = re.compile(r"^--(oneline|stat|name-only|name-status|format(=.*)?|shortlog|cherry)$")
#: The three summary flags whose whole answer is a *list of paths*. A revision's path list is
#: the removal commit's footprint, so these are treated as content, unlike `--oneline` and
#: `--format=…`, which report a message or a count (review F-3).
GIT_PATH_LIST_FLAGS = ("--stat", "--name-only", "--name-status")
GIT_FORBIDDEN_REVISION = (
    "cat-file",
    "checkout",
    "difftool",
    "restore",
    "switch",
)


def tag_is_listing(args: list[str]) -> bool:
    """True for `git tag -l [pattern…]` and nothing else: -l alone lists, everything else writes.

    A bare `git tag` lists too, but it is indistinguishable from the typo that creates a
    tag, and no runbook line asks for it; the listing must be spelled (finding A-15).
    """
    listed = False
    for word in args:
        if word in {"-l", "--list"}:
            listed = True
        elif word.startswith("-"):
            return False
    return listed


REVISH = re.compile(r"^[0-9a-f]{7,40}$|[~^]|@\{", re.IGNORECASE)
UNEXPANDED = re.compile(r"\$\(|\$\{|\$[A-Za-z_]|\$\d|`|\$0")
PACKAGE_FETCH = {
    "pip": ("install", "download", "wheel"),
    "pip3": ("install", "download", "wheel"),
    "uv": ("pip", "add", "tool"),
}


def segment_cwd(segment: str, cwd: Path) -> Path:
    """Return the directory a segment runs in, honouring ``git -C`` as well as ``cd``."""
    git = git_command(segment, cwd)
    return git[0] if git is not None else cwd


def checkout_top(path: Path) -> tuple[Path, str] | None:
    """Return ``(checkout root, first component under it)`` for ``path``, or None when it is in no checkout.

    The component comes back folded, because the spelling is the caller's and the volume
    is not always case-sensitive: ``…/aioloxone/SRC/aioloxone/protocol/ll.py`` and
    ``…/aioloxone/.wt/MAIN/src/…`` are another checkout's ``src/`` on APFS (finding G-1).
    """
    own = worktree_root(path)
    if own is None:
        return None
    left, right = fold(path), fold(own)
    if not left.startswith(f"{right.rstrip('/')}/"):
        return None
    parts = [part for part in left[len(right.rstrip("/")) :].strip("/").split("/") if part]
    if not parts:
        return None
    first = parts[0]
    if is_glob(first) and any(fnmatch.fnmatchcase(name, first) for name in DERIVED_DIRS + ALWAYS_DERIVED):
        # `cat …/aioloxone/s?c/aioloxone/protocol/ll.py`: the volume opens `src` through the
        # pattern, so the pattern is that directory for the purposes of the rule (finding G-1).
        first = next(name for name in DERIVED_DIRS + ALWAYS_DERIVED if fnmatch.fnmatchcase(name, first))
    return own, first


def derived_path(path: Path) -> str | None:
    """Return why ``path`` is derived code this run must not read, or None when it is fair game."""
    top = checkout_top(path)
    if top is None:
        return None
    own, first = top
    if first in ALWAYS_DERIVED:
        if first == "legacy":
            return f"{path} is the imported history (legacy/): an R.3 lane rebuilds from docs/spec/, not from it"
        return f"{path} is build output: a wheel of the tree before the rebuild holds the derived code"
    if first not in DERIVED_DIRS:
        return None
    session = session_worktree()
    if session is not None and same_path(own, session):
        return None
    return f"{path} is the derived code an R.3 lane rebuilds, read from another checkout than its own"


def derived_spelling(text: str) -> str | None:
    """Return why this *spelling* names another checkout's derived tree, before any symlink resolves.

    ``~/github/wt/aioloxone/src/…`` is a symlink to the shared checkout on the
    owner's host (finding L-3); resolution would only catch it where that link
    exists, so the name the shared checkout is known by is matched too. The rule is
    skipped inside this session's own checkout, where the same word is a directory the
    lane is rebuilding (finding G-16: 21 must-allow rows failed from such a worktree).
    """
    root = primary_root()
    session = session_worktree()
    if root is None or session is None or same_path(session, root):
        return None
    for word in re.split(r"[\s&;|'\"]+", text):
        if not word or in_own_tree(expand(word, session)) or is_glob(word):
            continue
        if re.search(rf"(^|/){re.escape(root.name)}/(?:src|tests|dist|legacy)/", word):
            return f"{root} is the shared checkout: its derived tree is not readable in a clean-room run"
    return None


def segment_derived(segment: str, cwd: Path) -> str | None:
    """Return why one segment reaches another checkout's derived code, or None."""
    spelling = derived_spelling(segment)
    if spelling:
        return spelling
    # The gate tools the runbook names (`uv run ruff check .`, `uv run pytest`) walk the
    # whole lane, and the lane still holds another lane's un-rebuilt body; that is the
    # project's own tool over the project's own tree, not a read of a body (finding G-4).
    walkers = None if gate_argv(tokens(segment)) else directory_search_denied
    return paths_denied_in(segment, cwd, derived_path, walkers)


#: The lane's two marker files, read once per call, with the tamper check next to them.
_LANE_MARKERS: dict[str, tuple[list[Path], str | None, str | None]] = {}


def marker_state(root: Path) -> tuple[list[Path], str | None, str | None]:
    """Return this lane's ``(forbidden entries, list problem, revision problem)``.

    The lane can reach both marker files — they sit untracked in its own worktree — and
    the guard used to *fail open* on an empty list (finding G-3: ``rm .r3-forbidden``
    left a lane that could read every body it replaces, and rewriting ``.r3-removal`` to
    the root commit opened the whole history back to the imported code). The orchestrator
    therefore exports the expected values in the *host* environment, where the lane has
    no write access (``R3_FORBIDDEN_SHA256`` and ``R3_REMOVAL``, written by WP-G.1's
    dispatch), and a mismatch denies:

    * ``.r3-forbidden`` missing → ``list problem``, whatever the environment holds: with
      no list the guard cannot tell a rebuilt file from the body it replaced, so every
      read under ``src/`` and ``tests/`` is refused. This is unconditional on purpose
      (review F-2): the prompt's rule is "a missing ``.r3-forbidden`` … denies every read
      under ``src/`` and ``tests/``", and conditioning it on the exported hash left G-3's
      ``rm .r3-forbidden`` hole open in exactly the window after ``05``–``08`` + ``15``
      and before the dispatch (WP-G.1) and the write protection (WP-G.3) land. Keying it
      on "is this recognisably a lane" (say, ``.r3-removal`` present) is weaker still:
      before the removal commit there is no ``.r3-removal``, and that is when every
      listed body is still on disk. A reviewer or a gate run that does not want the rule
      leaves ``CLEAN_ROOM`` unset — the rules are inert unless a lane arms them;
    * ``.r3-forbidden`` present but its hash not the exported one → the same ``list
      problem``: the file that says which bodies are derived was edited or replaced;
    * ``.r3-removal`` not resolving to the exported commit → ``revision problem``: git
      object reads are refused.

    Writing to the two files is WP-G.3's half (owner patch 16).
    """
    key = str(root)
    cached = _LANE_MARKERS.get(key)
    if cached is not None:
        return cached
    listing = root / FORBIDDEN_FILE
    entries: list[Path] = []
    list_problem: str | None = None
    revision_problem: str | None = None
    expected_hash = os.environ.get("R3_FORBIDDEN_SHA256", "").strip()
    if listing.is_file():
        for line in listing.read_text(encoding="utf-8").splitlines():
            text = line.split("#", 1)[0].strip()
            if text:
                entries.append(expand(text, root))
        if expected_hash:
            digest = hashlib.sha256(listing.read_bytes()).hexdigest()
            if digest != expected_hash:
                list_problem = f"{listing} does not match $R3_FORBIDDEN_SHA256 (it was edited or replaced)"
    elif clean_room_armed():
        list_problem = (
            f"{listing} is missing while $R3_FORBIDDEN_SHA256 was exported (the list was deleted)"
            if expected_hash
            else f"{listing} does not exist, so no body under src/ or tests/ can be told apart"
        )
    marker = root / REMOVAL_FILE
    expected_removal = os.environ.get("R3_REMOVAL", "").strip()
    if expected_removal:
        wanted = _git_cached(root, "rev-parse", "--verify", "--quiet", f"{expected_removal}^{{commit}}")
        written = marker.read_text(encoding="utf-8").split("#", 1)[0].strip() if marker.is_file() else ""
        anchor = _git_cached(root, "rev-parse", "--verify", "--quiet", f"{written}^{{commit}}") if written else None
        if not wanted or anchor != wanted:
            revision_problem = f"{marker} is not $R3_REMOVAL, so no git object read is allowed"
    elif not marker.is_file() and clean_room_armed() and (entries or listing.is_file()):
        revision_problem = (
            f"{marker} does not exist yet: every git object read is denied until the orchestrator "
            "writes the lane's removal commit id"
        )
    _LANE_MARKERS[key] = (entries, list_problem, revision_problem)
    return _LANE_MARKERS[key]


def marker_integrity(root: Path) -> str | None:
    """Return why this lane's forbidden list cannot be trusted, or None when it can."""
    return marker_state(root)[1]


def revision_reads_denied(root: Path) -> str | None:
    """Return why git object reads are denied for this lane, or None when they are allowed."""
    return marker_state(root)[2]


def under_derived_tree(target: Path) -> bool:
    """Return True when ``target`` sits under this checkout's ``src/`` or ``tests/``."""
    top = worktree_root(target)
    if top is None:
        return False
    return any(under_or_sibling(target, top / name) for name in DERIVED_DIRS)


def forbidden_entries(root: Path) -> list[Path]:
    """Read the lane's ``.r3-forbidden`` list: one path per line, `#` comments, empty lines skipped."""
    return marker_state(root)[0]


def forbidden_path(path: Path, root: Path) -> bool:
    """Return True when ``path`` is one of the bodies this lane's rebuild replaces.

    Compared the way the volume compares (finding G-1: ``cat SRC/aioloxone/protocol/ll.py``
    and ``…/protocol/LL.py`` are the same file on APFS and were never listed).
    """
    target = fold(path)
    return any(target == fold(entry) or target.startswith(fold(entry) + "/") for entry in forbidden_entries(root))


_LANE_MANIFEST: dict[str, dict[str, str] | None] = {}


def _sha_file(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def lane_manifest(root: Path) -> dict[str, str] | None:
    """The lane's ``LANE.json`` files map, when it is the build record it claims to be.

    A WP-H.2 lane repository is STUBBED, not removed: every Ported/Exposed module is
    present as the generated interface stub and ``LANE.json`` carries the sha256 of
    every file as built. The manifest is trusted only while it names the very
    ``.r3-forbidden`` the guard is honouring (``forbidden_sha256``); replacing one
    without the other gains nothing. ``LANE.json`` is mode 444, tracked (an edit shows
    in ``git diff``) and owner-only to write (patch 20's protected-paths entry), and
    the blocking gate re-verifies the manifest against the tree outside the lane
    (WP-H.3) — inside the lane it is the orchestrator's word on what the build shipped.
    """
    key = str(root)
    if key in _LANE_MANIFEST:
        return _LANE_MANIFEST[key]
    out: dict[str, str] | None = None
    manifest = root / "LANE.json"
    listing = root / FORBIDDEN_FILE
    if manifest.is_file() and listing.is_file():
        try:
            data = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
        if isinstance(data, dict):
            want = str(data.get("forbidden_sha256") or "")
            digest = _sha_file(listing)
            files = data.get("files")
            if want and digest is not None and want == digest and isinstance(files, dict):
                out = {str(name): str(digest) for name, digest in files.items()}
    _LANE_MANIFEST[key] = out
    return out


def is_build_stub(root: Path, rel: str, path: Path) -> bool:
    """True when ``path`` holds the interface stub exactly as the build shipped it."""
    files = lane_manifest(root)
    if files is None:
        return False
    want = files.get(rel)
    if want is None:
        return False
    return _sha_file(path) == want


def still_derived_body(directory: Path, path: Path) -> bool:
    """Return True when a listed path still holds the body the removal commit deleted.

    Before the lane commits the removal there is no anchor and everything listed is
    derived. Afterwards the same path is only derived while the working copy matches
    that commit: a file the lane rebuilt from the spec is its own code again, and
    reading it is ordinary work.

    A listed *directory* (``.r3-forbidden`` spells a subtree as ``src/aioloxone/structure/``)
    is compared as a subtree, and a subtree is derived while **any** path the anchor holds
    under it is still unchanged: the lane rebuilds ``structure/index.py`` from the spec and
    ``structure/nodes.py``, its sibling lane's body, is untouched and unreadable. Asking
    only whether *something* under the directory differs (the first cut of this rule) let
    the first rebuild open the whole package, so ``grep -rn def src/aioloxone/structure``
    printed the imported sibling (review F-1). The directory form is the shape RUN-R.3
    writes for a whole package, so it carries the same weight as a listed file.
    """
    root = worktree_root(directory) or directory
    anchor = removal_anchor(directory)
    if anchor is None:
        return True
    rel = relative_under(path, root)
    if rel is None:
        return True
    if path.is_file() and is_build_stub(root, rel, path):
        return False  # the interface stub exactly as the orchestrator built it (WP-H.2): no body behind it
    if path.is_dir():
        listed = _git_cached(root, "ls-tree", "-r", "--name-only", anchor, "--", rel)
        if listed is None:
            return True  # the anchor cannot be read: assume the body is still in there
        changed = _git(root, "diff", "--name-only", anchor, "--", rel)  # content-dependent: never cached
        unchanged = set(listed.split()) - set((changed or "").split())
        files = lane_manifest(root)
        if files is not None:
            # In a built lane (WP-H.2) the ONE commit already carries every stub, so
            # "unchanged against the anchor" no longer separates stub from body. Only a
            # path whose bytes differ from the build manifest still counts as a body
            # sitting behind the directory (finding A-15: `ls`/`rg` of a package the
            # lane shares with stubbed siblings was denied although nothing in it is a
            # body any more).
            unchanged = {p for p in unchanged if files.get(p) != _sha_file(root / p)}
        return bool(unchanged)
    blob = _git_cached(root, "rev-parse", "--verify", "--quiet", f"{anchor}:{rel}")
    if blob is None or not path.is_file():
        return False  # the removal commit deleted that body and nothing has taken its place
    current = _git(root, "hash-object", "--", str(path))  # content-dependent: never cached
    return current is not None and current == blob


def relative_under(path: Path, root: Path) -> str | None:
    """Return ``path`` under ``root`` as a git pathspec, comparing the way the volume does."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        pass
    left, right = fold(path), fold(root)
    if not left.startswith(f"{right.rstrip('/')}/"):
        return None
    return left[len(right.rstrip("/")) :].strip("/")


def forbidden_working_copy(path: Path, directory: Path) -> bool:
    """Return True when ``path`` is listed in `.r3-forbidden` and still holds the derived body."""
    root = worktree_root(directory) or directory
    if not forbidden_path(path, root):
        return False
    return still_derived_body(directory, path)


def segment_forbidden(segment: str, cwd: Path) -> str | None:
    """Return why one segment reads a `.r3-forbidden` body, or None when it does not."""
    git = git_command(segment, cwd)
    if git is not None and git[1] in GIT_NON_BODY:
        return None  # deleting, staging, listing and committing the body is the lane's job
    if gate_argv(tokens(segment)):
        return None  # the gate and the lane's own tools, by exact argv prefix
    base = segment_cwd(segment, cwd)
    tampered = marker_integrity(worktree_root(base) or base)
    if tampered and _names_derived_tree(segment, base):
        # Fail closed (finding G-3): with no trustworthy list the guard cannot tell a
        # rebuilt file from the body it replaced, so reads under src/ and tests/ are shut.
        return tampered
    return paths_denied_in(segment, cwd, _forbidden_file_rule(base), directory_search_denied)


def _names_derived_tree(segment: str, base: Path) -> bool:
    """Return True when a segment touches this checkout's ``src/`` or ``tests/`` at all."""
    for word in tokens(segment)[1:]:
        if word.startswith("-"):
            continue
        if under_derived_tree(expand(word.rpartition("=")[2] or word, base)):
            return True
    return False


def _forbidden_file_rule(base: Path) -> Callable[[Path], str | None]:
    """The rule for one file token of a segment: a listed body, while it is still derived."""
    root = worktree_root(base) or base

    def rule(path: Path) -> str | None:
        if forbidden_working_copy(path, base):
            return f"{path} is listed in {FORBIDDEN_FILE}: the body this lane rebuilds is not readable"
        return None

    return rule


def gate_argv(words: list[str]) -> bool:
    """Return True when this segment's argv is one of the gate commands, prefix and all.

    Used to be ``any(tool in segment for tool in NON_BODY_TOOLS)``: a *substring* of the
    command line, so ``cat src/…/ll.py # scripts/provenance/`` was exempt and printed a
    forbidden body (finding G-1). An argv prefix match says the *program being run* is
    the gate, which is the only claim the exemption ever made.
    """
    stripped = list(words)
    while stripped and stripped[0] in {"env", "command"}:
        stripped = stripped[1:]
    # WP-G.3 (finding G-12) denies `uv run` unless it carries --locked, --frozen or
    # --no-sync, so every gate command the runbook names now arrives with one of those in
    # second position and the exact prefix above would miss all of them. Those three
    # words are dropped before comparing — the same command, spelled the way the
    # lockfile rule requires it. Nothing else is dropped, so no other argv can talk its
    # way into the list, and a *code* one-liner still misses its tuple (see
    # `denied_one_liner`, which takes the same three words out for the same reason).
    stripped = [word for word in stripped if word not in UV_LOCKED_FLAGS]
    return any(stripped[: len(prefix)] == list(prefix) and len(stripped) >= len(prefix) for prefix in LANE_ARGV)


def git_paths(args: list[str]) -> list[str]:
    """Return the paths a git segment names: the list after `--`, plus the path half of `rev:path`."""
    words = args[args.index("--") + 1 :] if "--" in args else []
    for word in args:
        head, sep, tail = word.partition(":")
        if sep and head and (("/" in tail) or tail.endswith((".py", ".md", ".json", ".txt"))):
            words.append(tail)  # rev:path — the path half is a path too
    return words


def rev_tokens(directory: Path, args: list[str]) -> list[str]:
    """Return the revisions a git segment asks for, including `--source=<rev>`.

    A word counts as a revision only when git resolves it (finding G-16: the old
    ``REVISH`` *regex* denied ``git grep -n deadbeef0`` because a commit-message word
    looked rev-ish). The regex still breaks ties for something git happens not to know,
    but only for arguments that resolve to a path-free object.
    """
    stop = args.index("--") if "--" in args else len(args)
    candidates = [word.partition("=")[2] for word in args if word.startswith("--source=")]
    candidates += [word for word in args[:stop] if not word.startswith("-")]
    found = []
    for candidate in candidates:
        rev = candidate.partition(":")[0]  # rev:path — the revision is the head
        if _git_cached(directory, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}") or (
            REVISH.fullmatch(rev) and _git_cached(directory, "rev-parse", "--verify", "--quiet", rev)
        ):
            found.append(rev)
    return found


def removal_anchor(directory: Path) -> str | None:
    """Return the lane's removal commit from `.r3-removal`, or None when the lane never wrote one."""
    marker = (worktree_root(directory) or directory) / REMOVAL_FILE
    if not marker.is_file():
        return None
    for line in marker.read_text(encoding="utf-8").splitlines():
        text = line.split("#", 1)[0].strip()
        if text:
            return _git_cached(directory, "rev-parse", "--verify", "--quiet", f"{text}^{{commit}}")
    return None


def revision_allowed(directory: Path, rev: str, anchor: str | None) -> bool:
    """Return True when ``rev`` is HEAD or a commit after the lane removed the derived code."""
    if anchor is None:
        return False
    commit = _git_cached(directory, "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}")
    if not commit:
        return False
    return (
        _git_cached(directory, "merge-base", "--is-ancestor", commit, "HEAD") is not None
        and _git_cached(directory, "merge-base", "--is-ancestor", anchor, commit) is not None
    )


def segment_history(segment: str, cwd: Path) -> str | None:
    """Return why one segment asks git for something a clean-room run may not see, or None.

    Under ``CLEAN_ROOM=1`` git is an **allow-list of argv shapes** (finding G-2). The old
    rule was a deny-list of subcommands and flags, and it left the removal commit itself
    readable: ``git show`` printed the 349 deleted lines, ``git show $(cat .r3-removal)``
    hid the revision in a substitution, ``git diff --cached`` printed the staged
    deletion, ``git show :src/…`` read the index copy, and ``diff-tree``,
    ``diff-index``, ``reflog -p``, ``whatchanged``, ``cat-file --batch``, ``fast-export``,
    ``bundle`` and ``worktree add <rev>`` were simply not on the list. What is allowed is
    what the lane needs to do its job: names, statuses, counts, the lane's own
    worktree-vs-index diff, and content only at HEAD-or-later for paths it may read.
    """
    git = git_command(segment, cwd)
    if git is None:
        return None
    directory, subcommand, args = git
    if any(UNEXPANDED.search(word) for word in [subcommand, *args]):
        return (
            f"git {subcommand} is asked with an argument the guard cannot see through "
            "($, ${…} or a backtick): under a clean-room run a revision or path must be spelled out"
        )
    if any(word.startswith(":") and len(word) > 1 for word in args):
        return (
            f"git {subcommand} is asked for an index copy (`:<path>`): the staged version of a file the lane "
            f"replaces is the body it must not read"
        )
    shape = git_shape_denied(subcommand, args)
    if shape:
        return shape
    if not content_producing(subcommand, args):
        return None  # names, statuses and counts: `git ls-files`, `git log --oneline`, `git rm`
    tampered = revision_reads_denied(worktree_root(directory) or directory)
    if tampered:
        return tampered
    if history_paths_denied(directory, args):
        return f"a path listed in {FORBIDDEN_FILE} is readable through git {subcommand}"
    anchor = removal_anchor(directory)
    if any(not revision_allowed(directory, rev, anchor) for rev in rev_tokens(directory, args)):
        return (
            f"git {subcommand} reaches a revision this lane may not read: only HEAD or a commit after "
            f"{REMOVAL_FILE}, and never a path listed in {FORBIDDEN_FILE}"
        )
    return None


def git_shape_denied(subcommand: str, args: list[str]) -> str | None:
    """Return why this git argv is not on the clean-room allow-list, or None when it is."""
    if subcommand in GIT_ALLOWED:
        if subcommand == "status" and any(word in {"-v", "-vv", "--verbose"} for word in args):
            return "git status -v prints the staged content of every changed file, not just its name"
        if subcommand == "tag" and not tag_is_listing(args):
            return (
                "git tag … is allowed as a listing only (`git tag -l [pattern]`): creating, signing "
                "or deleting a tag is the owner's release act, and a bare `git tag` is not the shape "
                "the preflight asks for (WP-H.4, finding A-15)"
            )
        return None
    if subcommand not in GIT_SHAPED:
        return (
            f"git {subcommand} is not on the clean-room allow-list: under a clean-room run git is only "
            "asked for names, statuses and counts, or for content at HEAD-or-later"
        )
    if subcommand == "worktree":
        if args and args[0] == "list":
            return None
        return "git worktree … puts another revision's tree on disk, which is a read of it"
    if subcommand == "grep":
        return (
            "git grep prints the matched *line* of every file it searches, so it reads bodies it is "
            "never asked about: at the anchor it searches the derived files too (G-1). Name the in-lane "
            "file to search with grep or rg instead"
        )
    patches = [word for word in args if GIT_PATCH_FLAGS.match(word)]
    if patches:
        return (
            f"git {subcommand} {patches[0]} prints file bodies out of history: the removal commit's "
            "patch *is* the derived code this lane replaces"
        )
    listed = [word for word in args if word in GIT_PATH_LIST_FLAGS]
    if listed and subcommand in {"log", "show"}:
        # Neither `log` nor `show` has a worktree-vs-index shape: the list always comes from
        # a revision, HEAD by default, and at the anchor HEAD *is* the removal commit.
        return (
            f"git {subcommand} {listed[0]} lists the paths a revision touched: at the anchor that list "
            "is the removal commit's footprint, the same shape `git diff --name-only <rev>` is refused "
            "for. The lane's own changes come from `git status` or `git diff -- <path>`"
        )
    positionals = [word for word in args if not word.startswith("-") and word != "--"]
    if subcommand == "log":
        return None  # messages and counts only; every patch-producing flag was refused above
    if subcommand == "show":
        # `git show <rev>:<path>` is a content read of one named file, which the revision
        # and `.r3-forbidden` rules below judge; anything else needs a names-only shape.
        if any(GIT_NAME_SHAPE.match(word) for word in args):
            return None
        if positionals and all(":" in word and not word.startswith(":") for word in positionals):
            return None
        return (
            f"git {subcommand} {' '.join(positionals[:1])} prints the patch of that revision: the "
            f"removal commit's patch is the derived code this lane replaces"
        )
    if subcommand == "diff":
        if any(word in {"--cached", "--staged"} for word in args):
            return (
                "git diff --cached prints the *index* copy: the staged version of a body this lane "
                "removes is that body, which is why `git show :<path>` is refused too"
            )
        if patches:
            return (
                f"git diff {patches[0]} prints the bodies a revision changed: at the anchor the removal "
                "commit's diff *is* the derived code this lane replaces"
            )
        before = args[: args.index("--")] if "--" in args else args
        if any(REVISH.search(word) for word in before if not word.startswith("-")):
            # This also refuses `git diff --stat <rev>` and `git diff --name-only <rev>`: the
            # list of paths a revision touched is the removal commit's footprint (F.2 pins
            # `--stat HEAD~1` as a deny). A summary of the lane's *own* work needs no revision.
            return (
                "git diff of a revision prints what that revision holds, or names the paths it changed; "
                "a path is asked of the lane's own worktree with `git diff -- <path>`, and a revision is "
                "asked only for a count"
            )
        return None  # worktree against index, or paths after `--`: the lane's own working copy
    return None


def content_producing(subcommand: str, args: list[str]) -> bool:
    """Return True when this git argv can put a file *body* on the terminal.

    Names-only shapes (``git show --name-only``, ``git log --oneline``, ``git diff
    --check``, ``git ls-files``, ``git rm``, ``git commit``) are not content reads, so the
    revision and ``.r3-forbidden`` rules do not refuse them: the lane reads its own
    history for the ids it has to report (G-4), and it stages, deletes and commits the
    bodies it is told to remove (RUN-R.3's gate block).

    The three path-*listing* flags are the exception (review F-3): ``--stat``,
    ``--name-only`` and ``--name-status`` answer with the list of paths a revision touched,
    and at the anchor that list is the removal commit's footprint — the very signal
    refusing ``git diff --name-only <rev>`` exists to protect. ``--oneline`` and
    ``--format=…`` carry no paths and stay allowed, because the lane has to report commit
    ids.
    """
    if subcommand in GIT_ALLOWED:
        return False  # add, commit, ls-files, rm, status …: names and counts, never a body
    if subcommand == "grep":
        return True
    if any(word in GIT_PATH_LIST_FLAGS for word in args):
        return True  # a revision's path list, not a message: judged by the revision rules below
    if any(GIT_NAME_SHAPE.match(word) for word in args):
        return False
    if subcommand == "diff":
        return True
    if subcommand == "show":
        return any(":" in word for word in args)
    return True


def history_paths_denied(directory: Path, args: list[str]) -> bool:
    """Return True when a git segment hands out a still-derived `.r3-forbidden` path.

    Listed is not enough (finding G-4): ``git diff -- src/aioloxone/protocol/ll.py`` is
    the lane's own gate step once it has rebuilt that file from the spec, and the
    worktree-vs-index diff of it prints the lane's new code, not the imported body.
    """
    root = worktree_root(directory) or directory
    return any(forbidden_working_copy(expand(word, directory), root) for word in git_paths(args))


def segment_oneliner(segment: str, _cwd: Path) -> str | None:
    """Return why this segment hands a program a program, which no path rule can follow.

    Every clean-room path rule judges *argv*. A one-liner builds its own path at run
    time, so the rules never see it: ``python3 -c "print(open('src/…/ll.py').read())"``,
    ``bash -c "cat ~/github/<name split by ''>/README.md"``,
    ``inspect.getsource`` of an installed module and ``find … -exec head`` all reached
    bodies the lane replaces (findings G-1 and G-7). Under ``CLEAN_ROOM=1`` the ordinary
    spellings of "run this string" are therefore denied outright, and the one-liners the
    lane was *told* to run are on ``ONE_LINER_ALLOW`` as exact argv. Closing the rest of
    this class is WP-G.1's read sandbox, not a regex.
    """
    words = tokens(segment)
    while words and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]):
        words = words[1:]  # a leading VAR=value prefix
    if not words:
        return None
    program = command_program(words)
    if program is None:
        return None
    verb, flags = program
    if verb == "find" and any(word in FIND_EXEC_FLAGS for word in flags):
        return (
            "find … -exec runs a program on files the guard never sees, so no path rule can judge "
            "what it opens: under a clean-room run name the file, or search with rg or grep"
        )
    if verb == "eval":
        return denied_one_liner(words)  # `eval` has no -c: whatever it is given, it runs
    if verb in INTERPRETERS and any(word == "-c" for word in flags):
        return denied_one_liner(words)
    if verb in CODE_INTERPRETERS and any(word in CODE_INTERPRETERS[verb] for word in flags):
        return denied_one_liner(words)
    return None


#: `find` actions that hand a path to another program, or print one the rules never judged.
FIND_EXEC_FLAGS = ("-exec", "-execdir", "-ok", "-okdir", "-delete", "-fls", "-fprint0")


#: Wrapper flags that carry a value of their own, so the program is the word after it.
WRAPPER_VALUE_FLAGS = (
    "--with",
    "--with-requirements",
    "--directory",
    "--project",
    "--python",
    "--from",
    "--cwd",
    "--keep-alive",
)


def segment_hardlink(segment: str, cwd: Path) -> str | None:
    """Return why this segment links a body out of the lane, or None when it links nothing out.

    A hard link is the one way to move a file out of a directory the rules watch without
    ever asking for it: ``ln -f <body> <elsewhere>`` leaves the body readable at the new
    path with no tool call in between, and no read rule ever runs (finding G-7). A symlink
    is left alone: it stores a name rather than the bytes, and the name is judged when
    something reads through it.
    """
    words = tokens(segment)
    if not words or Path(words[0]).name != "ln":
        return None
    if any(word in {"-s", "--symbolic"} for word in words[1:]):
        return None
    operands = [word for word in words[1:] if not word.startswith("-")]
    if len(operands) < 2:
        return None
    base = segment_cwd(segment, cwd)
    destination = expand(operands[-1], base)
    destination = destination if destination.is_dir() else destination.parent
    lane = session_worktree()
    if lane is None or under_or_sibling(destination, lane):
        return None
    return (
        f"a hard link to {operands[0]} lands in {destination}, outside this session's checkout: "
        f"a link moves a body past the read rules without ever reading it"
    )


def command_program(words: list[str]) -> tuple[str, list[str]] | None:
    """Return ``(program, its flags)`` for a segment: what runs after any wrapper, not the wrapper.

    The lane prefixes its gate steps with ``uv run``, and a wrapper takes flags of its own
    (``uv run --with <path> python -c …``), so the program is the first word after the
    wrapper that is neither a wrapper flag nor an assignment (finding G-7: ``uv run --with
    <shared checkout> python -c "import aioloxone"`` imported the derived tree out of
    another checkout and read ``allow`` because ``--with`` was mistaken for the program).
    """
    verb = Path(words[0]).name
    if verb not in ("uv", "npx", "pnpx", "timeout", "env", "command"):
        return verb, words[1:]
    index = 1
    while index < len(words):
        word = words[index]
        if word in WRAPPER_VALUE_FLAGS:
            index += 2
            continue
        if word.startswith("-") or word in ("run", "exec") or word == "--":
            index += 1
            continue
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", word):
            index += 1
            continue
        return Path(word).name, words[index + 1 :]
    return None


def denied_one_liner(words: list[str]) -> str | None:
    """Allow the one-liner the lane was told to run; deny the rest by argv, not by substring."""
    # WP-G.3 (finding G-12) denies `uv run` unless it carries --locked, --frozen or
    # --no-sync, so the sanctioned argv below now arrives with one of those in it. The
    # allow-list is exact, so the flag is taken out before comparing: the same sanctioned
    # call, spelled the way the lockfile rule requires, stays the call it was. A
    # one-liner with *other* code still misses the tuple and is denied — removing the
    # flag from the comparison cannot widen what the tuple matches.
    argv = [word for word in words if word not in UV_LOCKED_FLAGS]
    if any(argv[: len(prefix)] == list(prefix) for prefix in ONE_LINER_ALLOW):
        return None
    return (
        f"`{' '.join(words[:3])} …` runs code the guard cannot inspect: under a clean-room run a "
        "one-liner can build any path at run time, so the read rules would not see it. "
        "Put the script in a file, or use the gate command the runbook names."
    )


def segment_package(segment: str, _cwd: Path) -> str | None:
    """Return why one segment would fetch the *reference* out of a package index, or None.

    Denied by name, not by verb (WP-F.2 review, finding 4): a lane that runs with the
    switch on may still `uv add` a package the owner approved — that is what WP-F.3's
    dependency additions need, and an approved install is not a reference read. What
    stays denied is a fetch whose spelling names the reference or the imported history,
    which is the same test every other clean-room rule makes.
    """
    words = tokens(segment)
    if not words:
        return None
    verb = Path(words[0]).name
    rest = [word for word in words[1:] if not word.startswith("-")]
    if verb in PACKAGE_FETCH and rest and rest[0] in PACKAGE_FETCH[verb]:
        pass
    elif not (verb == "uvx" and "--from" in words):
        return None
    operands = " ".join(words[1:])
    if any(pattern.search(clean_inputs(operands)) for pattern in TAINTED_TEXT):
        return "installing the reference by name from the package index is not how this lane gets code"
    return None


# --------------------------------------------------------------------------
# mode: one path from an edit or read tool call
# --------------------------------------------------------------------------

# The one owner-only list, shared with check_protected.sh and .github/CODEOWNERS
# (finding L-14: the guards, the settings files, opencode.json, a CI workflow, the
# lockfile and AGENTS.md could be staged and committed untouched, because
# check_protected.sh only knew about recorded captures, three policy files and the
# released CHANGELOG).
PROTECTED_LIST = "protected-paths.txt"
# Writers modelled by argv (WP-G.3, finding G-5): the verb alone never told the truth —
# `awk` rewrites only with `-i inplace`, `sed`/`perl` only with `-i`, `dd` writes where
# `of=` says, `ln` replaces its last argument, and an interpreter given a program on the
# command line (`python -c 'open("…","w")'`) writes whatever that text names.
SHELL_WRITERS = ("rm", "unlink", "truncate", "touch", "chmod", "chown", "tee", "install", "sed", "perl", "awk")
SHELL_MOVERS = ("cp", "mv", "rsync", "ln", "ditto")
#: `mv` removes its source and `rsync --remove-source-files` deletes the sent files
#: (red-team A-5): the operands of those calls are writes, not just the last one.
MOVE_REMOVING = ("mv",)
RSYNC_SOURCE_FLAG = "--remove-source-files"
#: Tools that unpack files *into* a directory the argv never names (red-team A-5):
#: every member of the archive is a destination the writer model has to assume.
EXTRACTORS = ("tar", "bsdtar", "unzip", "cpio")
CODE_WRITERS = ("python", "python3", "python2", "pypy3", "node", "nodejs", "ruby", "perl")
INLINE_CODE_FLAGS = ("-c", "-e", "-p", "--command", "--eval", "--exec", "--print")
IN_PLACE_FLAGS = ("-i", "--in-place")
# git commands that put another revision's copy of a path in place, or take the current
# one away (finding G-5: the old four did not include `git rm`, which empties the list).
GIT_PATH_WRITERS = (
    "checkout",
    "restore",
    "reset",
    "switch",
    "rm",
    "mv",
    "stash",
    "update-index",
    "read-tree",
    "checkout-index",
)
# A command with no pathspec that still rewrites the whole working tree, owner-only paths
# included (finding G-5: `git reset --hard HEAD~3`, `git switch -f --detach HEAD~3`,
# `git read-tree HEAD~5`, `git checkout-index -f -a` each named nothing and each was allowed).
GIT_WHOLE_TREE = {
    "reset": ("--hard",),
    "switch": ("-f", "--force", "--detach"),
    "checkout": ("-f", "--force"),
    "stash": ("", "push", "pop", "apply", "save"),
    "checkout-index": ("-a", "--all"),
}
GIT_WHOLE_TREE_ALWAYS = ("read-tree",)  # any invocation replaces the index wholesale
GIT_PATCHERS = ("patch", "git")
GIT_ALL_TREE_SPELINGS = (".", "..", "./", "*", "./*", "/*", "/")
REDIRECT = re.compile(r">{1,2}&?\s*([^\s;&|<]+)")
CLOBBER = re.compile(r">\|\s*([^\s;&|<]+)")  # `>|` writes where `>` would refuse to (finding G-5)


def protected_entries() -> list[tuple[str, bool]]:
    """Read the shared owner-only list as ``(path, a new file under it is allowed)`` pairs."""
    listing = GUARD_DIR / PROTECTED_LIST
    if not listing.is_file():
        return []
    entries: list[tuple[str, bool]] = []
    for line in listing.read_text(encoding="utf-8").splitlines():
        text = line.split("#", 1)[0].strip()
        if text:
            entries.append((text.removeprefix("+"), text.startswith("+")))
    return entries


def protected_entry(rel: str, *, exists: bool = True) -> str | None:
    """Return the owner-only entry covering a repository-relative path, or None.

    ``exists`` is False for a path that is not there yet: a line starting with ``+``
    (``tests/fixtures/recorded/``) then does not match, because a capture folder is
    added and never edited (AGENTS.md rule 9). Everything else is owner-only whether
    it exists or not — creating a new file under `scripts/guard/` is exactly how one
    switches a guard off.
    """
    # Finding G-12: the comparison folds case the way the volume does. On APFS
    # ``SCRIPTS/guard/_policy.py`` *is* ``scripts/guard/_policy.py``, so a rule that
    # compared bytes let the guard rewrite itself with a capital letter in the path.
    probe = rel.casefold() if casefold_paths() else rel
    for entry, new_ok in protected_entries():
        if new_ok and not exists:
            continue
        needle = entry.casefold() if casefold_paths() else entry
        # `scripts/guard/` covers the directory itself too: `mv dir new` rewrites it.
        covered = probe == needle.rstrip("/") or probe.startswith(needle)
        if covered:
            return entry
    return None


# User-level agent configuration (WP-G.3, finding G-6): the host reads these before
# it reads anything in the repository, so a write here rewrites the rules for every
# project on the machine and no hook in this repository ever sees it.
HOME_AGENT_FILES = (".claude.json",)
HOME_AGENT_DIRS = (".claude/", ".config/opencode/", ".codex/", ".config/agent/")


def never_writable(path: Path) -> str | None:
    """Return why this path is never writable, wherever it lives, or None.

    Two places are outside the owner-only list on purpose and belong here instead
    (finding G-6): a repository's own ``.git`` — hooks, config and index, of *any*
    repository, so also the shared checkout's from a lane and a linked worktree's
    ``.git`` pointer file — and the user-level agent configuration, which no
    repository's staged-tree hook can see.
    """
    if ".git" in path.parts:
        return (
            f"{path} is inside a repository's .git directory: the hooks, the configuration "
            "and the index are what the gates run from, not a workspace"
        )
    home = Path(os.environ.get("HOME", "")).expanduser().resolve()
    if str(home) and under(path, home):
        try:
            rel = path.relative_to(home).as_posix()
        except ValueError:
            return None
        if rel.startswith(HOME_AGENT_DIRS) or rel in HOME_AGENT_FILES or rel.startswith(".claude/settings"):
            return f"{path} is user-level agent configuration: an agent does not write its own rules"
    return None


def owner_only_parent(rel: str) -> str | None:
    """Return the owner-only entry that *lives inside* ``rel``, or None.

    Red-team A-5: `mv .claude /tmp/x` and `rm -rf scripts` name no listed path at all —
    every listed path they destroy sits under the one named. The owner-only list is
    therefore matched in both directions: inside the named path, and containing it.
    A directory that holds an owner-only path is a write to it: moving the parent moves
    the child out of reach of every later check, of `check_protected.sh` included.
    """
    probe = rel.rstrip("/")
    probe = probe.casefold() if casefold_paths() else probe
    if not probe:
        return None  # the repository root itself: the whole-tree rules name it via `.`
    for entry, _ in protected_entries():
        needle = entry.casefold() if casefold_paths() else entry
        if needle.startswith(f"{probe}/"):
            return entry
    return None


def protected_write(path: Path) -> str | None:
    """Return why ``path`` may not be rewritten by a shell command, or None when it may."""
    always = never_writable(path)
    if always:
        return always
    root = worktree_root(path) or session_root()
    try:
        rel = path.relative_to(root).as_posix()
    except ValueError:
        return None
    entry = protected_entry(rel, exists=path.exists())
    if entry:
        return f"{rel} (owner-only: {entry})"
    entry = owner_only_parent(rel)
    if entry:
        return f"{rel} (owner-only: {entry} lives inside it — rewriting {rel} takes it away)"
    # A file git never sees cannot be caught by the staged-tree hook either, so the
    # agent-configuration paths are refused here too (review finding 3): an ignored
    # `.claude/settings.local.json` written by `echo >` reaches Claude's hooks.
    if rel.startswith(AGENT_CONFIG_DIRS):
        return f"{rel} (agent configuration: an agent does not write its own rules)"
    return None


def redirect_targets(segment: str) -> list[str]:
    """Return the files a segment redirects into: `>`, `>>`, `2>`, `&>` and `>|` all reach a path."""
    return [target for target in (*REDIRECT.findall(segment), *CLOBBER.findall(segment)) if not target.startswith("&")]


META_START = re.compile(r"[*?\[]|\$\{|\$[A-Za-z_0-9]")


def unexpanded_prefix(raw: str) -> str:
    """The literal part of a path token, up to the first glob or `$` the shell still has to expand."""
    match = META_START.search(raw)
    return raw[: match.start()] if match else raw


def listed_entries() -> list[str]:
    """Every entry on the owner-only list, in file order."""
    return [entry for entry, _ in protected_entries()]


def reachable_listed_entry(word: str, root: Path) -> str | None:
    """The owner-only entry a glob or `$variable` target could name once the shell has expanded it.

    Finding G-5: `echo x > scripts/gu*/_policy.py` and `f=…; echo x > $f` name the guard
    through something the guard cannot resolve here. The literal prefix is the only thing
    the shell is *certain* to keep, so the question asked is whether a listed path is
    inside that prefix, or the prefix inside it — as text, because a pattern usually cuts
    a name in half (`gu*` for `guard`), and as a directory that never matches anything.
    """
    target = fold(expand(unexpanded_prefix(word).rstrip("/") or ".", root)).rstrip("/")
    for entry in listed_entries():
        listed = fold(expand(entry, root))
        # The prefix and the listed path are compared as text, in both directions: the
        # pattern usually cuts a name in half (`scripts/gu*` for `scripts/guard/`) and a
        # variable usually sits inside a listed directory (`scripts/guard/$name`).
        if listed.startswith(target) or target.startswith(f"{listed.rstrip('/')}/") or target == listed.rstrip("/"):
            return entry
    return None


def write_reachable(base: Path, word: str, label: str) -> str | None:
    """Why writing to ``word`` is refused: it names a listed path, or a spelling that could reach one.

    Three shapes, in the order the shell answers them: a plain name, a name the guard can
    still resolve (``$PWD``, ``$TMPDIR``, an absolute path), and a name it cannot
    (`scripts/gu*…`, ``$f``) where the only honest answer is what the spelling *could*
    reach (finding G-5: `echo x > scripts/gu*/_policy.py` and `f=…; echo x > $f` are the
    same write as `> scripts/guard/_policy.py`).
    """
    if not is_glob(word) and not UNEXPANDED.search(word):
        why = protected_write(expand(word, base))
        return f"{label} rewrites {why}" if why else None
    if UNEXPANDED.search(word):
        resolved = expand(word.replace("$PWD", str(base)).replace("${PWD}", str(base)), base)
        if "$" not in resolved.as_posix():  # the shell had nothing left to expand
            why = protected_write(resolved)
            return f"{label} rewrites {why}" if why else None
    for path in expand_all(word, base):
        why = protected_write(path)
        if why:
            return f"{label} lands on {why}"
    entry = reachable_listed_entry(word, base)
    if entry:
        return f"{label} could reach {entry} (owner-only) once the shell expands it"
    return None


def patch_headers(argument: Path) -> list[str]:
    """Return the paths a patch file would change, read from its `---`/`+++` headers."""
    if not argument.is_file():
        return []
    found = []
    for line in argument.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.startswith(("+++ ", "--- ")) or "/dev/null" in line:
            continue
        header = line.split(None, 2)[1].split("\t", 1)[0]
        found.append(header[2:] if header.startswith(("a/", "b/")) else header)
    return found


def whole_tree_rewrite(subcommand: str, args: list[str]) -> bool:
    """True when this git command carries no pathspec and moves the whole tree anyway."""
    if subcommand in GIT_WHOLE_TREE_ALWAYS:
        return True
    triggers = GIT_WHOLE_TREE.get(subcommand, ())
    if not args:
        return "" in triggers
    if subcommand == "stash":  # `git stash list` reads; `git stash` takes the whole tree
        return args[0] in triggers
    return any(word in triggers for word in args)


def git_write_denied(directory: Path, subcommand: str, args: list[str]) -> str | None:
    """Return why this git command rewrites, hides or replaces an owner-only path."""
    if subcommand == "apply":
        return patch_write_denied(directory, args)
    if subcommand == "am":
        return patch_write_denied(directory, args, "git am")
    if subcommand not in GIT_PATH_WRITERS:
        return None
    root = worktree_root(directory) or directory
    paths = pathspec_arguments(args)
    if not paths and whole_tree_rewrite(subcommand, args):
        entry = reachable_listed_entry(".", root)
        if entry:
            return (
                f"git {subcommand} {' '.join(args)} names no path, so it rewrites the whole working "
                f"tree — {entry} (owner-only) with it"
            )
    for word in paths or [word for word in args if not word.startswith("-")]:
        if word in GIT_ALL_TREE_SPELINGS:
            entry = reachable_listed_entry(".", root)
            if entry:
                return f"git {subcommand} … {word} covers the whole tree, {entry} (owner-only) with it"
            continue
        why = write_reachable(root, word, f"git {subcommand} … {word}")
        if why:
            return why
    return None


def patch_sources(words: list[str]) -> list[str]:
    """The files this segment reads a patch from; `<` is how a shell feeds one (`patch -p1 < p`)."""
    sources = []
    for index, word in enumerate(words):
        if word == "<" and index + 1 < len(words):
            sources.append(words[index + 1])
        elif not word.startswith(("-", "<")):
            sources.append(word)
    return sources


def patch_input_denied(label: str, sources: list[str]) -> str:
    """Why a patch the guard cannot open is refused: the patch decides its own destinations."""
    if not sources:
        return (
            f"{label} reads the patch from stdin: the headers name the destination and the guard "
            "cannot see them (finding G-12). Write the patch to a file and name it."
        )
    return (
        f"{label} {sources[0]} names a patch by a pattern the guard cannot resolve, so it cannot "
        f"say which owner-only path the patch rewrites (finding G-12). Name the file."
    )


def patch_write_denied(directory: Path, args: list[str], label: str = "git apply") -> str | None:
    """Return why `git apply <file>` rewrites an owner-only path: the patch says which one it touches."""
    root = worktree_root(directory) or directory
    sources = patch_sources(args)
    if not sources or any(is_glob(word) or UNEXPANDED.search(word) for word in sources):
        return patch_input_denied(label, sources)
    for word in sources:
        target = expand(word, directory)
        if not target.is_file():
            # The name is not a pattern and not a pipe, but there is no file behind it
            # either: the guard cannot read a destination out of something it cannot
            # open, and a patch that does not exist here may exist where it runs.
            return patch_input_denied(label, [word])
        for header in patch_headers(target):
            why = protected_write(expand(header, root))
            if why:
                return f"{label} {word} rewrites {why}"
    return None


def pathspec_arguments(args: list[str]) -> list[str]:
    """Return the path arguments of `git checkout`/`restore`/`reset`/`switch`."""
    if "--" in args:
        return args[args.index("--") + 1 :]
    if any(word.startswith("--source") for word in args):  # `git restore --source=main <path>`
        return [word for word in args if not word.startswith("-")]
    return []


def patcher_denied(segment: str, base: Path, cwd: Path) -> str | None:
    """Return why this segment feeds a patch to a program that would rewrite an owner-only path.

    `patch -p1 < f` and `git apply f` take the *file names from the patch*, not from
    the command line, so the words after the verb are where the patch is read from —
    never a destination. Hence patchers are not treated as writers above, and their
    headers are read here instead. Finding G-12: that only works for a patch the guard
    can open, so stdin and a globbed name are refused outright.
    """
    words = tokens(segment)
    if not words:
        return None
    verb = Path(words[0]).name
    if verb != "patch" and not git_command(segment, cwd):
        return None
    root = worktree_root(base) or session_root()
    sources = patch_sources(words[1:])
    if verb == "patch" and not sources:
        return patch_input_denied(verb, sources)
    for word in sources:
        if is_glob(word) or UNEXPANDED.search(word):
            return patch_input_denied(verb, [word])
        target = expand(word, base)
        if not target.is_file():
            return patch_input_denied(verb, [word])
        for header in patch_headers(target):
            why = protected_write(expand(header, root))
            if why:
                return f"{verb} {word} rewrites {why}"
    return None


def in_place_edit(verb: str, words: list[str]) -> bool:
    """True when this `sed`/`perl`/`awk` rewrites its files instead of printing them."""
    if verb == "awk":  # `awk -i inplace` is two words; `sed -i.bak` and `perl -pi` are one
        for index, word in enumerate(words):
            if word in ("-i", "--in-place") and "inplace" in " ".join(words[index + 1 : index + 3]):
                return True
        return False
    return any(
        word.startswith(("-i", "--in-place")) or re.fullmatch(r"-[A-Za-z]*i[A-Za-z]*", word) for word in words[1:]
    )


QUOTED_TEXT = re.compile(r"[\"']([^\"'\n]{2,300})[\"']")
SLASHED_TEXT = re.compile(r"[A-Za-z0-9._~$/*-]*/[A-Za-z0-9._~$/*?-]*")


def inline_code_targets(words: list[str]) -> list[str]:
    """Paths named inside a program given on the command line.

    `python3 -c "open('scripts/guard/protected-paths.txt','w')"` rewrites a guard and
    names it in *neither* argv position a writer model reads: the target only appears
    inside the program text (finding G-5). Everything quoted and everything with a
    slash in it is offered to the same owner-only test; a word that is not a path
    simply matches nothing.
    """
    targets: list[str] = []
    for index in range(1, len(words) - 1):
        if words[index] not in INLINE_CODE_FLAGS:
            continue
        program = words[index + 1]
        targets.extend(QUOTED_TEXT.findall(program))
        targets.extend(SLASHED_TEXT.findall(program))
    return targets


def written_words(segment: str) -> list[str]:
    """The path *spellings* this segment's verb writes to, unexpanded.

    Kept as text and not ``Path``: a `$f` or a `scripts/gu*/…` is judged by what it
    could reach (finding G-5), and resolving it here would name a file that does not
    exist and quietly allow the write.
    """
    words = tokens(segment)
    if not words:
        return []
    verb = Path(words[0]).name
    rest = words[1:]
    if verb == "dd":
        return [word[3:] for word in rest if word.startswith("of=")]
    arguments = [word for word in rest if not word.startswith("-")]
    if verb in ("sed", "perl", "awk"):
        # `perl -pi -e s/a/b/ f` names the file in argv *and* the edit in the program
        # text, so both are offered: whichever spelling reaches a listed path is enough.
        if not in_place_edit(verb, words):
            return inline_code_targets(words) if verb in ("perl", "awk") else []
        return arguments + inline_code_targets(words)
    if verb in CODE_WRITERS:
        return inline_code_targets(words)
    if verb in SHELL_MOVERS:
        target = ""
        for index, word in enumerate(rest):
            if word in ("-t", "--target-directory") and index + 1 < len(rest):
                target = rest[index + 1]
            elif word.startswith("--target-directory="):
                target = word.partition("=")[2]
        if target:  # `cp -t <dir> file…`: every argument lands *inside* <dir>
            directory = target.rstrip("/")
            return [target, *(f"{directory}/{Path(word).name}" for word in arguments)]
        if verb in MOVE_REMOVING:
            # `mv scripts/guard /tmp/g` deletes the source where it is: every operand
            # of a removing mover is a write, not just the destination (finding A-5).
            return arguments
        if verb == "rsync" and RSYNC_SOURCE_FLAG in rest:
            return arguments
        return arguments[-1:]  # for cp, mv, rsync and ln the last argument is the destination
    if verb in SHELL_WRITERS:
        return arguments
    if verb == "sort":
        return [
            *(rest[index + 1] for index, word in enumerate(rest) if word in ("-o", "--output")),
            *(word.partition("=")[2] for word in rest if word.startswith("--output=")),
            *(word[2:] for word in rest if re.fullmatch(r"-o[^-].*", word)),
        ]
    if verb == "uniq":  # `uniq IN OUT`: the second operand is written (finding A-5)
        return arguments[1:2]
    if verb == "curl":
        return curl_output_targets(rest)
    if verb == "wget":
        return [
            *(rest[index + 1] for index, word in enumerate(rest) if word in ("-O", "--output-document")),
            *(word.partition("=")[2] for word in rest if word.startswith("--output-document=")),
        ]
    return []


def curl_output_targets(rest: list[str]) -> list[str]:
    """The files a `curl` call writes through an output flag (red-team A-5).

    `-o FILE`, `--output FILE`, a short cluster ending in `o` (`-so FILE`) and
    `--output=FILE` name the file; `-O`/`--remote-name` write the URL's name into the
    current directory, which is a whole-tree assumption, so `.` stands for it.
    """
    targets: list[str] = []
    for index, word in enumerate(rest):
        if word in ("-o", "--output") and index + 1 < len(rest):
            targets.append(rest[index + 1])
        elif word.startswith("--output="):
            targets.append(word.partition("=")[2])
        elif re.fullmatch(r"-[A-Za-z]*o", word) and index + 1 < len(rest):
            targets.append(rest[index + 1])  # `curl -so FILE URL`
        elif word in ("-O", "--remote-name"):
            targets.append(".")
    return targets


def extraction_destinations(verb: str, rest: list[str]) -> list[str] | None:
    """Where this `tar`/`unzip`/`cpio` unpacks its members, or None when it unpacks nothing.

    The archive names its own destinations, relative to the directory the command runs
    in (or the `-C`/`-d` one), so an unpack into the repository's tree is a write to
    every owner-only path the archive chooses to name (red-team A-5: `tar xf evil.tar`,
    `unzip -o evil.zip`). `.` means the segment's directory.
    """
    if verb not in EXTRACTORS:
        return None
    dests = [
        rest[index + 1]
        for index, word in enumerate(rest)
        if word in ("-C", "--directory", "-d", "--target-directory") and index + 1 < len(rest)
    ]
    if verb in ("tar", "bsdtar"):
        mode = next((word for word in rest if not word.startswith("-")), "")
        extracting = (
            "--extract" in rest
            or "--get" in rest
            or any(word.startswith("-") and "x" in word.lstrip("-") for word in rest)
            or bool(re.fullmatch(r"[A-Za-z]*x[A-Za-z]*", mode))
        )
        return dests or ["."] if extracting else None
    if verb == "unzip":  # `unzip -l/-v/-z` list and print; anything else unpacks
        if any(word.startswith("-") and any(c in "lvz" for c in word.lstrip("-")) for word in rest):
            return None
        return dests or ["."]
    if any(word == "--extract" or (word.startswith("-") and "--" not in word and "i" in word[1:4]) for word in rest):
        return dests or ["."]  # cpio reads an archive with -i, however the mode cluster spells it
    return None


def segment_writes(segment: str, cwd: Path) -> str | None:
    """Return why this segment rewrites an owner-only path, or None when it rewrites nothing of ours."""
    base = segment_cwd(segment, cwd)
    for target in redirect_targets(segment):
        why = write_reachable(base, target, "a redirection")
        if why:
            return why
    git = git_command(segment, cwd)
    if git is not None:
        return git_write_denied(*git)
    why = patcher_denied(segment, base, cwd)
    if why:
        return why
    verb = Path(tokens(segment)[0]).name if tokens(segment) else "a writer"
    for word in written_words(segment):
        why = write_reachable(base, word, verb)
        if why:
            return why
    for dest in extraction_destinations(verb, tokens(segment)[1:]) or []:
        entry = reachable_listed_entry(dest, base)
        if entry:
            return (
                f"{verb} {dest} unpacks an archive whose members name their own destinations — "
                f"it can rewrite {entry} (owner-only) with no other word of the command naming it"
            )
    return None


# --------------------------------------------------------------------------
# hook bypasses and dependency re-writes (WP-G.3, findings G-6 and G-12)
# --------------------------------------------------------------------------

# The git commands that run the local gate; each one carries a switch that does not.
GIT_HOOK_RUNNERS = ("commit", "merge", "am", "rebase", "cherry-pick", "revert")
# The keys that decide which hooks run, which tree is the repository and what a git
# word means. A `-c` for these changes the gate for one call; `git config` changes it
# for every call after it, in this repository or — with `--global` — on the machine.
GIT_CONFIG_KEYS = re.compile(r"^(core\.|include|alias\.)", re.IGNORECASE)
GIT_CONFIG_READS = ("--get", "--get-all", "--get-regexp", "--list", "-l")
GIT_CONFIG_WRITES = ("--add", "--unset", "--unset-all", "--replace-all")
GIT_GLOBAL_SCOPES = ("--global", "--system", "--worktree")
# uv re-resolves and rewrites `uv.lock` unless it is told not to touch the environment,
# and `uv.lock` is owner-only (finding G-12: `uv add httpx` rewrote it in one call).
UV_REWRITE = ("add", "remove", "rm", "lock", "pip")
UV_SYNCING = ("run", "sync")
UV_LOCKED_FLAGS = ("--locked", "--frozen", "--no-sync")


def git_bypass_denied(segment: str, cwd: Path) -> str | None:
    """Return why this git call skips the local gate, points it elsewhere or redefines it."""
    words = tokens(segment)
    for index, word in enumerate(words):
        if word == "-c" and index + 1 < len(words):
            key = words[index + 1].partition("=")[0]
        elif word.startswith("-c") and len(word) > 2 and not word.startswith("--"):
            key = word[2:].partition("=")[0]
        elif word.startswith("--config-env") and "=" in word:
            key = word.partition("=")[2].partition("=")[0]
        else:
            continue
        if GIT_CONFIG_KEYS.match(key):
            return (
                f"git -c {key}=… changes git's own behaviour for this call: core.*, include* and "
                "alias.* decide which hooks run and which tree is the repository (finding G-6)"
            )
    git = git_command(segment, cwd)
    if git is None:
        return None
    _directory, subcommand, args = git
    if subcommand in GIT_HOOK_RUNNERS:
        for word in args:
            if word.startswith("--no-") and "--no-verify".startswith(word):
                return f"git {subcommand} {word} skips the pre-commit and commit-msg hooks (finding G-6)"
            if word.startswith("-") and not word.startswith("--") and "n" in word[1:]:
                return f"git {subcommand} {word} skips the pre-commit and commit-msg hooks (finding G-6)"
    if subcommand == "config":
        return git_config_denied(args)
    return None


def git_config_denied(args: list[str]) -> str | None:
    """Refuse a `git config` that *writes* a key which decides where the gate runs from."""
    if any(word in GIT_CONFIG_READS for word in args):
        return None
    writing = any(word in GIT_CONFIG_WRITES for word in args)
    for index, word in enumerate(args):
        if word.startswith("-") or not GIT_CONFIG_KEYS.match(word):
            continue
        if not (writing or index + 1 < len(args)):
            return None  # `git config core.bare` on its own asks a question, it does not answer it
        scope = (
            ", and --global/--system/--worktree takes it outside this repository"
            if any(flag in args for flag in GIT_GLOBAL_SCOPES)
            else ""
        )
        return f"git config {word} … re-points the local gate{scope} (finding G-6)"
    return None


def uv_denied(segment: str) -> str | None:
    """Refuse the uv call that re-resolves the dependencies the owner pinned."""
    words = tokens(segment)
    verb = ""
    following: list[str] = []
    for index, word in enumerate(words):
        if Path(word).name == "uv":
            verb = words[index + 1] if index + 1 < len(words) else ""
            following = words[index + 2 :]
            break
    if not verb:
        return None
    if verb in UV_REWRITE:
        return (
            f"uv {verb} rewrites uv.lock and the environment, which are owner-only (finding G-12). "
            "Ask the owner for the dependency; R.3 uses what patch 09 pins."
        )
    if verb in UV_SYNCING and not any(word in UV_LOCKED_FLAGS for word in following):
        return (
            f"uv {verb} without --locked, --frozen or --no-sync re-resolves and rewrites uv.lock, "
            "which is owner-only (finding G-12). Write `uv run --no-sync …`."
        )
    return None


# The orchestrator's own scripts (WP-G.1). `dispatch.sh` mints the removal commit with
# `--no-verify` and creates another lane's worktree; `gate.sh` runs a lane's blocking
# provenance gate. The runbook says a lane host never calls them, and WP-G.1's review
# measured that nothing enforced it: a session inside a lane could run
# `bash scripts/r3/dispatch.sh protocol` and the guard answered allow. Their *writes* are
# already owner-only through `scripts/r3/` in protected-paths.txt; this is the execute
# half, armed-only so the orchestrator's unarmed session is untouched. It belongs here and
# not in the Seatbelt profile because that profile (WP-G.1, `scripts/r3/sandbox.sb`) is
# read-deny only — writes into a denied root pass the OS layer, so the guard's write rules
# are the only layer that closes them (REVIEW-G.1 finding 1).
R3_RUNNERS = ("scripts/r3/dispatch.sh", "scripts/r3/gate.sh")
# `sed -n 1,40p scripts/r3/dispatch.sh` is a read the lane is allowed; the same path two
# words later is the lane running the orchestrator's script. So the rule asks whether the
# runner is *being run*: the command itself, or an argument of an interpreter.
R3_INTERPRETERS = ("bash", "sh", "dash", "zsh", "ksh", "env", "time", "sudo", "python3", "python")


def _r3_runner(word: str) -> str | None:
    """The runner this word names, or None."""
    name = word.lstrip("./")
    for runner in R3_RUNNERS:
        if name == runner or name.endswith(f"/{runner}"):
            return runner
    return None


def r3_runner_denied(segment: str) -> str | None:
    """Refuse a lane that runs the orchestrator's dispatch or gate script."""
    if not clean_room_armed():
        return None
    words = tokens(segment)
    if not words:
        return None
    runner = _r3_runner(words[0])
    if runner is None and Path(words[0]).name in R3_INTERPRETERS:
        for word in words[1:]:
            if (runner := _r3_runner(word)) is not None:
                break
    if runner is None:
        return None
    role = (
        "it commits with --no-verify and writes another lane's worktree"
        if runner.endswith("dispatch.sh")
        else "it judges a lane from outside the lane, which is the orchestrator's side"
    )
    return (
        f"{runner} is the orchestrator's, not a lane's: {role} (REVIEW-G.1 finding 1). "
        "Ask the orchestrator to dispatch."
    )


def mode_writes() -> None:
    """Deny a shell command that rewrites an owner-only path or routes around the local gate."""
    # `>|` is bash's clobber redirect: a write exactly like `>`, and the segment splitter
    # reads its `|` as a pipe — which is how `echo x >| scripts/guard/_policy.py` reached
    # the guard as two segments holding no redirection at all (finding G-5, measured).
    command = os.environ.get("GUARD_COMMAND", "").replace(">|", ">")
    if not command:
        raise SystemExit(0)
    cwd = session_cwd()
    for segment in split_segments(command):
        why = segment_writes(segment, cwd)
        if why:
            deny(f"{why} (AGENTS.md: owner-maintained). Propose the change in your reply; the owner applies it.")
        bypass = git_bypass_denied(segment, cwd) or uv_denied(segment)
        if bypass:
            deny(f"{bypass} (AGENTS.md rules 11 and 12). The hooks and the lockfile are the gate: run it.")
        runner = r3_runner_denied(segment)
        if runner:
            deny(f"{runner} (WP-R section 3). The lane's host rebuilds; it does not dispatch.")
        cwd = advance_cwd(segment, cwd)
    budget_exit()


GENERATED = {
    ".github/copilot-instructions.md": (
        "Generated: edit AGENTS.md, then run `uv run python scripts/sync-agent-files.py`."
    ),
}
AGENT_SHADOWS = ("CLAUDE.local.md", "AGENTS.override.md", ".hermes.md", "HERMES.md")
# Agent configuration an edit tool may not write, beyond the owner-only list
# (WP-F.2 review, finding 3): Claude Code merges `.claude/settings.local.json` —
# git-ignored, so never staged, so invisible to `check_protected.sh` — into the hook
# configuration, which is exactly how a run would switch this package's denies back
# off, and `.opencode/` / `.codex/` hold the other hosts' per-project configuration.
# A path an agent can add its own rules to is a guard the agent wrote. Skill and
# instruction folders an agent is expected to maintain (`.agents/skills/`) stay out.
AGENT_CONFIG_DIRS = (".claude/settings", ".opencode/", ".codex/")
SECRET_PATTERNS = (
    (r"eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}", "a JWT"),
    (r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----", "a private key"),
    (
        r"(?i)(?:authwithtoken|getjwt|gettoken|refreshjwt|checktoken|killtoken|sps/ios|checkuservisupwd)/[0-9a-f]{40,}",
        "a Loxone auth or visualisation hash",
    ),
    (
        r"(?i)[\"'](?:lastcode|lasttag)[\"']\s*:\s*[\"'](?![\"']|<|\*|REDACTED|redacted|x+[\"'])[^\"']+[\"']",
        "an NFC code or tag value",
    ),
)
CREDENTIAL_PATTERN = (
    r"(?i)(?:password|passwd|visu_?pass(?:word)?|token)\s*[:=]\s*[\"'][^\"'<>{}$\s]{6,}[\"']",
    "a hard-coded credential",
)


def file_url_denied(args: dict[str, object]) -> str | None:
    """Return the reason when a tool call opens a local file through a URL (finding G-8, patch 17).

    MCP tools carry their target under names the path rules never see: an inspector
    names it ``path`` (already judged), a browser-style navigator names it ``url``,
    and a ``file://`` URL is a path in disguise — the same read, spelled for a tool
    the guard did not know. Under a clean-room run no ``file://`` URL opens at all,
    under any key: the lane reads its files through the file tools, whose paths are
    judged, never through a browser or an MCP server’s URL field.
    """
    for key in ("url", "href", "uri", "file_path", "filePath", "path", "notebook_path"):
        value = args.get(key)
        if isinstance(value, str) and LOCAL_FILE_URL.match(value):
            return f"a clean-room run opens no local file through a tool URL ({value!r}): every file: URL is denied, in every spelling"
    return None


#: A local file behind a URL: `file:`, `file:/`, `file://`, `FILE://`, and any of them
#: wrapped in a viewer prefix (`view-source:file://…`) — red-team A-10 measured that
#: patch 17 read only the exact `file://` prefix under seven known keys.
LOCAL_FILE_URL = re.compile(r"^\s*(?:view-?source\s*:\s*)*file\s*:", re.IGNORECASE)


def mcp_payload_denied(args: dict[str, object]) -> str | None:
    """Return why this MCP payload reaches something a clean-room run may not touch, or None.

    MCP tools carry their target under names no path rule knows — `target`, `source`,
    `binary_path`, a nested `options.url`, an `urls[]` array (red-team A-10). So under
    a clean-room run the payload is walked *recursively* and every string value is
    asked the same questions the file tools ask: a `file:` URL is a path in disguise
    and opens nothing; a web URL naming the reference is the reference fetched over
    the network (`mcp__brightdata__scrape_as_markdown` of its GitHub page is the read
    the shell rules refuse); a string that spells a path is judged by the clean-room
    path rules, as a *read* — an MCP inspector is a read tool whatever its name.
    """

    def walk(node: object) -> Iterator[str]:
        if isinstance(node, str):
            yield node
        elif isinstance(node, dict):
            for value in node.values():
                yield from walk(value)
        elif isinstance(node, (list, tuple)):
            for value in node:
                yield from walk(value)

    for value in walk(args):
        text = urllib.parse.unquote(value.strip())
        if not text:
            continue
        judge_token(text)
        if LOCAL_FILE_URL.match(text):
            return f"a clean-room run opens no local file through a tool URL ({value!r}): every file: URL is denied, in every spelling"
        scheme = urllib.parse.urlparse(text).scheme.lower()
        if scheme in {"http", "https"} and (
            REFERENCE_TEXT.search(squashed(clean_inputs(text)))
            or any(pattern.search(clean_inputs(text)) for pattern in LAYOUT_TEXT)
        ):
            return (
                f"the tool fetches {value!r}: a web-scrape of the reference's public page is the same "
                "read the shell rules refuse (WP-R section 3)"
            )
        if "/" in text or text.startswith("~"):
            clean_room_path(expand(text, session_cwd()), reads=True)
    return None


def mode_path() -> None:
    """Judge one file path (or search pattern) from a tool call, in the checkout that owns it."""
    args = _args(_payload())
    if clean_room_armed():
        url_deny = file_url_denied(args)
        if url_deny:
            deny(url_deny)
        # Red-team A-10: an MCP payload names its target under keys the path rules
        # never read, and it can nest. Under a clean-room run the whole payload is
        # walked — every string that parses as a URL or spells a path is judged.
        if tool_name().startswith("mcp__"):
            mcp_deny = mcp_payload_denied(args)
            if mcp_deny:
                deny(mcp_deny)
    raw = os.environ.get("GUARD_PATH") or _first(args, "file_path", "filePath", "path", "notebook_path")
    patterns = _strings(args, "pattern", "include", "glob", "query")
    if not raw and not patterns:
        raise SystemExit(0)
    reads = reading(args)
    if clean_room_armed():
        outside = cwd_outside_lane()
        if outside:
            deny(f"clean-room run: {outside} (WP-R section 3).")
    if patterns:
        search_patterns_denied(args)
    if not raw:
        if clean_room_armed() and patterns:
            # Grep with no path walks the directory the tool runs in: the same ancestor
            # rule the shell gets (finding G-1, `tool Grep {"pattern":"def "}`). A Glob
            # with no path does not: it walks the literal prefix of its own pattern,
            # resolved against the session root the way the host resolves it (WP-H.4,
            # finding A-15: {"pattern":"docs/spec/**/*.md"} was denied from a lane that
            # holds nothing to leak). A pattern with no literal prefix (`**/x`) does
            # start at the tool's directory and keeps the walk rule, and every walk
            # answer comes from the same directory_search_denied the shell gets.
            if tool_name().startswith("glob"):
                for pattern in patterns:
                    for base in glob_pattern_bases(pattern):
                        deny_or_pass(directory_search_denied(base))
            else:
                deny_or_pass(directory_search_denied(session_cwd()))
        budget_exit()  # that walk is what was expensive: do not answer "allow" late (G-10)

    target = resolved_target(raw)
    if allowed_input(target):
        if reads:
            raise SystemExit(0)  # WP-R 3's clean inputs are readable from anywhere
        deny(f"{target} is a WP-R section 3 input (Loxone document or RE note): read it, do not write to it.")
    if target.name.startswith(".env") or "/.lox/" in f"/{target.as_posix()}/":
        deny("Credential files are off limits.")
    if clean_room_armed():
        clean_room_path(target, reads=reads)
    if reads:
        budget_exit()  # a read is judged by what it points at, not by who owns the file
    edit_rules(inside_repository(target), target)
    budget_exit()


def glob_pattern_bases(raw: str) -> list[Path]:
    """The directory a pathless Glob starts walking, plus its case-folded spellings.

    ``docs/spec/**/*.md`` starts at ``docs/spec``, not at the tool's whole cwd; a
    pattern whose first component is already a glob (``**/*.py``) starts at the
    session root, which is where the walk rule belongs. A case-insensitive volume
    may open a differently spelled prefix, so existing same-name-different-case
    siblings of the walked prefix join the set — the question ``case_blind`` asks
    for shell tokens (finding A-15).
    """
    parts = Path(pattern_root(raw, session_root())).parts
    keep: list[str] = []
    for part in parts:
        if is_glob(part):
            break
        keep.append(part)
    base = Path(*keep) if keep else session_root()
    return [base, *fold_siblings(base)]


def fold_siblings(path: Path) -> list[Path]:
    """Existing directory entries of ``path.parent`` whose name folds to ``path.name``."""
    parent = path.parent
    try:
        names = [entry.name for entry in parent.iterdir()]
    except OSError:
        return []
    folded = fold(path)
    return [parent / name for name in names if name != path.name and fold(parent / name) == folded]


def deny_or_pass(reason: str | None) -> None:
    """Deny with the clean-room wording, or return."""
    if reason:
        deny(f"clean-room run: {reason} (WP-R section 3). Search docs/spec/ or your own rebuilt files instead.")


def resolved_target(raw: str) -> Path:
    """Resolve a tool path to an absolute path, relative to the session root as the host sends it.

    The same expansion a shell token gets (``~``, ``$HOME``, ``%``-escapes): a Grep tool
    call on ``$HOME/github`` names the directory the reference sits next to, and a rule
    that only understood ``/Users/…`` read it as a directory that does not exist
    (finding G-7).
    """
    return expand(raw, session_root())


def inside_repository(target: Path) -> str:
    """Return ``target`` relative to the checkout that owns it, or deny: it is not this repository's.

    An edit only. A read is judged by the rules above (WP-R 3's paths, credentials)
    and stays allowed for a scratch file in /tmp, which is where a lane puts the
    output of the gate it just ran; the clean inputs are outside the repository on
    purpose and are answered before this test.
    """
    if allowed_input(target):
        deny(f"{target} is a WP-R section 3 input (Loxone document or RE note): read it, do not write to it.")
    root = session_root()
    own = worktree_root(target)
    if own is None or not same_repository(target, root):
        deny(f"{target} is outside the repository; agents edit only inside this repository's checkouts.")
    return target.relative_to(own).as_posix()


def edit_rules(rel: str, target: Path) -> None:
    """Apply the rules that hold only when the tool rewrites the file instead of looking at it."""
    name = Path(rel).name
    always = never_writable(target)
    if always:
        deny(f"{always} (WP-G.3, finding G-6).")
    if name in AGENT_SHADOWS:
        deny(f"{name} would shadow AGENTS.md for some tools; personal notes belong in your user-level config.")
    if rel in GENERATED:
        deny(GENERATED[rel])
    if name == "CLAUDE.md":
        deny("CLAUDE.md is exactly '@AGENTS.md'. Put rules in AGENTS.md.")
    agent_config(rel)
    owner_only(rel, target)
    recorded(rel, target)
    changelog(rel, target)
    secrets(rel, os.environ.get("GUARD_CONTENT", ""))


def clean_room_path(target: Path, *, reads: bool) -> None:
    """Apply the WP-R 3 path rules to one target: reference, derived tree, then the lane's list."""
    why = tainted_path(target) or derived_path(target)
    if why:
        deny(f"clean-room run: {why} (WP-R section 3). Read docs/spec/ instead.")
    root = worktree_root(target) or target.parent
    tampered = marker_integrity(root)
    if tampered and reads and under_derived_tree(target):
        # Fail closed (finding G-3): the file that names the derived bodies is gone or
        # edited, so nothing under src/ or tests/ can be told apart any more.
        deny(f"clean-room run: {tampered} (finding G-3): every read under src/ and tests/ is denied.")
    if target.is_dir():
        # A Grep/Glob call names a *directory*; what matters is what it walks over.
        deny_or_pass(directory_search_denied(target))
    if not reads:
        return
    if forbidden_working_copy(target, root):
        deny(
            f"clean-room run: {target} is listed in {FORBIDDEN_FILE}, the body this lane rebuilds "
            "(WP-R section 3). The interface is in .r3-stubs/, the behaviour in docs/spec/."
        )


def search_patterns_denied(args: dict[str, object]) -> None:
    """Refuse a search whose pattern names the reference: `glob **/pyloxone_api/**` is a read.

    A *search word* is not a *path pattern* (WP-H.4, finding A-15, the tool-side half of
    G-16): ``Grep {"pattern":"PyLoxone","path":"docs/spec"}`` looks the old project's name
    up in the lane's own readable files — the honest audit WP-R 4 asks for — while
    ``Glob {"pattern":"**/pyloxone_api/**"}`` walks the reference's package layout. The
    ``pattern`` of a grep-shaped tool is a word; the ``pattern`` of a glob-shaped tool is
    a path pattern; ``include``/``glob`` are filename patterns whatever the tool. Words
    are still judged by the layout names (``legacy``, ``custom_components/loxone``, the
    three RE notes), which are never search words in this repository; an unknown tool
    keeps the conservative location rule for its pattern.
    """
    if not clean_room_armed():
        return
    tool = tool_name()
    words = _strings(args, "pattern", "query") if tool.startswith("grep") else []
    locations = _strings(args, "include", "glob")
    if not tool.startswith("grep"):
        locations += _strings(args, "pattern")

    def judged(pattern: str, rules: tuple[re.Pattern[str], ...]) -> None:
        if any(rule.search(squashed(clean_inputs(urllib.parse.unquote(pattern)))) for rule in rules):
            deny(
                "clean-room run: the search pattern names the reference implementation or the "
                "imported history (WP-R section 3)."
            )

    for pattern in words:
        judged(pattern, LAYOUT_TEXT)
    for pattern in locations:
        judged(pattern, TAINTED_TEXT)


def agent_config(rel: str) -> None:
    """Deny an edit to agent configuration, tracked or ignored.

    The owner-only list is judged against the index, so it cannot reach a file git
    never sees: `.claude/settings.local.json` is git-ignored, and Claude Code merges
    it into the hook configuration. Deny by path, whatever the index says. Reads
    stay allowed — a guard must be able to read its own source.
    """
    if rel.startswith(AGENT_CONFIG_DIRS):
        deny(
            f"{rel} is agent configuration: an agent does not write its own rules, and the git-ignored "
            "member (.claude/settings.local.json) is merged into the hook configuration without ever "
            "reaching the staged-tree hook."
        )


def owner_only(rel: str, target: Path) -> None:
    """Refuse an edit to a path on the shared owner-only list that already exists.

    Creating one for the first time is still allowed (repository bootstrap);
    `check_protected.sh` applies the same list to the staged tree, so the hook is the
    binding gate and this is the early, friendlier no.
    """
    entry = protected_entry(rel, exists=target.exists())
    if entry:
        deny(f"{rel} is owner-maintained ({entry}). Propose the change in your reply; the owner applies it.")


def recorded(rel: str, target: Path) -> None:
    """Refuse an edit to a recorded capture, which is immutable evidence."""
    if rel.startswith("tests/fixtures/recorded/") and target.exists():
        deny("Recorded captures are immutable evidence. Add a new capture folder instead of editing this one.")


def changelog(rel: str, target: Path) -> None:
    """Refuse a rewrite of a released CHANGELOG section: only ``## Unreleased`` may change."""
    if rel != "CHANGELOG.md" or not target.exists():
        return
    text = target.read_text(encoding="utf-8")
    match = re.search(r"^## \[?\d", text, flags=re.MULTILINE)
    if not match:
        return
    released = text[match.start() :]
    old = os.environ.get("GUARD_OLD", "")
    content = os.environ.get("GUARD_CONTENT", "")
    if old and old in released and old not in text[: match.start()]:
        deny("Released CHANGELOG sections are history. Add your entry under '## Unreleased'.")
    if content and not old and released not in content:
        deny("This rewrite changes released CHANGELOG sections. Only '## Unreleased' may change.")


def secrets(rel: str, content: str) -> None:
    """Refuse new content that looks like a secret, whatever it is labelled as.

    The test tree skips the generic credential pattern only: fake passwords and
    token values are what the auth tests are made of, and gitleaks screens them
    anyway (AGENTS.md rule 2 still applies to a real one).
    """
    if not content:
        return
    patterns = list(SECRET_PATTERNS)
    if not rel.startswith("tests/"):
        patterns.append(CREDENTIAL_PATTERN)
    for pattern, what in patterns:
        if re.search(pattern, content):
            deny(
                f"The new content holds what looks like {what}. Redact it (skill untrusted-input) or use a placeholder."
            )


# --------------------------------------------------------------------------
# mode: a shell command under CLEAN_ROOM=1
# --------------------------------------------------------------------------


#: Environment names that redirect git itself; under a clean-room run a lane may not
#: point git at another repository through the environment (red-team A-9: an unjudged
#: `GIT_DIR=… git …` prefix). GIT_PAGER and friends stay allowed — they change output,
#: not which repository is read.
GIT_REDIRECT_ENV = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_NAMESPACE",
    "GIT_CONFIG",
    "GIT_CONFIG_GLOBAL",
    "GIT_CONFIG_SYSTEM",
    "GIT_SPARSE_CHECKOUT",
)
#: Programs that, given no script file, read their *program* from stdin — which in a
#: lane means from a pipe or here-string (red-team A-9: `echo 'cat …' | sh`,
#: `sh <<< '…'`, `python3 -`, `python3 /dev/stdin`, `env -S "cat …"`).
STDIN_SHELLS = ("sh", "bash", "zsh", "dash", "ksh", "csh", "tcsh", "fish")
STDIN_CODE = ("python", "python3", "python2", "pypy3", "node", "nodejs", "ruby", "perl")
#: Words the shell consumes as redirection to/from a here-document, never as a file name.
HEREDOC_MARKERS = ("<<", "<<-", "<<<", "<<=", "<")
#: Flags that make a bare interpreter inert: it answers about itself, it reads no program.
INTERPRETER_INERT_FLAGS = frozenset(("-m", "--version", "-V", "-h", "--help", "-c", "-e", "--eval", "--print"))


def segment_runtime_names(segment: str, cwd: Path) -> str | None:
    """Return why this segment names something the guard cannot resolve, or None.

    Every clean-room path rule judges a *spelling*. A name built at run time —
    `cat ${D}Loxone/README.md`, `a=Py; b=Loxone; cat ~/github/$a$b/README.md`,
    `cat $'\\x50yLoxone'/README.md` — is a path the rules never see (red-team A-9,
    the G-7 class). The runbook already requires a lane to spell its paths out
    (RUN-R.3: no `$(…)`, the allow-listed git shapes); under a clean-room run an
    unresolved expansion in a path or a program position is therefore refused, not
    guessed at. `$HOME`, `$TMPDIR`, `$TMP` and `$PWD` are resolved first, because
    those are the spellings the guard can judge exactly (WP-G.3, WP-R 3's scratch).
    """
    # ANSI-C quoting assembles a name byte by byte (`$'\x50yLoxone'` is `PyLoxone`
    # to the shell, `$\x50yLoxone` to every token rule after quote removal), so it
    # is caught on the raw text before shlex has eaten the quoting (finding A-9).
    if re.search(r"\$'[^']*'\s*/", segment):
        return (
            "`$'…'/…` builds a path byte by byte: the name exists only after the shell has expanded "
            "it, so no clean-room rule would ever see it (finding A-9)"
        )
    words = tokens(segment)
    index = 0
    while index < len(words) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[index]):
        index += 1
    if index < len(words):
        program = words[index]
        if UNEXPANDED.search(program) or program.startswith("$'"):
            return (
                f"`{program}` runs a program named by an expansion the guard cannot resolve "
                "(`G=git; $G push` is the simplest shape): under a clean-room run the program "
                "and its paths must be spelled out"
            )
    base = segment_cwd(segment, cwd)
    arguments = words[index + 1 :] + (words[:index] if index else [])
    for word in arguments:
        if word.startswith("-") and not any(word.startswith(f"{flag}=") for flag in GIT_GLOBAL_VALUE):
            continue
        spelling = word.rpartition("=")[2] or word
        if spelling.startswith(("/", "~", "./", "../")) or "/" in spelling:
            if "$'" in spelling or UNEXPANDED.search(expand(spelling, base).as_posix()):
                return (
                    f"`{word}` names a path through an expansion the guard cannot resolve: a run-time "
                    "name can open any file, so the clean-room rules would never see it (finding A-9)"
                )
    return None


def segment_git_env(segment: str, _cwd: Path) -> str | None:
    """Return why this segment redirects git through the environment, or None (red-team A-9)."""
    for word in tokens(segment):
        name, sep, value = word.partition("=")
        if sep and name in GIT_REDIRECT_ENV and not (name.startswith("GIT_CONFIG") and not value):
            return (
                f"{name}=… points git at another repository or index by environment: a lane reads its own "
                "checkout, and `GIT_DIR=…/PyLoxone/.git git log` is the reference, spelled where no path "
                "rule looks (finding A-9)"
            )
    return None


def segment_stdin_program(segment: str, _cwd: Path) -> str | None:
    """Return why this segment runs a program that arrives over stdin, or None (red-team A-9)."""
    words = tokens(segment)
    index = 0
    while index < len(words) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[index]):
        index += 1
    if index >= len(words):
        return None
    verb = Path(words[index]).name
    rest = words[index + 1 :]
    if verb == "env" and rest and rest[0] == "-S":
        return (
            "env -S runs its argument as a command line assembled at run time: the guard never "
            "judges what it builds (finding A-9)"
        )
    # A lone `-` is "standard input", not a flag, and a here-document marker feeds the
    # program through the shell — neither is a script file (red-team A-9).
    flags = [word for word in rest if word.startswith("-") and word != "-"]
    operands = [word for word in rest if word == "-" or (not word.startswith("-") and word not in HEREDOC_MARKERS)]
    here_doc = any(word in HEREDOC_MARKERS for word in rest)
    stdin_operand = "-" in operands or "/dev/stdin" in operands
    if verb in STDIN_SHELLS:
        if "-s" in flags or here_doc or stdin_operand or not operands:
            return (
                f"{verb} with no script file reads its program from stdin — a pipe, a here-string or "
                "`-s` (`echo 'cat …' | sh`, `sh <<< '…'`): under a clean-room run the program is a "
                "file the guard can open (finding A-9)"
            )
    if verb in STDIN_CODE:
        if stdin_operand:
            return (
                f"{verb} reads its program from stdin (`python3 - <<< …`, `python3 /dev/stdin`): "
                "under a clean-room run a program must be a file the guard can judge (finding A-9)"
            )
        if not operands and not here_doc and not (set(flags) & INTERPRETER_INERT_FLAGS):
            return (
                f"bare {verb} waits on stdin for a program: a pipe or here-string can feed it any read "
                "the guard never sees (finding A-9)"
            )
    return None


def segment_blocked(segment: str, cwd: Path) -> str | None:
    """Return the first reason this command segment is denied under ``CLEAN_ROOM=1``, or None."""
    checks = (
        segment_runtime_names,
        segment_git_env,
        segment_stdin_program,
        segment_oneliner,
        segment_tainted,
        segment_derived,
        segment_forbidden,
        segment_history,
        segment_package,
        segment_hardlink,
    )
    for check in checks:
        why = check(segment, cwd)
        if why:
            return why
    return None


def mode_clean_room() -> None:
    """Deny a shell command that reaches what a clean-room run may not read, segment by segment."""
    if not clean_room_armed():
        raise SystemExit(0)  # the rules are inert unless a lane's dispatch armed them (WP-R section 3)
    command = os.environ.get("GUARD_COMMAND", "")
    if not command:
        raise SystemExit(0)
    outside = cwd_outside_lane()
    if outside:
        deny(
            f"Clean-room run: {outside} (WP-R section 3). The tool's workdir is where a relative path "
            "lands, so running outside the lane is reading outside the lane."
        )
    cwd = session_cwd()
    for segment in split_segments(command):
        why = segment_blocked(segment, cwd)
        if why:
            deny(
                f"Clean-room run: {why} (WP-R section 3). "
                "Read docs/spec/ instead; report BLOCKED if the spec is missing."
            )
        over = budget_reason()
        if over:
            deny(over)
        cwd = advance_cwd(segment, cwd)
    budget_exit()


#: git subcommands that put refs somewhere else or move them, the spellings patch
#: 19 left at exit 0 (red-team A-12: `git send-pack origin HEAD:main`,
#: `git push-to-checkout`, `git subtree push`, `git update-ref refs/tags/v1 HEAD`).
GIT_PUBLISH_VERBS = ("push", "send-pack", "push-to", "push-to-checkout")
#: A plumbing `update-ref` into one of these namespaces is a push or a tag by another
#: door: refs/heads is the branch a later fetch serves, refs/tags is the release act
#: AGENTS.md reserves, refs/remotes is the remote's copy git thinks it has.
GIT_REF_NAMESPACES = ("refs/tags/", "refs/heads/", "refs/remotes/")
#: `gh api` writes with a method or without one: `-f`/`-F`/`--input` imply POST.
GH_WRITE_METHODS = ("POST", "PATCH", "PUT", "DELETE")
GH_API_BODY_FLAGS = ("-f", "-F", "--field", "--raw-field", "--input")
GH_WRITE_VERBS = {
    "pr": ("create", "merge", "comment", "review", "close", "reopen", "edit", "ready"),
    "issue": ("create", "comment", "close", "reopen", "edit", "transfer"),
    "repo": ("create", "delete", "edit", "rename", "fork"),
    "gist": ("create",),
}
#: The publishing programs, as program + first verb (red-team A-12 wanted one publish
#: rule over argv; guard_bash.sh keeps its regexes as the second, older layer).
PUBLISH_PROGRAMS = {
    "twine": ("upload", "register"),
    "flit": ("publish", "upload"),
    "uv": ("publish",),
    "poetry": ("publish",),
    "hatch": ("publish",),
    "pdm": ("publish",),
}
#: Environment assignments that set a variable by a name built at run time hide the
#: pre-commit skip (`X=SK; export ${X}IP=protected-files`, red-team A-12): the words
#: `export`/`declare`/… and a leading `NAME=` are the switch positions.
SWITCH_INTROS = ("export", "declare", "typeset", "local", "env")
SWITCH_NAME = re.compile(r"(\$\{[^}]*\}?[A-Za-z0-9_]*|\$[A-Za-z_][A-Za-z0-9_]*)(\.\.|\{\})?[A-Za-z0-9_]*")


def gh_api_denied(args: list[str]) -> str | None:
    """Return why this `gh api` argv writes: an explicit method or fields implying POST."""
    method = ""
    for index, word in enumerate(args):
        if word in ("-X", "--method") and index + 1 < len(args):
            method = args[index + 1].upper()
        elif word.startswith("--method="):
            method = word.partition("=")[2].upper()
        elif word.startswith("-X") and len(word) > 2:
            method = word[2:].upper()
    if method in GH_WRITE_METHODS:
        return f"gh api --method={method} writes to GitHub: opening, commenting on or closing issues and PRs is human-only (AI policy)"
    for word in args:
        if word in GH_API_BODY_FLAGS or word.startswith("--field=") or word.startswith("--input"):
            return (
                f"gh api {word} … sends a body, which makes it a POST whatever the method says: "
                "write calls to the GitHub API are human-only (red-team A-12)"
            )
    return None


def expansion_switch_denied(segment: str) -> str | None:
    """Return why this segment sets an environment variable under a name the guard cannot read.

    The pre-commit skip and the owner switches are denied by *name*, so the denial only
    holds while the name is a word the guard can see. `X=SK; export ${X}IP=…` never
    spells `SKIP` anywhere, and prek honours the variable it builds (red-team A-12). An
    assignment whose **name** carries an expansion is a switch that cannot be screened,
    so it is refused outright; a literal name carrying an expanded *value* is ordinary
    shell (`TMP="$TMPDIR/x"`) and stays allowed.
    """
    words = tokens(segment)
    for index, word in enumerate(words):
        name, sep, _value = word.partition("=")
        if not sep or "$" not in name:
            continue
        if not SWITCH_NAME.fullmatch(name):
            continue  # an odd shape is not an assignment this rule claims to understand
        if index == 0 or (index > 0 and words[index - 1] in SWITCH_INTROS):
            return (
                f"`{word}` sets an environment variable by a name built at run time: a bypass switch "
                "(SKIP, PREK_SKIP, the owner switches) hidden in an expansion cannot be screened (finding A-12)"
            )
    return None


def publish_verbs_denied(name: str, args: list[str]) -> str | None:
    """Return why this `gh`/publisher argv posts or publishes; git is judged by its own parser."""
    if name == "xargs" and any(Path(word).name in ("git", "gh") for word in args if not word.startswith("-")):
        return (
            "xargs feeds git/gh a command line assembled at run time (`echo push | xargs git`): "
            "the subcommand never appears in argv, so neither a publish rule nor a human can screen it (A-12)"
        )
    if name == "gh":
        operands = [word for word in args if not word.startswith("-")]
        topic = operands[0] if operands else ""
        rest = operands[1:] if operands else []
        if topic == "release":
            return "Releases are human-only (skill release prepares, a human publishes)."
        if topic in GH_WRITE_VERBS and rest and rest[0] in GH_WRITE_VERBS[topic]:
            return f"gh {topic} {rest[0]} posts to GitHub — opening, commenting on or closing issues and PRs is human-only (AI policy)."
        if topic == "api":
            return gh_api_denied(args)
        return None
    if name in PUBLISH_PROGRAMS:
        verb = next((word for word in args if not word.startswith("-")), "")
        if verb in PUBLISH_PROGRAMS[name]:
            return f"{name} {verb} publishes packages — that is human-only (trusted publishing from CI)."
    return None


#: `git tag` argv that only lists (finding J-8): `git tag` alone lists, and the
#: old tag rule allowed exactly `-l`/`--list`/`-n` up front, patterns included.
def tag_only_lists(args: list[str]) -> bool:
    """True when `git tag <args>` lists tags and creates, moves or deletes nothing."""
    if not args:
        return True
    first = args[0]
    return first in {"-l", "--list"} or re.fullmatch(r"-n\d*", first) is not None


def mode_publish() -> None:
    """Deny a shell command that pushes, or creates, moves or deletes a tag (finding J-8, the I-15 spellings).

    A push is human-only (AGENTS.md rule 10) and tags are made by a human
    (skill release prepares, a human tags) - in *every* spelling. The regexes
    this replaces knew four global options each, so `git -P push`,
    `git --no-pager push` and `git -C . tag v1` walked past them. This mode
    asks the same `git_command` the path rules ask: it recognises the full
    path, `command `, `env `, an escaped `git` and a VAR=value prefix, splits
    the command into segments, and skips any run of git global options before
    the subcommand - one parser for "which git command is this", here and in
    the read and write rules. Listing tags stays allowed: `git tag`, `-l`,
    `--list`, `-n`.
    """
    command = os.environ.get("GUARD_COMMAND", "")
    if not command:
        raise SystemExit(0)
    cwd = session_cwd()
    for segment in split_segments(command):
        switch = expansion_switch_denied(segment)
        if switch:
            deny(switch + " (AGENTS.md rules 11 and 12). The hooks are the gate: run them.")
        git = git_command(segment, cwd)
        if git is not None:
            _, subcommand, args = git
            if subcommand in GIT_PUBLISH_VERBS:
                deny(
                    f"git {subcommand} publishes to another repository — human-only (AGENTS.md rule 10). Leave the branch ready and tell the user."
                )
            if subcommand == "subtree" and "push" in args:
                deny("git subtree push publishes another repository's history — human-only (AGENTS.md rule 10).")
            if subcommand == "update-ref" and any(word.startswith(GIT_REF_NAMESPACES) for word in args):
                deny(
                    "git update-ref moves a ref under refs/tags/, refs/heads/ or refs/remotes/ directly: "
                    "a push or a tag by plumbing's back door (red-team A-12). Tagging and pushing are human-only."
                )
            if subcommand == "tag" and not tag_only_lists(args):
                deny("Creating or moving tags is human-only (skill release prepares, a human tags).")
        else:
            words = tokens(segment)
            index = 0
            while index < len(words) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[index]):
                index += 1  # a leading VAR=value prefix is not the program
            if index < len(words):
                program = Path(words[index].lstrip("\\"))
                name = program.name
                if name == "env":  # `env gh api …`: the real program is behind env's flags
                    tail = words[index + 1 :]
                    index = next((i for i, w in enumerate(tail) if not w.startswith("-") and "=" not in w), -1)
                    name = Path(tail[index]).name if index >= 0 else ""
                    args = tail[index + 1 :] if index >= 0 else []
                else:
                    args = words[index + 1 :]
                why = publish_verbs_denied(name, args) if name else None
                if why:
                    deny(why + " (AGENTS.md rule 10).")
        cwd = advance_cwd(segment, cwd)
    budget_exit()


MODES = {"path": mode_path, "clean-room": mode_clean_room, "writes": mode_writes, "publish": mode_publish}


def main(argv: list[str]) -> int:
    """Run one mode; the mode itself allows (exit 0) or denies (exit 2).

    An unexpected exception used to reach the adapter as exit code 1, which every host
    reads as "no verdict" and answers *allow*: a guard that crashes on
    `git reset --hard HEAD~3` lets `git reset --hard HEAD~3` through (found while writing
    the WP-G.3 rules, and it is the same fail-open shape WP-G.2's finding G-10 is about).
    A guard that cannot answer denies, and says what broke, so it is noticed and fixed.
    """
    mode = argv[1] if len(argv) > 1 else ""
    runner = MODES.get(mode)
    if runner is None:
        sys.stderr.write("_policy.py: unknown mode, allowing\n")
        return 0
    try:
        runner()
    except SystemExit:
        raise
    except Exception as error:  # noqa: BLE001 - fail closed: a guard that broke is not a pass
        deny(f"guard error in mode {mode}: {type(error).__name__}: {error}; the guard fails closed (WP-G.3)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
