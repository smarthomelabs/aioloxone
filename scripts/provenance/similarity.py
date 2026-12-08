#!/usr/bin/env python3
r"""Provenance gate: winnowing similarity scan of our sources against a reference corpus.

WP-R §4 (``docs/rework/prompts/WP-R-clean-room-rewrite.md``) needs repeatable
proof that no file in ``src/`` or ``tests/`` is derived from another project's
source. This script is that proof: it fingerprints every target file and
reports how many of those fingerprints also exist in a reference corpus built
from git refs.

Method (winnowing, Schleimer et al. 2003, the MOSS family of detectors):

1. Tokenise with :mod:`tokenize` and drop the tokens that carry no logic:
   comments, docstrings and the layout tokens ``ENCODING``, ``NL``,
   ``NEWLINE``, ``INDENT``, ``DEDENT``, ``ERRORTOKEN``.
2. Two passes over the same token list. *exact* fingerprints the tokens as
   written with ``k = 20``. *shape* normalises first — every non-keyword name
   becomes ``N``, every string ``S``, every number ``#`` — and fingerprints with
   ``k = 30``, so a renamed copy still matches while an independently written
   implementation of the same behaviour does not.
3. Each window of ``k`` consecutive tokens is hashed (BLAKE2b, 8 bytes) to one
   fingerprint.
4. Winnowing keeps a subset: the smallest fingerprint in every window of
   ``WINDOW`` fingerprints (rightmost on a tie), emitted whenever it changes.
   That is what makes the scan survive inserted or deleted lines.
5. Per target file: the share of its winnowed fingerprints found in the corpus,
   and the source lines that produced the hits.

The threshold is 0 % exact and at most ``SHARE_MAX[shape]`` (1 %) shape per
file, measured after the allow-list in ``scripts/provenance/allowlist.toml``
has masked the generic sequences it names (import blocks, ``__all__`` lists,
dataclass boilerplate). Each entry is a token sequence plus its fingerprint and
a reason, so a reviewer can read what is being excused; the fingerprint is
re-computed on load and a mismatch, or a snippet too short to be specific, is a
configuration error rather than a silent widening of the gate.

The reference corpus is extracted at run time from git refs with ``git ls-tree``
and ``git show`` and cached as *fingerprint sets only* — never source — under
the user cache directory, so nothing of the corpus lands in the repository.
Pass one ``--ref`` per corpus::

    uv run python scripts/provenance/similarity.py \\
        --ref reference=$HOME/github/PyLoxone@d266d8e:custom_components/loxone \\
        --ref imported-history=$PWD@main:legacy \\
        src tests

Extraction is read-only over the given repositories: the script never writes to
them and never talks to a remote.

``--clean-baseline REV`` (the pre-rewrite scan) judges a file that ``REV``'s
own ``docs/provenance/AUDIT.md`` classes *Clean* only on what changed since
``REV``: a winnowed window counts only when it touches a line added or edited
since the file's ``REV`` version, and a window that version itself produces (in
the same pass) is inherited, not a hit. A Clean file compared with its own
pre-rewrite copy is otherwise a match by construction; anything a lane adds —
pasted from any other pre-rewrite file — is still judged in full. The Clean
files of ``REV`` also leave a corpus read at ``REV`` (they are copy input), so
only the derived pre-rewrite files are evidence.

Exit codes: ``0`` clean (or with ``--report-only``), ``1`` a file is over
threshold, ``2`` a usage or configuration error (bad ref, unreadable corpus,
bad allow-list).
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from hashlib import blake2b
from keyword import kwlist
from pathlib import Path
from tokenize import (
    COMMENT,
    DEDENT,
    ENCODING,
    ENDMARKER,
    ERRORTOKEN,
    FSTRING_END,
    FSTRING_MIDDLE,
    FSTRING_START,
    INDENT,
    NAME,
    NEWLINE,
    NL,
    NUMBER,
    STRING,
    TokenError,
    TokenInfo,
    generate_tokens,
)
from tomllib import TOMLDecodeError
from tomllib import loads as toml_loads
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Sequence

MODULE = "similarity"

#: Inherited git context that must not leak into ``-C <repo>`` calls: a
#: pre-commit hook runs the gate with ``GIT_DIR`` set, and the reference
#: repositories are throw-away clones elsewhere (WP-F.8 review round 1).
_GIT_CONTEXT = re.compile(r"^GIT_(DIR|WORK_TREE|INDEX_FILE|OBJECT_DIRECTORY|NAMESPACE|PREFIX)$")
EXACT = "exact"
SHAPE = "shape"
PASSES: tuple[str, ...] = (EXACT, SHAPE)

#: Token-window length per pass (WP-R §4: exact k = 20, shape k = 30).
GRAM_LENGTH = {EXACT: 20, SHAPE: 30}
#: Winnowing window, in fingerprints.
WINDOW = 8
#: Per-file thresholds, as a share of the file's winnowed fingerprints.
SHARE_MAX = {EXACT: 0.0, SHAPE: 0.01}
#: Shortest allow-listed sequence, in tokens: below this it excuses too much.
MIN_SNIPPET_TOKENS = 8

#: Bumped whenever fingerprinting changes, so a stale cache is never reused.
ALGORITHM_VERSION = "1"
CACHE_ENV = "AILOXONE_PROVENANCE_CACHE"
CACHE_ROOT_NAME = "aioloxone-provenance"
DEFAULT_ALLOWLIST = Path(__file__).with_name("allowlist.toml")
SKIP_DIRS = frozenset(
    {".git", ".venv", "venv", "node_modules", ".mypy_cache", ".ruff_cache", ".pytest_cache", "__pycache__"}
)
#: Layout carries no logic and comments are not code, so neither is fingerprinted.
DROP_TOKENS = frozenset({COMMENT, NL, NEWLINE, INDENT, DEDENT, ENCODING, ERRORTOKEN, ENDMARKER})
STRING_TOKENS = frozenset({STRING, FSTRING_START, FSTRING_MIDDLE, FSTRING_END})
#: Reference files named in one report row before the count takes over.
MAX_SOURCES_SHOWN = 3
#: Normalised stand-ins for the shape pass.
SHAPE_NAME = "N"
SHAPE_STRING = "S"
SHAPE_NUMBER = "#"
LABEL_CHARS = frozenset("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_")


class ScanError(ValueError):
    """A reference, cache, allow-list or target file could not be processed."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Token:
    """One significant token: its text for the pass, its start position.

    ``pos`` is the ``(line, column)`` the token starts at, in the same units
    :mod:`ast` reports. The interface mask of ``--mask-interface`` locates
    declarations with the AST and maps them back onto the token list, so the two
    views of the source have to speak the same coordinates.
    """

    text: str
    line: int
    pos: tuple[int, int] = (0, 0)


# --------------------------------------------------------------------------- #
# tokenising
# --------------------------------------------------------------------------- #


def docstring_positions(source: str) -> set[tuple[int, int]]:
    """Return the ``(line, column)`` start of every docstring in *source*.

    A docstring is the first statement of a module, class or function when that
    statement is a bare string expression (PEP 257). The positions are matched
    against token starts, which is exact for the multi-line strings docstrings
    usually are.
    """
    tree = ast.parse(source)
    found: set[tuple[int, int]] = set()

    def add(node: ast.AST) -> None:
        body = getattr(node, "body", None)
        if not isinstance(body, list) or not body:
            return
        first = body[0]
        value = first.value if isinstance(first, ast.Expr) else None
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            found.add((value.lineno, value.col_offset))

    add(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef):
            add(node)
    return found


def tokenise(source: str, pass_name: str) -> list[Token]:
    """Return the significant tokens of *source* for one pass.

    Comments, docstrings and layout tokens are dropped. In the shape pass every
    non-keyword name becomes ``N``, every string (f-string parts included)
    ``S`` and every number ``#``.

    Raises :class:`ScanError` when the source does not tokenise or parse.
    """
    try:
        raw = list(generate_tokens(_readline(source)))
        docstrings = docstring_positions(source)
    except (TokenError, SyntaxError, ValueError) as exc:
        message = f"cannot tokenise source: {exc}"
        raise ScanError(message) from exc

    tokens: list[Token] = []
    for info in raw:
        if info.type in DROP_TOKENS:
            continue
        if info.type in STRING_TOKENS and info.start in docstrings:
            continue
        tokens.append(Token(text=_token_text(info, pass_name=pass_name), line=info.start[0], pos=info.start))
    return tokens


def _readline(source: str) -> Callable[[], str]:
    """Wrap *source* in the readline callable :func:`generate_tokens` expects."""
    lines = source.splitlines(keepends=True)

    def next_line() -> str:
        return lines.pop(0) if lines else ""

    return next_line


def _token_text(info: TokenInfo, *, pass_name: str) -> str:
    """Return the text one token contributes to one pass."""
    if pass_name == SHAPE:
        if info.type in STRING_TOKENS:
            return SHAPE_STRING
        if info.type == NUMBER:
            return SHAPE_NUMBER
        if info.type == NAME:
            return info.string if info.string in kwlist else SHAPE_NAME
    return info.string


# --------------------------------------------------------------------------- #
# fingerprinting and winnowing
# --------------------------------------------------------------------------- #


def fingerprint(texts: Sequence[str]) -> int:
    """Return the 64-bit fingerprint of one token window.

    BLAKE2b over the token texts joined by a separator that cannot occur inside
    a token, so the value is stable across runs, machines and Python versions —
    unlike :func:`hash`, which is salted per process.
    """
    return int.from_bytes(blake2b("\x1f".join(texts).encode(), digest_size=8).digest(), "big")


@dataclass(frozen=True, slots=True, kw_only=True)
class Gram:
    """A fingerprint plus the token indices and source lines it covers."""

    fp: int
    start: int
    end: int
    first_line: int
    last_line: int


def grams_for(tokens: Sequence[Token], *, pass_name: str) -> list[Gram]:
    """Return every ``k``-token fingerprint of *tokens*, in source order."""
    size = GRAM_LENGTH[pass_name]
    if len(tokens) < size:
        return []
    grams: list[Gram] = []
    for index in range(len(tokens) - size + 1):
        window = tokens[index : index + size]
        grams.append(
            Gram(
                fp=fingerprint([token.text for token in window]),
                start=index,
                end=index + size - 1,
                first_line=window[0].line,
                last_line=window[-1].line,
            )
        )
    return grams


def winnow(grams: Sequence[Gram], *, window: int = WINDOW) -> list[Gram]:
    """Return the winnowing subset: each window's minimum fingerprint, on change.

    Ties go to the rightmost minimum, the variant that keeps a deletion from
    hiding an inserted match. Fewer than *window* fingerprints still yield one
    (the minimum of the whole sequence) so a short file stays scannable.
    """
    if window < 1:
        message = f"winnowing window must be at least 1, got {window}"
        raise ScanError(message)
    if not grams:
        return []
    if len(grams) <= window:
        return [_least(grams)]
    selected: list[Gram] = []
    seen: set[int] = set()
    previous: int | None = None
    for start in range(len(grams) - window + 1):
        least = _least(grams[start : start + window])
        if least.fp == previous:
            continue
        previous = least.fp
        if least.fp not in seen:
            seen.add(least.fp)
            selected.append(least)
    return selected


def _least(grams: Sequence[Gram]) -> Gram:
    """Return the rightmost smallest fingerprint of a window."""
    best = grams[0]
    for gram in grams[1:]:
        if gram.fp <= best.fp:
            best = gram
    return best


def mask_spans(tokens: Sequence[Token], sequences: Sequence[Sequence[str]]) -> list[tuple[int, int]]:
    """Return every ``(start, end)`` token range where an allow-list sequence occurs.

    Matching is on token text and exact; a repeated run is masked once per
    non-overlapping occurrence.
    """
    spans: list[tuple[int, int]] = []
    for sequence in sequences:
        size = len(sequence)
        if not size or size > len(tokens):
            continue
        index = 0
        while index + size <= len(tokens):
            if all(tokens[index + offset].text == sequence[offset] for offset in range(size)):
                spans.append((index, index + size - 1))
                index += size
            else:
                index += 1
    return sorted(spans)


# --------------------------------------------------------------------------- #
# interface mask (``--mask-interface``)
# --------------------------------------------------------------------------- #


Position = tuple[int, int]


def snapshot_names(source: str) -> frozenset[str]:
    """Return the public names a snapshot ``.pyi`` declares.

    A name counts when the snapshot binds it at module level (``def``, ``class``,
    an assignment, an annotated declaration, an import or ``__all__``) or inside
    a class body (a method or a class-level field). These are the names an R.3
    lane must keep — CG-5 — so they are the only ones the interface mask may
    ever hide.

    Raises :class:`ScanError` when the snapshot does not parse.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        message = f"cannot parse interface snapshot: {exc}"
        raise ScanError(message) from exc

    names: set[str] = set(_bound_names(tree.body))
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            names.update(member_names(node))
    return frozenset(names)


def _bound_names(body: Sequence[ast.stmt]) -> list[str]:
    """Return every name the given statements bind, ``__all__`` entries included."""
    found: list[str] = []
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            found.append(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                found.extend(name.id for name in ast.walk(target) if isinstance(name, ast.Name))
            if _is_all(node) and isinstance(node.value, (ast.List, ast.Tuple)):
                found.extend(
                    element.value
                    for element in node.value.elts
                    if isinstance(element, ast.Constant) and isinstance(element.value, str)
                )
        elif isinstance(node, ast.AnnAssign):
            found.extend(name.id for name in ast.walk(node.target) if isinstance(name, ast.Name))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            found.extend(alias.asname or alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.If):
            found.extend(_bound_names(node.body))
    return found


def _is_all(node: ast.Assign) -> bool:
    """Return True for the ``__all__ = [...]`` statement."""
    return any(isinstance(target, ast.Name) and target.id == "__all__" for target in node.targets)


def member_names(node: ast.ClassDef) -> list[str]:
    """Return the names the class body of a snapshot binds (methods and fields)."""
    return _bound_names(node.body)


def pinned_statements(source: str) -> frozenset[str]:
    """Return the canonical keys of statements a snapshot pins verbatim.

    A module-level or class-level assignment, type alias or import that a
    snapshot carries *in full* — an enum member such as ``TEXT = 0``, a type
    alias such as ``CommandHandler = Callable[...]``, an import line — is text
    CG-5 forces an R.3 lane to write character for character. It cannot be
    evidence of derivation, so the interface mask may hide it whole. What a
    snapshot reduces to ``X = ...`` is not pinned: only the name is, and the
    name rules already mask what that justifies.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        message = f"cannot parse interface snapshot: {exc}"
        raise ScanError(message) from exc
    return frozenset(
        key
        for node in _pinnable_statements(list(tree.body))
        if (text := ast.get_source_segment(source, node)) is not None
        for key in (statement_key(text),)
    )


def _pinnable_statements(body: Sequence[ast.stmt]) -> Iterator[ast.stmt]:
    """Yield the statements whose full text a snapshot can pin: never a body."""
    for node in body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if isinstance(node, ast.ClassDef):
            yield from _pinnable_statements(node.body)
        elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.TypeAlias, ast.Import, ast.ImportFrom)):
            yield node
        elif isinstance(node, ast.If):
            for block in (node.body, node.orelse):
                yield from _pinnable_statements(block)
        elif isinstance(node, (ast.Try, ast.TryStar)):
            for block in (node.body, node.orelse, node.finalbody):
                yield from _pinnable_statements(block)
            for handler in node.handlers:
                yield from _pinnable_statements(handler.body)


def statement_key(text: str) -> str:
    """Return the canonical token text of one statement, for snapshot matching.

    Quotes and layout do not count (stubgen prefers single quotes), and neither
    do comments: two statements key the same when their significant tokens are
    the same, string literals compared by value.
    """
    parts: list[str] = []
    for info in generate_tokens(_readline(text)):
        if info.type in DROP_TOKENS:
            continue
        if info.type in STRING_TOKENS:
            parts.append(_canonical_string(info.string))
            continue
        parts.append(info.string)
    return "\x1f".join(parts)


def _canonical_string(text: str) -> str:
    """Return a string token compared by value, so quote style cannot matter."""
    try:
        return repr(ast.literal_eval(text))
    except (ValueError, SyntaxError):
        return text


def _header_regions(node: ast.stmt) -> list[tuple[Position, Position]]:
    """Return the ``[start, end)`` source regions of one declaration's header.

    The header is the signature: the ``def``/``class`` keyword through the token
    before the body starts. Decorators contribute their own name but never their
    arguments, and no parameter default is included — those carry logic, and the
    mask exists to hide the interface, not a body.
    """
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        return []
    start = (node.lineno, node.col_offset)
    end = (node.body[0].lineno, node.body[0].col_offset)
    regions: list[tuple[Position, Position]] = [(start, end)]
    regions.extend(
        ((decorator.lineno, decorator.col_offset), _head_end(decorator)) for decorator in node.decorator_list
    )
    for value in _defaults(node):
        default = (
            (value.lineno, value.col_offset),
            (value.end_lineno or value.lineno, value.end_col_offset or 0),
        )
        regions = _subtract(regions, default)
    return regions


def _head_end(decorator: ast.expr) -> Position:
    """Return where a decorator stops being a name and starts being arguments."""
    if isinstance(decorator, ast.Call):
        return (decorator.func.end_lineno or decorator.lineno, decorator.func.end_col_offset or 0)
    return (decorator.end_lineno or decorator.lineno, decorator.end_col_offset or 0)


def _defaults(node: ast.stmt) -> list[ast.expr]:
    """Return every default-value expression of a function header."""
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return []
    arguments = node.args
    return [*arguments.defaults, *[value for value in arguments.kw_defaults if value is not None]]


def _subtract(
    regions: Sequence[tuple[Position, Position]], hole: tuple[Position, Position]
) -> list[tuple[Position, Position]]:
    """Return *regions* with *hole* cut out, keeping token order."""
    out: list[tuple[Position, Position]] = []
    hole_start, hole_end = hole
    for start, end in regions:
        if hole_end <= start or hole_start >= end:
            out.append((start, end))
            continue
        if start < hole_start:
            out.append((start, hole_start))
        if hole_end < end:
            out.append((hole_end, end))
    return out


def _field_region(node: ast.AnnAssign) -> tuple[Position, Position] | None:
    """Return the region of an annotated declaration, its value excluded."""
    if not isinstance(node.target, ast.Name):
        return None
    end = (node.annotation.end_lineno or node.lineno, node.annotation.end_col_offset or 0)
    return ((node.lineno, node.col_offset), end)


@dataclass(frozen=True, slots=True, kw_only=True)
class InterfaceSlice:
    """What one snapshot pins for one module: the names, and the verbatim statements."""

    names: frozenset[str]
    pinned: frozenset[str]


def interface_spans(source: str, interface: InterfaceSlice, tokens: Sequence[Token]) -> list[tuple[int, int]]:
    """Return the token spans of *source* that belong to the pinned interface.

    Masked: ``def``/``class`` headers (including the methods of a class the
    snapshot names), class-level and module-level annotated fields, ``type``
    aliases and ``__all__`` — each only when its name appears in the snapshot —
    plus, anywhere at module or class level, any assignment, alias or import
    whose full text a snapshot carries verbatim. Never masked: bodies,
    parameter defaults and decorator arguments. The spans are token-index
    ranges in the same shape the allow-list mask produces, so winnowing drops
    a window that touches one.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        message = f"cannot parse source for the interface mask: {exc}"
        raise ScanError(message) from exc

    body = list(tree.body)
    regions = _declaration_regions(body, interface.names)
    regions.extend(_whole(node) for node in _pinnable_statements(body) if _pinned(node, interface, source))
    if not regions:
        return []
    return _runs(tokens, regions)


def _pinned(node: ast.stmt, interface: InterfaceSlice, source: str) -> bool:
    """Return True when *node*'s full text is a statement the snapshot pins verbatim."""
    if not isinstance(node, (ast.Assign, ast.AnnAssign, ast.TypeAlias, ast.Import, ast.ImportFrom)):
        return False
    if not any(name in interface.names for name in _bound_names([node])):
        return False
    text = ast.get_source_segment(source, node)
    return text is not None and statement_key(text) in interface.pinned


def _declaration_regions(body: Sequence[ast.stmt], names: frozenset[str]) -> list[tuple[Position, Position]]:
    """Return the header regions of the declarations of one module or class body.

    Recurses into the body of a class the snapshot names, because a class's
    method signatures are part of the interface CG-5 keeps. A class the snapshot
    does not name is not masked at all: it is new, and its every token counts.
    """
    regions: list[tuple[Position, Position]] = []
    for node in body:
        regions.extend(_masked_declaration(node, names))
    return regions


def _masked_declaration(node: ast.stmt, names: frozenset[str]) -> list[tuple[Position, Position]]:
    """Return the masked regions contributed by one declaration, if any."""
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        if node.name not in names:
            return []
        regions = _header_regions(node)
        if isinstance(node, ast.ClassDef):
            regions.extend(_declaration_regions(node.body, names))
        return regions
    if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.target.id in names:
        region = _field_region(node)
        return [region] if region is not None else []
    if _whole_declaration(node, names):
        return [_whole(node)]
    return []


def _whole_declaration(node: ast.stmt, names: frozenset[str]) -> bool:
    """Return True when the whole statement text is interface the snapshot keeps.

    A type alias and the ``__all__`` listing are pure interface: they carry no
    behaviour, and CG-5 obliges the lane to declare the very same thing.
    """
    if isinstance(node, ast.TypeAlias):
        return isinstance(node.name, ast.Name) and node.name.id in names
    return bool(isinstance(node, ast.Assign) and _is_all(node) and "__all__" in names)


def _whole(node: ast.stmt) -> tuple[Position, Position]:
    """Return the full source region of a statement."""
    return ((node.lineno, node.col_offset), (node.end_lineno or node.lineno, node.end_col_offset or 0))


def _runs(tokens: Sequence[Token], regions: Sequence[tuple[Position, Position]]) -> list[tuple[int, int]]:
    """Turn source regions into the token-index spans that fall inside them."""

    def inside(pos: Position) -> bool:
        return any(start <= pos < end for start, end in regions)

    spans: list[tuple[int, int]] = []
    run_start: int | None = None
    for index, token in enumerate(tokens):
        if inside(token.pos):
            if run_start is None:
                run_start = index
        elif run_start is not None:
            spans.append((run_start, index - 1))
            run_start = None
    if run_start is not None:
        spans.append((run_start, len(tokens) - 1))
    return spans


@dataclass(frozen=True, slots=True, kw_only=True)
class InterfaceMask:
    """The snapshot interface per module, keyed by the path suffix that reaches it."""

    directory: Path
    entries: dict[str, InterfaceSlice]

    def interface_for(self, path: Path) -> InterfaceSlice | None:
        """Return the snapshot interface that masks *path*, or ``None`` when unmapped."""
        parts = path.parts
        for index in range(len(parts)):
            suffix = Path(*parts[index:]).with_suffix(".py").as_posix()
            found = self.entries.get(suffix)
            if found is not None:
                return found
        return None


def load_interface_mask(directory: Path) -> InterfaceMask:
    """Read every ``.pyi`` under *directory* into one :class:`InterfaceMask`.

    Raises :class:`ScanError` when the directory is missing, holds no snapshot,
    or a snapshot does not parse: a mask that silently covers nothing would
    quietly turn the pre-rewrite scan back into the L-1 false alarm it replaces.
    """
    if not directory.is_dir():
        message = f"interface snapshot directory {directory} does not exist"
        raise ScanError(message)
    entries: dict[str, InterfaceSlice] = {}
    for path in sorted(directory.rglob("*.pyi")):
        try:
            source = path.read_text(encoding="utf-8")
        except OSError as exc:
            message = f"cannot read interface snapshot {path}: {exc}"
            raise ScanError(message) from exc
        key = path.relative_to(directory).with_suffix(".py").as_posix()
        entries[key] = InterfaceSlice(names=snapshot_names(source), pinned=pinned_statements(source))
    if not entries:
        message = f"interface snapshot directory {directory} holds no .pyi file"
        raise ScanError(message)
    return InterfaceMask(directory=directory, entries=entries)


# --------------------------------------------------------------------------- #
# Clean baseline (``--clean-baseline``)
# --------------------------------------------------------------------------- #

#: An AUDIT.md row that classes a path Clean: ``| `path` | Clean | ...``.
_CLEAN_ROW = re.compile(r"^\| `([^`]+)` \| Clean \|", re.MULTILINE)
AUDIT_PATH = "docs/provenance/AUDIT.md"


@dataclass(frozen=True, slots=True, kw_only=True)
class CleanBaselines:
    """The Clean files of one revision and their sources at it.

    Both the classification and the sources are read from the same commit —
    in the gate that is the pre-rewrite pin, an ancestor of ``main`` that no
    lane can rewrite — so the judged process chooses neither which files are
    Clean nor what they looked like.
    """

    repo: Path
    rev: str
    clean: frozenset[str]

    def covers(self, ref: RefSpec, resolved: str) -> bool:
        """Return True when *ref* reads this baseline's repository at its revision."""
        try:
            same_repo = ref.repo.resolve() == self.repo
        except OSError:
            return False
        return same_repo and resolved == self.rev

    def source_for(self, path: Path) -> str | None:
        """Return *path*'s source at the revision when the revision classes it Clean."""
        try:
            relative = path.resolve().relative_to(self.repo).as_posix()
        except ValueError:
            return None
        if relative not in self.clean:
            return None
        try:
            return _git(self.repo, "show", f"{self.rev}:{relative}")
        except ScanError:
            return None  # Clean at the revision but not a file there: judged in full


def load_clean_baselines(repo: Path, rev: str) -> CleanBaselines:
    """Read the Clean rows of *rev*'s ``AUDIT.md`` in *repo*.

    Raises :class:`ScanError` when the revision does not resolve or carries no
    audit: a baseline that cannot be read is a configuration error, never a
    silent full or empty judgement.
    """
    top = Path(_git(repo, "rev-parse", "--show-toplevel").strip()).resolve()
    resolved = _git(top, "rev-parse", "--verify", f"{rev}^{{commit}}").strip()
    audit = _git(top, "show", f"{resolved}:{AUDIT_PATH}")
    return CleanBaselines(repo=top, rev=resolved, clean=frozenset(_CLEAN_ROW.findall(audit)))


def changed_lines(baseline: str, source: str) -> frozenset[int]:
    """Return the 1-based lines of *source* that are not an unchanged line of *baseline*."""
    old = baseline.splitlines()
    new = source.splitlines()
    changed: set[int] = set()
    for tag, _i1, _i2, j1, j2 in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if tag in {"replace", "insert"}:
            changed.update(range(j1 + 1, j2 + 1))
    return frozenset(changed)


def baseline_fingerprints(baseline: str, pass_name: str) -> frozenset[int]:
    """Return every ``k``-token fingerprint of *baseline* in one pass, before winnowing."""
    return frozenset(gram.fp for gram in grams_for(tokenise(baseline, pass_name), pass_name=pass_name))


def _against_baseline(
    selected: Sequence[Gram], *, source: str, baseline: str, pass_name: str
) -> tuple[list[Gram], frozenset[int]]:
    """Split *selected* for a Clean file: the judged grams, and the fingerprints it inherits.

    A gram is judged when it touches a line changed since *baseline* (an edit,
    an insertion). A judged gram whose fingerprint *baseline* already produced in
    the same pass is inherited rather than a hit: the file's own Clean version
    explains it as well as any other corpus file could — a moved block in the
    exact pass, a Clean test adapted with new names in the shape pass. Nothing
    else is inherited, so a window pasted from another pre-rewrite file that the
    Clean version did not already contain is judged as it always was.
    """
    changed = changed_lines(baseline, source)
    judged = [gram for gram in selected if any(line in changed for line in range(gram.first_line, gram.last_line + 1))]
    return judged, baseline_fingerprints(baseline, pass_name)


def drop_masked(grams: Sequence[Gram], spans: Sequence[tuple[int, int]]) -> list[Gram]:
    """Return the grams that touch no masked token range."""
    if not spans:
        return list(grams)
    return [gram for gram in grams if not any(start <= gram.end and gram.start <= end for start, end in spans)]


def line_ranges(grams: Sequence[Gram]) -> tuple[tuple[int, int], ...]:
    """Return the merged ``(first_line, last_line)`` ranges the grams cover."""
    ranges: list[tuple[int, int]] = []
    for gram in sorted(grams, key=lambda item: (item.first_line, item.last_line)):
        if ranges and gram.first_line <= ranges[-1][1] + 1:
            start, end = ranges[-1]
            ranges[-1] = (start, max(end, gram.last_line))
        else:
            ranges.append((gram.first_line, gram.last_line))
    return tuple(ranges)


# --------------------------------------------------------------------------- #
# allow-list
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, slots=True, kw_only=True)
class AllowEntry:
    """One allow-listed generic shape: token sequences to mask, fingerprints to excuse."""

    entry_id: str
    reason: str
    sequences: dict[str, tuple[str, ...]] = field(default_factory=lambda: dict.fromkeys(PASSES, ()))
    fingerprints: dict[str, frozenset[int]] = field(default_factory=lambda: dict.fromkeys(PASSES, frozenset()))
    shape: str = ""
    origin: str = ""

    def masks(self, pass_name: str) -> bool:
        """Return True when this entry masks token runs in *pass_name*."""
        return bool(self.sequences[pass_name])

    def excuses(self, pass_name: str) -> frozenset[int]:
        """Return the fingerprints this entry excuses in *pass_name*."""
        return self.fingerprints[pass_name]


def load_allowlist(path: Path) -> tuple[AllowEntry, ...]:
    """Read the allow-list TOML and verify every entry against its own claim.

    Each ``[[allow]]`` entry needs ``id``, ``reason`` and exactly one of:

    ``snippet``
        A Python fragment whose token sequence is masked in both passes:
        verbatim in *exact*, normalised in *shape*. Use it for boilerplate that
        recurs (import blocks, dataclass lines).
    ``tokens``
        The token window itself, space separated, masked in ``pass`` (default:
        both). For a shape that is only obvious after normalisation, e.g.
        ``"N = # N = # N = #"``. Give ``shape`` as the same string; it is
        re-read and compared so the entry cannot drift.
    ``fingerprint``
        One explicit window fingerprint, excused in ``pass`` (default: both).
        ``shape`` is that window's token text: the script checks that it really
        hashes to ``fingerprint``, so an entry cannot quietly widen.

    A masking entry must be at least ``MIN_SNIPPET_TOKENS`` tokens long; an
    entry that short excuses ordinary code. Any mismatch between a stated
    fingerprint and its snippet, tokens or shape is an error: the allow-list may
    not drift silently.

    Raises :class:`ScanError` for a malformed, too-vague or drifting entry.
    """
    try:
        data = toml_loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        message = f"cannot read allow-list {path}: {exc}"
        raise ScanError(message) from exc
    except TOMLDecodeError as exc:
        message = f"allow-list {path} is not valid TOML: {exc}"
        raise ScanError(message) from exc
    entries = data.get("allow", [])
    if not isinstance(entries, list):
        message = f"allow-list {path}: [[allow]] must be a list of tables"
        raise ScanError(message)
    return tuple(_load_entry(raw, position=position, origin=path.name) for position, raw in enumerate(entries, start=1))


def _load_entry(raw: object, *, position: int, origin: str) -> AllowEntry:
    """Validate one ``[[allow]]`` table into an :class:`AllowEntry`."""
    if not isinstance(raw, dict):
        message = f"{origin}: [[allow]] entry {position} is not a table"
        raise ScanError(message)
    entry_id = _entry_text(raw, "id", position=position, origin=origin)
    reason = _entry_text(raw, "reason", position=position, origin=origin)
    given = [key for key in ("snippet", "tokens", "fingerprint") if raw.get(key) is not None]
    if len(given) != 1:
        message = (
            f"{origin}: entry {entry_id} needs exactly one of snippet, tokens, fingerprint (got {given or 'none'})"
        )
        raise ScanError(message)
    kind = given[0]
    if kind == "snippet" and isinstance(raw["snippet"], str):
        return _entry_from_snippet(entry_id, reason, raw["snippet"], origin=origin)
    if kind == "tokens" and isinstance(raw["tokens"], str):
        return _entry_from_tokens(entry_id, reason, raw["tokens"], raw, origin=origin)
    if kind == "fingerprint":
        return _entry_from_fingerprint(entry_id, reason, int(raw["fingerprint"]), raw, origin=origin)
    message = f"{origin}: entry {entry_id} has {kind}, which must be a string or a number"
    raise ScanError(message)


def _entry_from_snippet(entry_id: str, reason: str, snippet: str, *, origin: str) -> AllowEntry:
    """Build a masking entry from a source snippet, masked in both passes."""
    sequences = {name: tuple(token.text for token in tokenise(snippet, name)) for name in PASSES}
    return _masking_entry(entry_id, reason, sequences, shape=snippet.strip(), origin=origin)


def _entry_from_tokens(entry_id: str, reason: str, tokens: str, raw: dict[str, object], *, origin: str) -> AllowEntry:
    """Build a masking entry from an explicit token window, masked in the given passes."""
    texts = tuple(tokens.split())
    passes = _entry_passes(raw, origin=origin, entry_id=entry_id)
    sequences: dict[str, tuple[str, ...]] = {name: texts if name in passes else () for name in PASSES}
    return _masking_entry(entry_id, reason, sequences, shape=" ".join(texts), origin=origin)


def _masking_entry(
    entry_id: str,
    reason: str,
    sequences: dict[str, tuple[str, ...]],
    *,
    shape: str,
    origin: str,
) -> AllowEntry:
    """Check a masking entry is long enough to be a real excuse, then build it."""
    shortest = min((len(texts) for texts in sequences.values() if texts), default=0)
    if shortest < MIN_SNIPPET_TOKENS:
        message = (
            f"{origin}: entry {entry_id} masks {shortest} token(s); an allow-list entry must mask "
            f"at least {MIN_SNIPPET_TOKENS} or it excuses ordinary code"
        )
        raise ScanError(message)
    return AllowEntry(entry_id=entry_id, reason=reason, sequences=sequences, shape=shape, origin=origin)


def _entry_from_fingerprint(
    entry_id: str, reason: str, stated: int, raw: dict[str, object], *, origin: str
) -> AllowEntry:
    """Build an excusing entry from one fingerprint, checking it against ``shape`` and ``pass``."""
    passes = _entry_passes(raw, origin=origin, entry_id=entry_id)
    shape = raw.get("shape")
    if isinstance(shape, str) and shape.strip():
        texts = shape.split()
        _check_shape(entry_id, texts, stated, passes, origin=origin)
        shape_text = " ".join(texts)
    else:
        shape_text = ""
    fingerprints = {name: frozenset({stated}) if name in passes else frozenset() for name in PASSES}
    return AllowEntry(
        entry_id=entry_id,
        reason=reason,
        fingerprints=fingerprints,
        shape=shape_text,
        origin=origin,
    )


def _entry_passes(raw: dict[str, object], *, origin: str, entry_id: str) -> tuple[str, ...]:
    """Return the passes one entry applies to (``pass`` key, default: all)."""
    given = raw.get("pass")
    if given is None:
        return PASSES
    if not isinstance(given, str) or given not in PASSES:
        message = f"{origin}: entry {entry_id} pass must be {EXACT} or {SHAPE}, got {given!r}"
        raise ScanError(message)
    return (given,)


def _check_shape(entry_id: str, texts: list[str], stated: int, passes: tuple[str, ...], *, origin: str) -> None:
    """Verify a stated ``shape`` transcription hashes to the stated fingerprint."""
    for pass_name in passes:
        if len(texts) != GRAM_LENGTH[pass_name]:
            message = (
                f"{origin}: entry {entry_id} shape is {len(texts)} token(s), "
                f"the {pass_name} pass fingerprints {GRAM_LENGTH[pass_name]}"
            )
            raise ScanError(message)
        if fingerprint(texts) != stated:
            message = (
                f"{origin}: entry {entry_id} shape does not hash to fingerprint {stated}; "
                "fix the entry, do not widen the gate"
            )
            raise ScanError(message)


def _entry_text(raw: dict[str, object], key: str, *, position: int, origin: str) -> str:
    value = raw.get(key)
    if not isinstance(value, str) or not value.strip():
        message = f"{origin}: [[allow]] entry {position} needs a non-empty {key!r}"
        raise ScanError(message)
    return value


def allowed_fingerprints(entries: Sequence[AllowEntry], pass_name: str) -> frozenset[int]:
    """Return every fingerprint the allow-list excuses for one pass."""
    return frozenset().union(*(entry.excuses(pass_name) for entry in entries)) if entries else frozenset()


# --------------------------------------------------------------------------- #
# reference corpus
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, slots=True, kw_only=True)
class RefSpec:
    """One reference corpus: ``label=repo@rev:subpath``."""

    label: str
    repo: Path
    rev: str
    subpath: str

    @property
    def display(self) -> str:
        """Return a short identity for reports, with no absolute path."""
        return f"{self.label}@{self.rev}:{self.subpath or '.'}"


def parse_ref_spec(spec: str) -> RefSpec:
    """Parse ``label=repo@rev[:subpath]``; an empty subpath means the whole repository.

    Raises :class:`ScanError` when the spec is malformed or the revision looks
    like a command-line option rather than a commit-ish.
    """
    label, _, rest = spec.partition("=")
    repo_part, at, tail = rest.rpartition("@")
    if not label or not at or not repo_part or not tail:
        message = f"bad --ref {spec!r}: expected label=repo@rev[:subpath]"
        raise ScanError(message)
    rev_part, colon, subpath = tail.partition(":")
    rev = rev_part if colon else tail
    if not rev.strip() or rev.startswith("-") or any(char.isspace() for char in rev):
        message = f"bad --ref {spec!r}: revision {rev!r} is not usable"
        raise ScanError(message)
    return RefSpec(label=label.strip(), repo=Path(repo_part).expanduser(), rev=rev, subpath=subpath.strip())


@dataclass(frozen=True, slots=True, kw_only=True)
class Corpus:
    """The reference fingerprint sets: one map per pass, fingerprint to corpus file."""

    passes: dict[str, dict[int, str]]
    files: tuple[str, ...]
    refs: tuple[tuple[str, str], ...]

    def owners(self, pass_name: str) -> dict[int, str]:
        """Return the ``fingerprint -> "label:path"`` map of one pass."""
        return self.passes[pass_name]

    def owner_of(self, fp: int, *, pass_name: str) -> str:
        """Return the corpus file that holds *fp*, or ``unknown``."""
        return self.owners(pass_name).get(fp, "unknown")

    @property
    def size(self) -> int:
        """Return the number of distinct fingerprints in the exact-pass corpus."""
        return len(self.passes[EXACT])


def _git(repo: Path, *args: str) -> str:
    """Run a read-only git command in *repo* and return stdout as text.

    The inherited ``GIT_DIR``/``GIT_WORK_TREE`` (a pre-commit hook runs the
    gate with them set) is dropped, or ``-C <repo>`` still resolves to the
    enclosing repository (WP-F.8 review round 1).
    """
    command = ["git", "-C", str(repo), *args]
    env = {k: v for k, v in os.environ.items() if not _GIT_CONTEXT.match(k)}
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, git from PATH, read-only subcommands only
            command, check=True, capture_output=True, env=env
        )
    except (subprocess.CalledProcessError, OSError) as exc:
        message = f"git {args[0]} failed in {repo}: {exc}"
        raise ScanError(message) from exc
    return completed.stdout.decode("utf-8", "replace")


def resolve_rev(ref: RefSpec) -> str:
    """Return the commit *ref.rev* points at, so a moved ref cannot stale a cache."""
    return _git(ref.repo, "rev-parse", "--verify", f"{ref.rev}^{{commit}}").strip()


def ref_sources(ref: RefSpec) -> dict[str, str]:
    """Return ``path -> source`` for every Python file of *ref* at its revision."""
    resolved = resolve_rev(ref)
    target = ref.subpath or "."
    listing = _git(ref.repo, "ls-tree", "-r", "--name-only", resolved, "--", target)
    sources = {
        path: _git(ref.repo, "show", f"{resolved}:{path}") for path in listing.splitlines() if path.endswith(".py")
    }
    if not sources:
        message = f"reference {ref.display} contains no Python files"
        raise ScanError(message)
    return sources


def cache_dir(override: str | None = None) -> Path:
    """Return the user cache directory for fingerprint sets — never the repository.

    Order: an explicit ``--cache-dir``, then ``$AILOXONE_PROVENANCE_CACHE``,
    then ``~/Library/Caches`` on macOS, then ``$XDG_CACHE_HOME`` or ``~/.cache``.
    """
    if override:
        return Path(override).expanduser()
    env = os.environ.get(CACHE_ENV)
    if env:
        return Path(env).expanduser()
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / CACHE_ROOT_NAME
    base = Path(os.environ.get("XDG_CACHE_HOME") or (Path.home() / ".cache")).expanduser()
    return base / CACHE_ROOT_NAME


def cache_path(directory: Path, ref: RefSpec, resolved: str, pass_name: str) -> Path:
    """Return the cache file for one reference, revision and pass."""
    subpath = blake2b(ref.subpath.encode(), digest_size=6).hexdigest()
    safe_label = "".join(char if char in LABEL_CHARS else "-" for char in ref.label)
    return (
        directory
        / f"v{ALGORITHM_VERSION}-{safe_label}-{resolved[:16]}-{subpath}-{pass_name}-k{GRAM_LENGTH[pass_name]}.json"
    )


def build_corpus(
    refs: Sequence[RefSpec], *, directory: Path, offline: bool = False, clean: CleanBaselines | None = None
) -> Corpus:
    """Build both pass corpora from *refs*, reading the cache when it is valid.

    A cache entry is keyed by the *resolved* revision, so a ref that moved
    rebuilds by itself. Only fingerprint sets are cached, never source text.

    With *clean*, a ref of the baseline repository at the baseline revision
    leaves out the files that revision classes Clean: they are the lanes' copy
    input (RUN-R.3), so a window shared with one is no evidence of derivation —
    a window that a derived file of the same tree also holds still is.

    Raises :class:`ScanError` when a reference cannot be read, or when *offline*
    is set and a corpus is not cached yet.
    """
    passes: dict[str, dict[int, str]] = {name: {} for name in PASSES}
    files: list[str] = []
    resolved_refs: list[tuple[str, str]] = []
    for ref in refs:
        resolved = resolve_rev(ref)
        resolved_refs.append((ref.display, resolved))
        for pass_name in PASSES:
            owners = passes[pass_name]
            payload = _load_cached(cache_path(directory, ref, resolved, pass_name))
            if payload is None:
                if offline:
                    message = (
                        f"--offline: no cached corpus for {ref.display} ({pass_name}); run without --offline first"
                    )
                    raise ScanError(message)
                payload = _fingerprint_ref(ref, pass_name=pass_name, directory=directory, resolved=resolved)
            skipped = clean.clean if clean is not None and clean.covers(ref, resolved) else frozenset()
            for name, values in payload.items():
                if name in skipped:
                    continue
                if pass_name == EXACT:
                    files.append(f"{ref.label}:{name}")
                owners.update((fp, f"{ref.label}:{name}") for fp in values if fp not in owners)
    return Corpus(passes=passes, files=tuple(files), refs=tuple(resolved_refs))


def _fingerprint_ref(ref: RefSpec, *, pass_name: str, directory: Path, resolved: str) -> dict[str, tuple[int, ...]]:
    """Fingerprint every file of one reference and store the sets in the cache."""
    payload = {
        name: tuple(gram.fp for gram in winnow(grams_for(tokenise(source, pass_name), pass_name=pass_name)))
        for name, source in ref_sources(ref).items()
    }
    path = cache_path(directory, ref, resolved, pass_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"version": ALGORITHM_VERSION, "ref": ref.display, "rev": resolved, "files": payload}),
        encoding="utf-8",
    )
    return payload


def _load_cached(path: Path) -> dict[str, tuple[int, ...]] | None:
    """Return a cached fingerprint payload, or ``None`` when absent or malformed."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict) or data.get("version") != ALGORITHM_VERSION:
        return None
    files = data.get("files")
    if not isinstance(files, dict):
        return None
    payload = {str(name): tuple(int(fp) for fp in values) for name, values in files.items() if isinstance(values, list)}
    return payload or None


# --------------------------------------------------------------------------- #
# scanning
# --------------------------------------------------------------------------- #


@dataclass(frozen=True, slots=True, kw_only=True)
class PassResult:
    """One pass over one file: the share, the hit lines and what they hit."""

    pass_name: str
    grams: int
    hits: int
    share: float
    lines: tuple[tuple[int, int], ...]
    sources: tuple[str, ...]
    masked: int = 0
    excused: int = 0
    #: Clean baseline: winnowed windows on unchanged lines (not judged) and
    #: judged windows the baseline itself produces (not hits).
    inherited: int = 0
    baseline_excused: int = 0

    @property
    def percent(self) -> float:
        """Return the share as a percentage."""
        return 100.0 * self.share

    @property
    def scannable(self) -> bool:
        """Return False when the file was too short to produce a fingerprint."""
        return self.grams > 0

    @property
    def violated(self) -> bool:
        """Return True when this pass is over its threshold."""
        return self.share > SHARE_MAX[self.pass_name]


@dataclass(frozen=True, slots=True, kw_only=True)
class FileResult:
    """Both passes over one target file."""

    path: str
    passes: tuple[PassResult, ...]
    #: The Clean-baseline revision this file was judged against, if any.
    baseline: str | None = None

    @property
    def violated(self) -> bool:
        """Return True when any pass is over its threshold."""
        return any(result.violated for result in self.passes)

    def pass_result(self, pass_name: str) -> PassResult:
        """Return the result of one pass."""
        for result in self.passes:
            if result.pass_name == pass_name:
                return result
        message = f"no {pass_name} result for {self.path}"
        raise ScanError(message)

    @property
    def scannable(self) -> bool:
        """Return False when neither pass produced a fingerprint."""
        return any(result.scannable for result in self.passes)


def scan_source(  # noqa: PLR0913 - keyword-only scan context, one more for --clean-baseline
    source: str,
    *,
    pass_name: str,
    corpus: Corpus,
    entries: Sequence[AllowEntry] = (),
    interface: InterfaceSlice | None = None,
    baseline: str | None = None,
) -> PassResult:
    """Run one pass over *source* and report its similarity to *corpus*.

    Allow-list sequences are masked before winnowing, so a generic import block
    neither counts towards the denominator nor produces a hit. An entry that
    only names a fingerprint is dropped from the hit set instead.

    *interface* (from ``--mask-interface``) additionally masks the interface the
    snapshot pins for this module; see :func:`interface_spans`. Both masks count
    towards ``masked``.

    *baseline* (from ``--clean-baseline``) is a Clean file's own source at the
    pre-rewrite revision: only what changed since then is judged, see
    :func:`_against_baseline`.
    """
    tokens = tokenise(source, pass_name)
    sequences = [entry.sequences[pass_name] for entry in entries if entry.masks(pass_name)]
    spans = mask_spans(tokens, sequences)
    if interface is not None:
        spans = [*spans, *interface_spans(source, interface, tokens)]
    all_grams = grams_for(tokens, pass_name=pass_name)
    grams = drop_masked(all_grams, spans)
    selected = winnow(grams)
    inherited_total = 0
    from_baseline: frozenset[int] = frozenset()
    if baseline is not None:
        judged, from_baseline = _against_baseline(selected, source=source, baseline=baseline, pass_name=pass_name)
        inherited_total = len(selected) - len(judged)
        selected = judged
    excused = allowed_fingerprints(entries, pass_name)
    owners = corpus.owners(pass_name)
    in_corpus = [gram for gram in selected if gram.fp in owners and gram.fp not in from_baseline]
    hits = [gram for gram in in_corpus if gram.fp not in excused]
    return PassResult(
        pass_name=pass_name,
        grams=len(selected),
        hits=len(hits),
        share=(len(hits) / len(selected)) if selected else 0.0,
        lines=line_ranges(hits),
        sources=tuple(sorted({owners[gram.fp] for gram in hits})),
        masked=len(all_grams) - len(grams),
        excused=len(in_corpus) - len(hits),
        inherited=inherited_total,
        baseline_excused=sum(1 for gram in selected if gram.fp in from_baseline and gram.fp in owners),
    )


def hit_shapes(  # noqa: PLR0913 - keyword-only scan context, one more for --clean-baseline
    source: str,
    *,
    pass_name: str,
    corpus: Corpus,
    entries: Sequence[AllowEntry] = (),
    interface: InterfaceSlice | None = None,
    baseline: str | None = None,
) -> list[tuple[tuple[int, int], str, int, str]]:
    """Return ``(line range, token text, fingerprint, corpus file)`` for each hit window.

    This is what a reviewer reads before allowing a shape list: it shows the
    exact token window that matched, so a generic boilerplate hit can be copied
    into ``allowlist.toml`` with a reason and a ported-logic hit cannot.
    """
    tokens = tokenise(source, pass_name)
    spans = mask_spans(tokens, [entry.sequences[pass_name] for entry in entries if entry.masks(pass_name)])
    if interface is not None:
        spans = [*spans, *interface_spans(source, interface, tokens)]
    grams = drop_masked(grams_for(tokens, pass_name=pass_name), spans)
    excused = allowed_fingerprints(entries, pass_name)
    owners = corpus.owners(pass_name)
    found: list[tuple[tuple[int, int], str, int, str]] = []
    selected = winnow(grams)
    from_baseline: frozenset[int] = frozenset()
    if baseline is not None:
        selected, from_baseline = _against_baseline(selected, source=source, baseline=baseline, pass_name=pass_name)
    for gram in selected:
        if gram.fp not in owners or gram.fp in excused or gram.fp in from_baseline:
            continue
        text = " ".join(token.text for token in tokens[gram.start : gram.end + 1])
        found.append(((gram.first_line, gram.last_line), text, gram.fp, owners[gram.fp]))
    return found


def shape_report(  # noqa: PLR0913 - the scan context is what callers already hold; a wrapper struct adds noise
    files: Sequence[Path],
    result: FileResult,
    *,
    corpus: Corpus,
    entries: Sequence[AllowEntry],
    root: Path | None,
    mask: InterfaceMask | None = None,
    clean: CleanBaselines | None = None,
) -> str:
    """Print every hit window of one file, for a reviewer writing an allow-list entry."""
    by_display = {_display(path, root=root): path for path in files}
    path = by_display.get(result.path)
    if path is None:
        return ""
    try:
        source = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    names = mask.interface_for(path) if mask is not None else None
    baseline = clean.source_for(path) if clean is not None else None
    lines = []
    for pass_name in PASSES:
        for (first, last), text, fp, owner in hit_shapes(
            source, pass_name=pass_name, corpus=corpus, entries=entries, interface=names, baseline=baseline
        ):
            lines.append(f"      {pass_name} {first}-{last}  {owner}\n        fingerprint {fp}\n        tokens {text}")
    return "\n".join(lines)


def target_files(paths: Sequence[Path]) -> list[Path]:
    """Return the Python files under *paths*, sorted, skipping caches and virtualenvs."""
    found: list[Path] = []
    for path in paths:
        if path.is_file():
            found.append(path)
            continue
        if not path.is_dir():
            message = f"{path} is neither a file nor a directory"
            raise ScanError(message)
        for dirpath, dirnames, filenames in os.walk(path):
            dirnames[:] = sorted(name for name in dirnames if name not in SKIP_DIRS)
            found.extend(Path(dirpath) / name for name in sorted(filenames) if name.endswith(".py"))
    return sorted(set(found))


def scan_file(  # noqa: PLR0913 - keyword-only scan context, one more for --clean-baseline
    path: Path,
    *,
    corpus: Corpus,
    entries: Sequence[AllowEntry] = (),
    root: Path | None = None,
    mask: InterfaceMask | None = None,
    clean: CleanBaselines | None = None,
) -> FileResult:
    """Scan one target file in both passes, masked by *mask* when it has a snapshot.

    With *clean*, a file the baseline revision classes Clean is judged only on
    what changed since that revision (``--clean-baseline``).
    """
    try:
        source = path.read_text(encoding="utf-8")
    except OSError as exc:
        message = f"cannot read {path}: {exc}"
        raise ScanError(message) from exc
    names = mask.interface_for(path) if mask is not None else None
    baseline = clean.source_for(path) if clean is not None else None
    return FileResult(
        path=_display(path, root=root),
        baseline=clean.rev if baseline is not None and clean is not None else None,
        passes=tuple(
            scan_source(
                source,
                pass_name=name,
                corpus=corpus,
                entries=entries,
                interface=names,
                baseline=baseline,
            )
            for name in PASSES
        ),
    )


def _display(path: Path, root: Path | None = None) -> str:
    """Return *path* relative to *root* (default: the current directory)."""
    base = (root or Path.cwd()).resolve()
    try:
        return path.resolve().relative_to(base).as_posix()
    except ValueError:
        return path.as_posix()


# --------------------------------------------------------------------------- #
# reporting
# --------------------------------------------------------------------------- #


def format_ranges(ranges: Sequence[tuple[int, int]], *, limit: int = 6) -> str:
    """Render line ranges compactly, with a count of what was left out."""
    if not ranges:
        return "-"
    parts = [f"{start}-{end}" if start != end else str(start) for start, end in ranges[:limit]]
    if len(ranges) > limit:
        parts.append(f"(+{len(ranges) - limit} more)")
    return ", ".join(parts)


def format_result(result: FileResult) -> str:
    """Render one file as a table row plus its hit locations."""
    exact = result.pass_result(EXACT)
    shape = result.pass_result(SHAPE)
    verdict = "FLAG" if result.violated else "ok"
    row = (
        f"{verdict:4s} {result.path}\n"
        f"      exact {exact.percent:6.2f} % ({exact.hits}/{exact.grams}) lines {format_ranges(exact.lines)}\n"
        f"      shape {shape.percent:6.2f} % ({shape.hits}/{shape.grams}) lines {format_ranges(shape.lines)}"
    )
    sources = tuple(sorted(shape.sources or exact.sources))
    if sources:
        more = f" (+{len(sources) - MAX_SOURCES_SHOWN} more)" if len(sources) > MAX_SOURCES_SHOWN else ""
        row += f"\n      reference: {', '.join(sources[:MAX_SOURCES_SHOWN])}{more}"
    if result.baseline is not None:
        row += (
            f"\n      clean baseline {result.baseline[:12]}: judged on changed lines only "
            f"(exact {exact.inherited} / shape {shape.inherited} unchanged window(s) not judged, "
            f"{exact.baseline_excused} / {shape.baseline_excused} already in the baseline)"
        )
    if not result.scannable:
        row += "\n      note: shorter than the token window in both passes, nothing to compare"
    return row


def summary(results: Sequence[FileResult]) -> str:
    """Return the closing lines: totals and the verdict."""
    flagged = [result.path for result in results if result.violated]
    unscannable = [result.path for result in results if not result.scannable]
    lines = [
        "",
        f"{len(results)} file(s) scanned, {len(flagged)} over threshold "
        f"(exact > {100 * SHARE_MAX[EXACT]:.2f} %, shape > {100 * SHARE_MAX[SHAPE]:.2f} %).",
    ]
    if flagged:
        lines.append("flagged: " + ", ".join(flagged))
    if unscannable:
        lines.append(f"not scannable (too short): {len(unscannable)} - " + ", ".join(unscannable))
    return "\n".join(lines)


def results_to_json(results: Sequence[FileResult], corpus: Corpus, refs: Sequence[RefSpec]) -> dict[str, object]:
    """Return the machine-readable report that ``--json`` writes."""
    return {
        "tool": f"{MODULE}/{ALGORITHM_VERSION}",
        "refs": [
            {"label": ref.label, "display": ref.display, "resolved": resolved}
            for (ref, (_, resolved)) in zip(refs, corpus.refs, strict=True)
        ],
        "thresholds": dict(SHARE_MAX),
        "window": WINDOW,
        "gram_length": dict(GRAM_LENGTH),
        "corpus_fingerprints": corpus.size,
        "corpus_files": len(corpus.files),
        "files": [
            {
                "path": result.path,
                "violated": result.violated,
                "clean_baseline": result.baseline,
                "scannable": result.scannable,
                "passes": {
                    item.pass_name: {
                        "share": item.share,
                        "grams": item.grams,
                        "hits": item.hits,
                        "masked": item.masked,
                        "excused": item.excused,
                        "inherited": item.inherited,
                        "baseline_excused": item.baseline_excused,
                        "lines": [list(span) for span in item.lines],
                        "reference": list(item.sources),
                    }
                    for item in result.passes
                },
            }
            for result in results
        ],
    }


# --------------------------------------------------------------------------- #
# command line
# --------------------------------------------------------------------------- #


def _config(args: argparse.Namespace) -> tuple[list[RefSpec], tuple[AllowEntry, ...], list[Path], Path]:
    """Turn parsed arguments into scan inputs; raise :class:`ScanError` on a bad one."""
    specs = [parse_ref_spec(spec) for spec in args.refs]
    if not specs:
        message = "no --ref given: the scan needs at least one reference corpus"
        raise ScanError(message)
    entries = load_allowlist(Path(args.allowlist))
    return specs, entries, [Path(text) for text in args.paths], cache_dir(args.cache_dir)


def main(argv: Sequence[str] | None = None) -> int:
    """Scan target paths against the reference corpora; see the module docstring."""
    parser = argparse.ArgumentParser(description="Winnowing similarity scan for the provenance gate (WP-R).")
    parser.add_argument(
        "paths", nargs="*", default=["src", "tests"], help="files or directories to scan (default: src tests)"
    )
    parser.add_argument(
        "--ref",
        dest="refs",
        action="append",
        default=[],
        metavar="LABEL=REPO@REV[:SUBPATH]",
        help="reference corpus, repeatable; e.g. --ref history=$PWD@main:legacy",
    )
    parser.add_argument(
        "--allowlist", default=str(DEFAULT_ALLOWLIST), help=f"allow-list TOML (default: {DEFAULT_ALLOWLIST.name})"
    )
    parser.add_argument(
        "--cache-dir", default=None, help="directory for cached fingerprint sets (default: the user cache dir)"
    )
    parser.add_argument(
        "--json", dest="json_out", default=None, metavar="PATH", help="also write the machine-readable report here"
    )
    parser.add_argument(
        "--offline", action="store_true", help="fail instead of extracting a corpus that is not cached yet"
    )
    parser.add_argument(
        "--all-files", action="store_true", help="print every file, not only flagged and hit-bearing ones"
    )
    parser.add_argument(
        "--show-shapes",
        action="store_true",
        help="print each hit window's tokens and fingerprint, so a generic one can be allow-listed with a reason",
    )
    parser.add_argument(
        "--root", default=None, help="report paths relative to this directory (default: the current directory)"
    )
    parser.add_argument(
        "--report-only",
        action="store_true",
        help="exit 0 even when a file is flagged (a report job); without this a flag exits 1",
    )
    parser.add_argument(
        "--mask-interface",
        dest="mask_interface",
        default=None,
        metavar="DIR",
        help="mask the interface the snapshot under DIR pins for each scanned module "
        "(declaration heads, pinned fields/aliases/imports): a byte-identical public "
        "interface is required by CG-5 and is not evidence of derivation",
    )
    parser.add_argument(
        "--clean-baseline",
        dest="clean_baseline",
        default=None,
        metavar="REV",
        help=f"judge a target that REV's own {AUDIT_PATH} classes Clean only on the lines it changed "
        "since REV (windows its REV version already has are inherited, not hits); read from the "
        "repository of the current directory. The pre-rewrite scan passes the pin",
    )
    args = parser.parse_args(argv)

    try:
        specs, entries, paths, directory = _config(args)
        mask = load_interface_mask(Path(args.mask_interface)) if args.mask_interface else None
        clean = load_clean_baselines(Path.cwd(), args.clean_baseline) if args.clean_baseline else None
        corpus = build_corpus(specs, directory=directory, offline=args.offline, clean=clean)
        files = target_files(paths)
        root = Path(args.root) if args.root else None
        results = [scan_file(path, corpus=corpus, entries=entries, root=root, mask=mask, clean=clean) for path in files]
    except ScanError as exc:
        print(f"{MODULE}: error: {exc}", file=sys.stderr)
        return 2

    print(f"provenance similarity scan  (window {WINDOW}, exact k={GRAM_LENGTH[EXACT]}, shape k={GRAM_LENGTH[SHAPE]})")
    for display, resolved in corpus.refs:
        print(f"  reference {display} at {resolved[:12]}")
    print(
        f"  corpus: {len(corpus.files)} file(s), {corpus.size} fingerprint(s) "
        "(fingerprint sets live in the user cache dir, never in the repository)"
    )
    if mask is not None:
        covered = sum(1 for path in files if mask.interface_for(path) is not None)
        print(
            f"  interface mask: {args.mask_interface} ({len(mask.entries)} snapshot(s), "
            f"{covered} target file(s) masked)"
        )
    if clean is not None:
        judged = [result.path for result in results if result.baseline is not None]
        print(
            f"  clean baseline: {AUDIT_PATH} at {clean.rev[:12]} ({len(clean.clean)} Clean path(s); "
            f"{len(judged)} target file(s) judged on their changes only: {', '.join(judged) or '-'})"
        )
    for result in results:
        if args.all_files or result.violated or result.pass_result(EXACT).hits or result.pass_result(SHAPE).hits:
            print(format_result(result))
            if args.show_shapes:
                print(shape_report(files, result, corpus=corpus, entries=entries, root=root, mask=mask, clean=clean))
    print(summary(results))
    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(results_to_json(results, corpus, specs), indent=1, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(f"json report written to {args.json_out}")
    return 0 if args.report_only or not any(result.violated for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())
