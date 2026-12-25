"""Error hierarchy tests (WP-A.2): tree shape, codes, secret-free rendering."""

from __future__ import annotations

import ast
import inspect
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
from hypothesis import example, given
from hypothesis import strategies as st

from aioloxone import ErrorReason, errors

NON_EXCEPTION_EXPORTS = frozenset({"ErrorReason"})

EXPECTED_TREE: dict[str, str | None] = {
    "LoxoneError": None,
    "LoxoneConnectionError": "LoxoneError",
    "LoxoneTimeoutError": "LoxoneConnectionError",
    "LoxoneOutOfServiceError": "LoxoneConnectionError",
    "LoxoneSlotsExhaustedError": "LoxoneConnectionError",
    "LoxoneProtocolError": "LoxoneConnectionError",
    "LoxoneAuthError": "LoxoneError",
    "LoxoneInvalidCredentialsError": "LoxoneAuthError",
    "LoxoneTokenError": "LoxoneAuthError",
    "LoxoneUserBlockedError": "LoxoneAuthError",
    "LoxoneUserDisabledError": "LoxoneAuthError",
    "LoxoneCommandError": "LoxoneError",
    "LoxoneArgumentError": "LoxoneCommandError",
    "LoxoneCommandRejected": "LoxoneCommandError",
    "LoxoneSecuredCodeError": "LoxoneCommandError",
    "LoxoneLockedError": "LoxoneCommandError",
    "LoxoneUnsupportedError": "LoxoneError",
}

#: Bases beyond the one in :data:`EXPECTED_TREE`, with the reason for them.
#: ``Exception`` is the root of the tree; ``ValueError`` is CG-G10-8's, because
#: a refused argument is also the built-in argument error, so a caller that
#: already guards on ``ValueError`` keeps working.
EXTRA_BASES: dict[str, tuple[type, ...]] = {
    "LoxoneError": (Exception,),
    "LoxoneArgumentError": (ValueError,),
}


def test_error_reason_is_public_and_string_compatible() -> None:
    assert ErrorReason is errors.ErrorReason
    assert ErrorReason.__name__ in errors.__all__
    probe_error = errors.LoxoneConnectionError(reason=ErrorReason.PROBE_REPLY_UNPARSABLE)
    firmware_error = errors.LoxoneUnsupportedError(ErrorReason.FIRMWARE_BELOW_FLOOR)
    assert probe_error.reason == "probe-reply-unparsable"
    assert firmware_error.reason == "firmware-below-floor"


def test_error_reason_values_are_unique() -> None:
    values = [reason.value for reason in ErrorReason.__members__.values()]
    assert len(set(values)) == len(values)


def _literal_reasons(value: ast.expr) -> list[str]:
    if isinstance(value, ast.IfExp):
        return _literal_reasons(value.body) + _literal_reasons(value.orelse)
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return [value.value]
    return []


def test_error_raise_sites_use_enum_for_fixed_reasons() -> None:
    """Include returned errors and helpers that forward reasons to exceptions."""
    root = Path(__file__).resolve().parents[1] / "src" / "aioloxone"
    forwarding_helpers = {"_configuration", "_request_error", "_final", "_retry"}
    offenders: list[str] = []
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, (ast.Name, ast.Attribute)):
                continue
            name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr
            if name not in EXPECTED_TREE and name not in forwarding_helpers:
                continue
            reasons = [kw.value for kw in node.keywords if kw.arg == "reason"]
            if name == "LoxoneLockedError":
                reasons.extend(node.args[:1])
            if name == "LoxoneUnsupportedError" and not reasons:
                reasons.extend(node.args[:1])
                reasons.extend(kw.value for kw in node.keywords if kw.arg == "feature")
            for value in reasons:
                offenders.extend(
                    f"{path.relative_to(root)}:{value.lineno}: {word!r}" for word in _literal_reasons(value)
                )

    assert not offenders, "Use ErrorReason for fixed reasons:\n" + "\n".join(offenders)


NON_REASON_LITERAL_ALLOWLIST = {
    ("aioloxone/_anonymise_schema.py", "jLocked"): "Structure-file state key in the anonymiser schema.",
    ("aioloxone/testing/client.py", "jLocked"): "Structure-file state key used to look up a lock UUID.",
    ("aioloxone/transport/session.py", "jLocked"): "Structure-file state key used to look up a lock UUID.",
    ("aioloxone/redaction.py", "timeout"): "Field name in the verify_spec redaction allowlist.",
    ("aioloxone/protocol/auth.py", "unroutable-control"): "Note in a protocol diagnostic result.",
}


def test_source_uses_enum_for_fixed_reason_values() -> None:
    """Catch fixed reasons even when stored in locals or passed through helpers."""
    root = Path(__file__).resolve().parents[1] / "src"
    values = {reason.value for reason in ErrorReason}
    allowed = NON_REASON_LITERAL_ALLOWLIST.copy()
    offenders: list[str] = []
    for path in sorted(root.rglob("*.py")):
        relative = path.relative_to(root).as_posix()
        if relative == "aioloxone/errors.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = {
            node.body[0].value
            for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and ast.get_docstring(node, clean=False) is not None
            and isinstance(node.body[0], ast.Expr)
        }
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            if node.value in values and node not in docstrings and allowed.pop((relative, node.value), None) is None:
                offenders.append(f"{relative}:{node.lineno}: {node.value!r}")

    assert not offenders, "Use ErrorReason for fixed reasons:\n" + "\n".join(offenders)
    assert not allowed, f"Remove unused reason literal exceptions: {sorted(allowed)}"


def test_hierarchy_matches_the_contract() -> None:
    """The inheritance table in docs/contract.md is the whole public tree."""
    assert set(errors.__all__) - NON_EXCEPTION_EXPORTS == set(EXPECTED_TREE)
    for name, parent in EXPECTED_TREE.items():
        cls = getattr(errors, name)
        assert issubclass(cls, errors.LoxoneError)
        expected: tuple[type, ...] = () if parent is None else (getattr(errors, parent),)
        expected += EXTRA_BASES.get(name, ())
        assert cls.__bases__ == expected, name


def test_base_defaults() -> None:
    exc = errors.LoxoneError()
    assert exc.close_code is None
    assert exc.code is None
    assert exc.reason is None
    assert str(exc) == "Loxone operation failed"


def test_str_renders_numeric_context() -> None:
    exc = errors.LoxoneError("boom", close_code=4001, code=500, reason="no-slot")
    assert str(exc) == "boom code=500 close=4001 reason=no-slot"


def test_fatal_close_codes_are_fixed() -> None:
    assert errors.LoxoneUserBlockedError().close_code == 4003
    assert errors.LoxoneUserDisabledError().close_code == 4006
    assert "close=4003" in str(errors.LoxoneUserBlockedError())


def test_rejected_command_carries_ll_code() -> None:
    exc = errors.LoxoneCommandRejected(404)
    assert exc.code == 404
    assert str(exc) == "command rejected code=404"


def test_secured_code_error_is_fixed_500() -> None:
    exc = errors.LoxoneSecuredCodeError()
    assert exc.code == 500
    assert exc.reason is None


def test_locked_and_unsupported_carry_reason() -> None:
    assert errors.LoxoneLockedError("jLocked").reason == "jLocked"
    assert errors.LoxoneUnsupportedError("audioserver").reason == "audioserver"


#: The two refusal words CG-G10-8 gives ``LoxoneArgumentError``.
ARGUMENT_REFUSAL_WORDS: tuple[str, ...] = ("argument_out_of_range", "no_such_command")


@pytest.mark.parametrize("word", ARGUMENT_REFUSAL_WORDS)
def test_the_argument_refusal_words_travel_on_the_new_class(word: str) -> None:
    """CG-G10-8: the class a refused command raises, the word it carries.

    ``reason`` is what a consumer branches on, so the word must survive
    construction and rendering; and the class is both a library command error
    (caught by ``except LoxoneError``) and a ``ValueError`` (a bad argument),
    which is what makes it a widening rather than a new branch a consumer has
    to learn before the refusal reaches it.
    """
    exc = errors.LoxoneArgumentError("mood 9 is outside the documented set", reason=word)
    assert exc.reason == word
    assert f"reason={word}" in str(exc)
    assert isinstance(exc, errors.LoxoneCommandError)
    assert isinstance(exc, ValueError)


def test_the_argument_error_refuses_to_build_without_a_word() -> None:
    """A refused command without its word would be undiagnosable, so it is required."""
    with pytest.raises(TypeError, match="reason"):
        errors.LoxoneArgumentError("no word here")  # type: ignore[call-arg]


def test_the_unsupported_error_takes_the_refusal_word_as_a_keyword() -> None:
    """CG-G10-8's widening: ``feature`` stays first, ``reason`` names the word.

    ``secured-control`` (CG-G10-4) and ``hash-alg-unsupported`` are the words the
    specs send on this class; with no keyword the shipped behaviour stands, so
    a caller that only names the feature still carries a word.
    """
    assert errors.LoxoneUnsupportedError("command", reason="secured-control").reason == "secured-control"
    unsupported = errors.LoxoneUnsupportedError("audioserver", reason="hash-alg-unsupported")
    assert str(unsupported) == "not supported reason=hash-alg-unsupported"
    assert errors.LoxoneUnsupportedError("audioserver").reason == "audioserver"
    assert errors.LoxoneUnsupportedError("audioserver", "no audioserver here").reason == "audioserver"


@pytest.mark.parametrize(
    "exc",
    [
        errors.LoxoneInvalidCredentialsError(),
        errors.LoxoneTokenError(),
        errors.LoxoneUserBlockedError(),
        errors.LoxoneUserDisabledError(),
        errors.LoxoneSecuredCodeError(),
        errors.LoxoneSlotsExhaustedError(code=4008, close_code=4008),
        errors.LoxoneOutOfServiceError(code=503),
        errors.LoxoneTimeoutError(),
    ],
)
def test_messages_look_secret_free(exc: Exception) -> None:
    """Default renderings hold no token/JWT/hash-shaped material (rule 2)."""
    text = str(exc)
    assert not re.search(r"eyJ[A-Za-z0-9_-]{10,}", text), text  # JWT shape
    assert not re.search(r"[0-9a-fA-F]{32,}", text), text  # hash/token shape
    assert "@" not in text  # no URL/user material
    assert "//" not in text
    for word in ("token=", "password=", "hash=", "secret="):  # field names, not values
        assert word not in text, text


def test_base_class_catches_every_library_failure() -> None:
    """Catching LoxoneError catches every library failure."""
    args: dict[str, tuple[Any, ...]] = {
        "LoxoneCommandRejected": (404,),
        "LoxoneLockedError": ("jLocked",),
        "LoxoneUnsupportedError": ("audioserver",),
        "LoxoneArgumentError": ("refused",),
    }
    kwargs: dict[str, dict[str, Any]] = {"LoxoneArgumentError": {"reason": "no_such_command"}}
    for name in EXPECTED_TREE:
        cls = getattr(errors, name)
        with pytest.raises(errors.LoxoneError):
            raise cls(*args.get(name, ()), **kwargs.get(name, {}))


# ---------------------------------------------------------------------------------------
# Contract v1: the documented table is the source, and the rendering stays secret-free.
# ---------------------------------------------------------------------------------------

CONTRACT = Path("docs/contract.md")

#: The root of the tree, documented in the sentence above the table ("catch
#: ``LoxoneError`` to catch everything") rather than as a row of its own.
DOCUMENTED_IN_PROSE: frozenset[str] = frozenset({"LoxoneError"})


def contract_error_table() -> set[str]:
    """The exception classes named in `docs/contract.md` §Errors.

    Returns:
        Every ``Loxone*`` class named in the first column of an error-table row.
    """
    text = CONTRACT.read_text(encoding="utf-8")
    section = text.split("## Errors", 1)[1].split("\n## ", 1)[0]
    names: set[str] = set()
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        names.update(re.findall(r"`(Loxone\w+)`", line.split("|")[1]))
    return names


def test_the_documented_error_table_is_the_shipped_hierarchy() -> None:
    """The table a consumer reads and the tree a consumer catches are one list.

    The same pattern as the transport policy-table pin: the prose is the source,
    so a row added to the docs without the class — or a class shipped without
    the row — fails here rather than in an integration flow.
    """
    table = contract_error_table()
    expected = set(errors.__all__) - NON_EXCEPTION_EXPORTS - DOCUMENTED_IN_PROSE
    assert table, "the error table in docs/contract.md must be parseable"
    assert table == expected, f"table-only: {sorted(table - expected)} class-only: {sorted(expected - table)}"


def test_the_shipped_tree_is_the_whole_public_tree() -> None:
    """No class ships that the hierarchy test above does not place in the tree."""
    assert set(EXPECTED_TREE) == set(errors.__all__) - NON_EXCEPTION_EXPORTS


@pytest.mark.parametrize("reason", ["not_xml", "not_an_object", "oversize-body", "configuration"])
def test_the_documented_refusal_words_travel_on_the_named_class(reason: str) -> None:
    """CG-G10-8: a consumer branches on ``exc.reason``, so the word must survive.

    The words belong to `protocol.md` §10.2 and `transport.md`; this layer only
    pins that the class the contract names for them can carry one and renders
    it, and that the wire words stay on the connection branch so a retry policy
    still catches them.
    """
    exc = errors.LoxoneProtocolError("reply rejected", reason=reason)
    assert exc.reason == reason
    assert f"reason={reason}" in str(exc)
    assert issubclass(errors.LoxoneProtocolError, errors.LoxoneConnectionError)


@given(
    message=st.text(max_size=60),
    code=st.one_of(st.none(), st.integers(min_value=-(2**31), max_value=2**31)),
    close_code=st.one_of(st.none(), st.integers(min_value=0, max_value=65535)),
    reason=st.one_of(st.none(), st.text(max_size=40)),
)
@example(message="boom", code=None, close_code=None, reason=None)
def test_rendering_is_message_plus_numeric_context_and_nothing_else(
    message: str,
    code: int | None,
    close_code: int | None,
    reason: str | None,
) -> None:
    """`docs/contract.md` §Errors: ``str(exc)`` is safe to log, exactly, every time.

    The rendering is the message and the numeric context — nothing else — so a
    property run over arbitrary field values cannot produce a line with an
    unexpected field in it, whatever a caller put in ``message``.
    """
    exc = errors.LoxoneError(message, code=code, close_code=close_code, reason=reason)
    parts = [message]
    if code is not None:
        parts.append(f"code={code}")
    if close_code is not None:
        parts.append(f"close={close_code}")
    if reason is not None:
        parts.append(f"reason={reason}")
    assert str(exc) == " ".join(parts)


#: Every attribute any error class may store: numbers, a boolean, or a short
#: machine word. Anything else — a device answer, a URL, a token — has nowhere
#: to live, which is what the test below checks.
STORED_FIELDS: frozenset[str] = frozenset(
    {
        "close_code",
        "code",
        "reason",
        "secured_code",
        "keepalive_timeout_ms",
        "miniserver_time",
        "allowed",
    }
)


def an_instance(cls: type) -> BaseException:
    """Build one instance of any error class with neutral arguments.

    Args:
        cls: The exception class to construct.

    Returns:
        An instance with every required argument — positional or keyword-only —
        filled with ``1`` and every optional field left at its default.
    """
    required = [
        parameter.default if parameter.default is not inspect.Parameter.empty else 1
        for parameter in inspect.signature(cls).parameters.values()
        if parameter.default is inspect.Parameter.empty and parameter.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
    ]
    required_kw = {
        parameter.name: 1
        for parameter in inspect.signature(cls).parameters.values()
        if parameter.default is inspect.Parameter.empty and parameter.kind is inspect.Parameter.KEYWORD_ONLY
    }
    return cast("BaseException", cls(*required, **required_kw))


SECRET_SHAPED_VALUES = [
    "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcdefghijklmnop",
    "0123456789abcdef0123456789abcdef0123456789abcdef",
    "https://user:pass@miniserver.invalid/jdev/sps/ios/uuid/on",
]


@pytest.mark.parametrize("value", SECRET_SHAPED_VALUES)
@pytest.mark.parametrize("name", sorted(EXPECTED_TREE))
def test_an_exception_holds_no_field_a_secret_could_hide_in(value: str, name: str) -> None:
    """Rule 2 (`AGENTS.md`): a rendered exception carries no secret, host or token.

    What a class stores is fixed: the message the caller passed, and the numeric
    and word context. A secret-shaped value therefore has nowhere to live in the
    object, and printing any instance of any class cannot surface one — this is
    the test that fails if a future field stores a device answer wholesale.
    """
    exc = an_instance(getattr(errors, name))
    assert set(vars(exc)) <= STORED_FIELDS
    for field in vars(exc).values():
        assert field != value
        assert field is None or isinstance(field, (int, bool)) or (isinstance(field, str) and len(field) <= 40)
    assert value not in str(exc)
    assert value not in repr(exc)


# ---------------------------------------------------------------------------------------
# Interface conformance (WP-R §3): the committed snapshot is the binding shape
# ---------------------------------------------------------------------------------------

ERRORS_PYI = Path("docs/provenance/interface/aioloxone/errors.pyi")


def _normalise(text: str) -> str:
    """Return the canonical spelling of one annotation, snapshot or live alike.

    Args:
        text: The annotation source text.

    Returns:
        The re-unparsed expression, so whitespace and alias spelling cannot
        produce a false difference.
    """
    return ast.unparse(ast.parse(text, mode="eval").body)


def _signature_of(fn: object) -> list[tuple[str, str, bool, str | None]]:
    """Render a callable's parameters as ``(name, kind, has-default, annotation)``.

    Args:
        fn: The callable to describe.

    Returns:
        One tuple per parameter, ``self`` dropped, in declaration order.
    """
    annotations = cast("dict[str, Any]", getattr(fn, "__annotations__", {}))
    out: list[tuple[str, str, bool, str | None]] = []
    for name, param in inspect.signature(cast("Callable[..., Any]", fn)).parameters.items():
        if name in ("self", "cls"):
            continue
        raw = annotations.get(name)
        annotation = _normalise(raw) if isinstance(raw, str) else None
        out.append((name, param.kind.name, param.default is not inspect.Parameter.empty, annotation))
    return out


def _snapshot_classes() -> dict[str, tuple[list[str], list[tuple[str, str, bool, str | None]]]]:
    """Read each snapshot class as its base names and its ``__init__`` signature.

    Returns:
        A mapping of class name to ``(base names, __init__ parameters)``; a
        class with no ``__init__`` in the snapshot has an empty parameter list,
        which is the snapshot's way of saying it adds nothing.
    """
    out: dict[str, tuple[list[str], list[tuple[str, str, bool, str | None]]]] = {}
    for node in ast.parse(ERRORS_PYI.read_text(encoding="utf-8")).body:
        if not isinstance(node, ast.ClassDef):
            continue
        bases = [ast.unparse(base) for base in node.bases]
        params: list[tuple[str, str, bool, str | None]] = []
        for stmt in node.body:
            if not (isinstance(stmt, ast.FunctionDef) and stmt.name == "__init__"):
                continue
            positionals = [*stmt.args.posonlyargs, *stmt.args.args][1:]
            # A stub writes ``= ...`` for every defaulted parameter; the align
            # rule is the same one the language uses.
            first_defaulted = len(positionals) - len(stmt.args.defaults)
            for index, arg in enumerate(positionals):
                params.append(_snapshot_param(arg, "POSITIONAL_OR_KEYWORD", has_default=index >= first_defaulted))
            for arg, default in zip(stmt.args.kwonlyargs, stmt.args.kw_defaults, strict=True):
                params.append(_snapshot_param(arg, "KEYWORD_ONLY", has_default=default is not None))
        out[node.name] = (bases, params)
    return out


def _snapshot_param(arg: ast.arg, kind: str, *, has_default: bool) -> tuple[str, str, bool, str | None]:
    """Describe one snapshot parameter in the live comparison's shape.

    Args:
        arg: The parsed parameter.
        kind: The parameter kind name, spelled as :class:`inspect` spells it.
        has_default: Whether the snapshot gives it a default.

    Returns:
        The ``(name, kind, has-default, annotation)`` tuple.
    """
    raw = ast.unparse(arg.annotation) if arg.annotation is not None else None
    # ``Incomplete`` is stubgen's "no annotation here", not a type to compare.
    return (arg.arg, kind, has_default, None if raw in (None, "Incomplete") else _normalise(raw))


_SNAPSHOT_FILE = Path("docs/provenance/interface/aioloxone/errors.pyi")

#: ``docs/provenance/interface/`` is repository evidence - the frozen API
#: snapshots this package is compared against - and it does not ship in the
#: sdist (WP-P.9, finding L-M9). In a checkout these run; in an extracted sdist
#: they skip with a reason instead of failing on a missing file, so the archive's
#: own suite stays green for a packager.
_NEEDS_THE_SNAPSHOT = pytest.mark.skipif(
    not _SNAPSHOT_FILE.exists(), reason="the interface snapshots are repository evidence and do not ship in the sdist"
)


@_NEEDS_THE_SNAPSHOT
def test_the_error_module_matches_the_committed_interface_snapshot() -> None:
    """Every class, base and ``__init__`` signature the snapshot gives, compared.

    This is the conformance test WP-R §3 asks for, and the check CG-G10-8's
    additions are made against: names, bases, parameter names and kinds, which
    parameters carry a default, and the annotation of every parameter the
    snapshot spells out — not the names alone.
    """
    snapshot = _snapshot_classes()
    assert snapshot, "the snapshot must describe the classes, not only __all__"
    assert set(snapshot) == set(errors.__all__) - NON_EXCEPTION_EXPORTS

    for name, (snapshot_bases, snapshot_params) in snapshot.items():
        live = getattr(errors, name)
        live_bases = [base.__name__ for base in live.__bases__]
        assert live_bases == snapshot_bases, f"{name} bases drifted: {live_bases} != {snapshot_bases}"
        own_init = vars(live).get("__init__")
        live_params = [] if own_init is None else _signature_of(own_init)
        snapshot_named = [(p[0], p[1], p[2]) for p in snapshot_params]
        live_named = [(p[0], p[1], p[2]) for p in live_params]
        assert snapshot_named == live_named, f"{name}.__init__ drifted: {live_named} != {snapshot_named}"
        for snap_param, live_param in zip(snapshot_params, live_params, strict=True):
            if snap_param[3] is not None:
                assert snap_param[3] == live_param[3], f"{name}.__init__({snap_param[0]}) annotation drifted"


@_NEEDS_THE_SNAPSHOT
def test_the_error_module_exports_the_snapshot_list_and_enum() -> None:
    """``errors.__all__`` adds the reason enum to the snapshot's exports."""
    tree = ast.parse(ERRORS_PYI.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "__all__" for t in node.targets):
            listed = [ast.literal_eval(element) for element in cast("ast.List", node.value).elts]
            assert set(listed) | NON_EXCEPTION_EXPORTS == set(errors.__all__)
            return
    pytest.fail("the snapshot carries no __all__ to compare against")
