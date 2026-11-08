"""Tests for the provenance similarity scanner (``scripts/provenance/similarity.py``).

The golden fixtures under ``golden/`` carry the proof in both directions: a
renamed copy of the reference function is flagged by the shape pass, and an
independently written implementation of the same behaviour is not. Two further
tests keep those two honest — all three fixtures must agree on the same bytes (a
file cannot pass the gate by being broken), and a verbatim copy must score 100 %
(a corpus that matched nothing would pass the renamed copy too).

The reference corpus here is built from a throwaway git repository holding
``golden/reference_impl.py``, so the corpus machinery — ref parsing, ``git
ls-tree``/``git show`` extraction, the fingerprint cache — runs for real against
something that is not the reference project.
"""

from __future__ import annotations

import importlib.util
import json
import struct
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from git_env import GIT_REPO_ENV, git_identity, isolated_env

if TYPE_CHECKING:
    from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "provenance" / "similarity.py"
GOLDEN = Path(__file__).resolve().parent / "golden"
ALLOWLIST = REPO_ROOT / "scripts" / "provenance" / "allowlist.toml"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("provenance_similarity", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # dataclass(slots=True) resolves through sys.modules on 3.14+.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


similarity = _load_script()


@pytest.fixture(autouse=True)
def _without_the_callers_git_context(monkeypatch: pytest.MonkeyPatch) -> None:
    """Read the fixture corpus from the fixture repository, not the caller's.

    ``similarity.build_corpus`` shells out to ``git ls-tree``/``git show`` and
    inherits this process's environment. A hook manager exports ``GIT_DIR``, so
    without the scrub those reads resolve against the repository that is
    committing — an empty corpus and a red suite, and a corpus that is silently
    the wrong tree.
    """
    for name in GIT_REPO_ENV:
        monkeypatch.delenv(name, raising=False)


def _golden(name: str) -> str:
    return (GOLDEN / name).read_text(encoding="utf-8")


def _git(repo: Path, *args: str) -> None:
    """Run git in *repo* with an identity of its own and no user config.

    No enclosing-repository pointer is inherited (``git_env``): the hook that
    runs this suite exports ``GIT_DIR``, and ``git add`` would otherwise stage
    this fixture into the caller's index. ``core.hooksPath=/dev/null`` keeps a
    hook installed in this repository from firing inside the temp repo; only
    temp calls carry it, real commits here always run the owner's hook
    (WP-F.8 review round 1).
    """
    env = isolated_env(**git_identity(repo))
    subprocess.run(
        ["git", "-c", "core.hooksPath=/dev/null", *args],  # noqa: S607 - git from PATH
        cwd=repo,
        env=env,
        check=True,
    )


def _corpus_from_text(source: str = "", name: str = "reference_impl.py") -> Any:
    """Build an in-memory corpus of one source, for the unit tests."""
    text = source or _golden("reference_impl.py")
    passes = {
        pass_name: {
            gram.fp: f"golden:{name}"
            for gram in similarity.winnow(
                similarity.grams_for(similarity.tokenise(text, pass_name), pass_name=pass_name)
            )
        }
        for pass_name in similarity.PASSES
    }
    return similarity.Corpus(passes=passes, files=(f"golden:{name}",), refs=(("golden", "0" * 40),))


def _corpus_from_repo(repo: Path, *, directory: Path, offline: bool = False) -> Any:
    return similarity.build_corpus(
        [similarity.parse_ref_spec(f"golden={repo}@HEAD:reference_impl.py")], directory=directory, offline=offline
    )


def _scan(source: str, corpus: Any, pass_name: str, entries: tuple[Any, ...] = ()) -> Any:
    return similarity.scan_source(source, pass_name=pass_name, corpus=corpus, entries=entries)


# --------------------------------------------------------------------------- #
# the golden pair: the two directions of the proof
# --------------------------------------------------------------------------- #


def test_renamed_copy_is_flagged_by_the_shape_pass(corpus_cache: Path, reference_repository: Path) -> None:
    """A rename-only copy is invisible to the exact pass and obvious to the shape pass."""
    corpus = _corpus_from_repo(reference_repository, directory=corpus_cache)
    entries = similarity.load_allowlist(ALLOWLIST)
    exact = _scan(_golden("renamed_copy.py"), corpus, similarity.EXACT, entries)
    shape = _scan(_golden("renamed_copy.py"), corpus, similarity.SHAPE, entries)
    assert exact.hits == 0, "the renamed copy must not match on tokens as written"
    assert shape.percent > similarity.SHARE_MAX[similarity.SHAPE]
    assert shape.violated
    assert shape.lines, "a flag has to say which lines matched"


def test_independent_implementation_passes(corpus_cache: Path, reference_repository: Path) -> None:
    """Same behaviour, written differently, is not a hit: this is not a behaviour detector."""
    corpus = _corpus_from_repo(reference_repository, directory=corpus_cache)
    entries = similarity.load_allowlist(ALLOWLIST)
    for pass_name in similarity.PASSES:
        result = _scan(_golden("independent_impl.py"), corpus, pass_name, entries)
        assert not result.violated, f"{pass_name} flagged an independent implementation at {result.percent:.2f} %"


def test_fixtures_agree_on_the_same_bytes() -> None:
    """All three fixtures decode the same payload to the same answer.

    Without this, ``test_independent_implementation_passes`` could be satisfied
    by a file that does not implement the behaviour at all.
    """
    modules = {
        name: _load(GOLDEN / f"{name}.py", name) for name in ("reference_impl", "renamed_copy", "independent_impl")
    }
    payload = b"LLPP" + struct.pack("<I", 2)
    payload += b"alpha".ljust(16, b"\x00") + struct.pack("<d", 1.5) + struct.pack("<I", 7)
    payload += b"b".ljust(16, b"\x00") + struct.pack("<d", -2.25) + struct.pack("<I", 3)

    decoded = modules["reference_impl"].read_records(payload)
    assert modules["renamed_copy"].parse_stream(payload) == decoded
    assert modules["independent_impl"].read_table(payload) == decoded
    assert (
        modules["reference_impl"].summarise(decoded)
        == modules["renamed_copy"].render(decoded)
        == modules["independent_impl"].report(decoded)
    )
    assert decoded == {"alpha": (7, 1.5), "b": (3, -2.25)}

    duplicates = (
        b"LLPP" + struct.pack("<I", 2) + (b"a".ljust(16, b"\x00") + struct.pack("<d", 1.0) + struct.pack("<I", 1)) * 2
    )
    for bad in (
        b"sho",
        b"LLPP" + struct.pack("<I", 5000) + b"x" * 28,
        b"LLPP" + struct.pack("<I", 3) + b"x" * 28,
        duplicates,
    ):
        for name in ("reference_impl", "renamed_copy", "independent_impl"):
            reader = (
                modules[name].read_records
                if name == "reference_impl"
                else getattr(modules[name], "parse_stream" if name == "renamed_copy" else "read_table")
            )
            with pytest.raises(ValueError, match=r"\w"):
                reader(bad)


def test_verbatim_copy_scores_full_exact_share(corpus_cache: Path, reference_repository: Path) -> None:
    """A file identical to the corpus scores 100 % exact: the detector does detect."""
    corpus = _corpus_from_repo(reference_repository, directory=corpus_cache)
    result = _scan(_golden("reference_impl.py"), corpus, similarity.EXACT)
    assert result.share == pytest.approx(1.0)
    assert result.violated


def _load(path: Path, name: str) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def corpus_cache(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("provenance-cache")


@pytest.fixture(scope="module")
def reference_repository(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A git repository holding only ``golden/reference_impl.py`` at HEAD."""
    repo = tmp_path_factory.mktemp("reference-repo")
    (repo / "reference_impl.py").write_text(_golden("reference_impl.py"), encoding="utf-8")
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "reference")
    return repo


# --------------------------------------------------------------------------- #
# tokenising
# --------------------------------------------------------------------------- #


def test_tokenise_drops_comments_docstrings_and_layout() -> None:
    source = '"""Module doc."""\n\nimport os  # comment\n\n\ndef f(x):\n    """Function doc."""\n    return x\n'
    tokens = similarity.tokenise(source, similarity.EXACT)
    assert [token.text for token in tokens] == ["import", "os", "def", "f", "(", "x", ")", ":", "return", "x"]
    assert [token.line for token in tokens] == [3, 3, 6, 6, 6, 6, 6, 6, 8, 8]


def test_shape_pass_normalises_names_strings_and_numbers() -> None:
    source = "def compute(limit):\n    return {'a': 12} if limit else None\n"
    exact = [token.text for token in similarity.tokenise(source, similarity.EXACT)]
    shape = [token.text for token in similarity.tokenise(source, similarity.SHAPE)]
    assert exact[:4] == ["def", "compute", "(", "limit"]
    assert shape[:4] == ["def", "N", "(", "N"]
    assert "S" in shape
    assert "#" in shape
    assert "None" in shape, "keywords stay: they are structure, not a name"


def test_tokenise_reports_unparsable_source() -> None:
    with pytest.raises(similarity.ScanError, match="cannot tokenise"):
        similarity.tokenise("def broken(:\n    pass\n", similarity.EXACT)


def test_docstring_positions_cover_module_class_and_method() -> None:
    source = (
        '"""Module."""\n\n\nclass C:\n    """Class."""\n\n    def m(self):\n        """Method."""\n        return 1\n'
    )
    assert similarity.docstring_positions(source) == {(1, 0), (5, 4), (8, 8)}


# --------------------------------------------------------------------------- #
# fingerprinting and winnowing
# --------------------------------------------------------------------------- #


def test_fingerprint_is_stable_and_sensitive() -> None:
    assert similarity.fingerprint(["a", "b"]) == similarity.fingerprint(["a", "b"])
    assert similarity.fingerprint(["a", "b"]) != similarity.fingerprint(["a", "b", "c"])
    assert similarity.fingerprint(["a", "b"]) != similarity.fingerprint(["ab"])
    assert 0 <= similarity.fingerprint(["x"]) < 2**64


def test_grams_need_a_full_window_and_report_their_span() -> None:
    short = similarity.tokenise("a = 1\nb = 2\n", similarity.EXACT)
    assert similarity.grams_for(short, pass_name=similarity.EXACT) == []
    tokens = similarity.tokenise(f"x = [{', '.join(str(n) for n in range(1, 31))}]\n", similarity.EXACT)
    grams = similarity.grams_for(tokens, pass_name=similarity.EXACT)
    size = similarity.GRAM_LENGTH[similarity.EXACT]
    assert len(grams) == len(tokens) - size + 1
    assert grams[0].start == 0
    assert grams[0].end == size - 1
    assert grams[0].first_line == grams[0].last_line == 1


def test_winnowing_keeps_one_minimum_per_window_and_survives_an_insert() -> None:
    source = _golden("reference_impl.py")
    grams = similarity.grams_for(similarity.tokenise(source, similarity.EXACT), pass_name=similarity.EXACT)
    selected = similarity.winnow(grams)
    assert 0 < len(selected) < len(grams)
    assert len({gram.fp for gram in selected}) == len(selected), "a fingerprint is emitted once"
    assert {gram.fp for gram in selected} <= {gram.fp for gram in grams}

    inserted = source.replace("import struct", "import struct\nimport math")
    after = similarity.winnow(
        similarity.grams_for(similarity.tokenise(inserted, similarity.EXACT), pass_name=similarity.EXACT)
    )
    assert len(after) >= len(selected) - 1, "one inserted line must not reset the selection"


def test_winnowing_handles_short_sequences_and_rejects_a_bad_window() -> None:
    tokens = similarity.tokenise(f"x = [{', '.join(str(n) for n in range(1, 31))}]", similarity.EXACT)
    grams = similarity.grams_for(tokens, pass_name=similarity.EXACT)
    assert similarity.winnow([]) == []
    assert len(similarity.winnow(grams, window=10_000)) == 1, "a short sequence still yields its minimum"
    with pytest.raises(similarity.ScanError, match="window"):
        similarity.winnow(grams, window=0)


def test_masking_removes_only_overlapping_windows() -> None:
    tokens = similarity.tokenise("import os\nimport sys\nprint(os.sep, sys.path)\n", similarity.EXACT)
    spans = similarity.mask_spans(tokens, [("import", "os"), ("import", "sys")])
    assert len(spans) == 2
    grams = [similarity.Gram(fp=index, start=index, end=index + 1, first_line=1, last_line=1) for index in range(4)]
    assert similarity.drop_masked(grams, []) == grams
    assert [gram.start for gram in similarity.drop_masked(grams, [(0, 1)])] == [2, 3], "a gram touching the span goes"
    assert similarity.drop_masked(grams, [(0, 3)]) == [], "every gram overlaps the long span"
    assert similarity.mask_spans(tokens, [()]) == []
    assert similarity.mask_spans(tokens, [tuple(["z"] * 400)]) == []


def test_line_ranges_merge_neighbours() -> None:
    gram = similarity.Gram
    ranges = similarity.line_ranges(
        [
            gram(fp=1, start=0, end=1, first_line=9, last_line=11),
            gram(fp=2, start=1, end=2, first_line=10, last_line=12),
            gram(fp=3, start=2, end=3, first_line=40, last_line=40),
        ]
    )
    assert ranges == ((9, 12), (40, 40))
    assert similarity.line_ranges([]) == ()


# --------------------------------------------------------------------------- #
# thresholds
# --------------------------------------------------------------------------- #


def _pass_result(pass_name: str, hits: int, grams: int) -> Any:
    return similarity.PassResult(pass_name=pass_name, grams=grams, hits=hits, share=hits / grams, lines=(), sources=())


def test_thresholds_are_zero_exact_and_one_percent_shape() -> None:
    assert similarity.SHARE_MAX == {similarity.EXACT: 0.0, similarity.SHAPE: 0.01}
    assert similarity.GRAM_LENGTH == {similarity.EXACT: 20, similarity.SHAPE: 30}
    assert similarity.WINDOW == 8

    assert _pass_result(similarity.EXACT, 0, 100).violated is False
    assert _pass_result(similarity.EXACT, 1, 1000).violated is True, "any exact hit is a flag"
    assert _pass_result(similarity.SHAPE, 1, 100).violated is False, "exactly 1 % of shape is allowed"
    assert _pass_result(similarity.SHAPE, 2, 100).violated is True
    assert _pass_result(similarity.SHAPE, 1, 100).percent == pytest.approx(1.0)


def test_unscannable_file_is_never_a_flag() -> None:
    empty = {
        name: similarity.PassResult(pass_name=name, grams=0, hits=0, share=0.0, lines=(), sources=())
        for name in similarity.PASSES
    }
    result = similarity.FileResult(path="x.py", passes=tuple(empty.values()))
    assert result.violated is False
    assert result.scannable is False
    assert "nothing to compare" in similarity.format_result(result)
    assert "too short" in similarity.summary([result])
    assert result.pass_result(similarity.SHAPE) is empty[similarity.SHAPE]
    shape_only = similarity.FileResult(path="y.py", passes=(empty[similarity.SHAPE],))
    with pytest.raises(similarity.ScanError, match="no exact result"):
        shape_only.pass_result(similarity.EXACT)


def test_format_ranges_truncates_and_reports_sources() -> None:
    assert similarity.format_ranges([]) == "-"
    assert similarity.format_ranges([(3, 3), (9, 12)]) == "3, 9-12"
    assert "+3 more" in similarity.format_ranges([(n, n) for n in range(1, 10)], limit=6)
    row = similarity.format_result(
        similarity.FileResult(
            path="a.py",
            passes=(
                similarity.PassResult(pass_name=similarity.EXACT, grams=200, hits=0, share=0.0, lines=(), sources=()),
                similarity.PassResult(
                    pass_name=similarity.SHAPE,
                    grams=200,
                    hits=1,
                    share=0.005,
                    lines=((4, 6),),
                    sources=("x:b.py", "c.py", "d.py", "e.py"),
                ),
            ),
        )
    )
    assert "ok   a.py" in row, "1 % of shape is still ok"
    assert "reference: c.py, d.py, e.py (+1 more)" in row
    assert "4-6" in row


# --------------------------------------------------------------------------- #
# allow-list
# --------------------------------------------------------------------------- #


def test_shipped_allowlist_loads_masks_and_explains_itself() -> None:
    entries = similarity.load_allowlist(ALLOWLIST)
    assert entries, "the shipped allow-list is not empty"
    assert all(len(entry.reason) > 20 for entry in entries), "every entry carries a reason a reviewer can disagree with"
    corpus = _corpus_from_text()
    masked = _scan(_golden("renamed_copy.py"), corpus, similarity.SHAPE, entries)
    plain = _scan(_golden("renamed_copy.py"), corpus, similarity.SHAPE)
    assert masked.masked > 0, "at least one entry masks something in the fixtures"
    assert masked.hits < plain.hits, "masking has to reduce the hit count"


def _allowlist(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "allowlist.toml"
    path.write_text(body, encoding="utf-8")
    return path


def test_allowlist_rejects_a_snippet_that_is_too_short(tmp_path: Path) -> None:
    path = _allowlist(tmp_path, '[[allow]]\nid = "tiny"\nreason = "too short to be an excuse"\nsnippet = "import os"\n')
    with pytest.raises(similarity.ScanError, match="token"):
        similarity.load_allowlist(path)


def test_allowlist_rejects_a_drifting_fingerprint(tmp_path: Path) -> None:
    path = _allowlist(tmp_path, '[[allow]]\nid = "drift"\nreason = "not a real window"\nfingerprint = 12345\n')
    assert similarity.load_allowlist(path)[0].excuses(similarity.SHAPE) == frozenset({12345})
    path.write_text(
        f'[[allow]]\nid = "drift"\nreason = "not a real window"\npass = "{similarity.SHAPE}"\n'
        f'fingerprint = 12345\nshape = "{" ".join(["N"] * 30)}"\n',
        encoding="utf-8",
    )
    with pytest.raises(similarity.ScanError, match="does not hash"):
        similarity.load_allowlist(path)


def test_allowlist_checks_the_shape_length_against_the_pass(tmp_path: Path) -> None:
    texts = ["N"] * similarity.GRAM_LENGTH[similarity.EXACT]
    body = (
        f'[[allow]]\nid = "short"\nreason = "wrong pass for this length"\npass = "{similarity.SHAPE}"\n'
        f'fingerprint = {similarity.fingerprint(texts)}\nshape = "{" ".join(texts)}"\n'
    )
    with pytest.raises(similarity.ScanError, match="token"):
        similarity.load_allowlist(_allowlist(tmp_path, body))


def test_allowlist_accepts_a_verified_fingerprint_entry(tmp_path: Path) -> None:
    texts = ["N"] * similarity.GRAM_LENGTH[similarity.SHAPE]
    digest = similarity.fingerprint(texts)
    body = (
        f'[[allow]]\nid = "ok"\nreason = "a window a reviewer read and agreed is generic"\n'
        f'pass = "{similarity.SHAPE}"\nfingerprint = {digest}\nshape = "{" ".join(texts)}"\n'
    )
    entry = similarity.load_allowlist(_allowlist(tmp_path, body))[0]
    assert entry.excuses(similarity.SHAPE) == frozenset({digest})
    assert entry.excuses(similarity.EXACT) == frozenset()
    assert similarity.allowed_fingerprints([entry], similarity.SHAPE) == frozenset({digest})
    assert similarity.allowed_fingerprints([], similarity.SHAPE) == frozenset()


def test_allowlist_excuses_a_fingerprint_without_hiding_the_rest(tmp_path: Path) -> None:
    """An entry hides one window only: the hit count drops, it does not vanish."""
    corpus = _corpus_from_text()
    source = _golden("renamed_copy.py")
    grams = similarity.winnow(
        similarity.grams_for(similarity.tokenise(source, similarity.SHAPE), pass_name=similarity.SHAPE)
    )
    matched = [gram for gram in grams if gram.fp in corpus.owners(similarity.SHAPE)]
    one = similarity.load_allowlist(
        _allowlist(
            tmp_path,
            f'[[allow]]\nid = "one"\nreason = "excuse one window, named by its fingerprint"\n'
            f'pass = "{similarity.SHAPE}"\nfingerprint = {matched[0].fp}\n',
        )
    )
    result = similarity.scan_source(source, pass_name=similarity.SHAPE, corpus=corpus, entries=one)
    assert result.hits == len(matched) - 1
    assert result.excused == 1


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        ("not toml at all", "TOML"),
        ('[[allow]]\nid = "x"\nreason = "nothing given"\n', "snippet or a fingerprint|exactly one"),
        (
            '[[allow]]\nid = "x"\nreason = "both"\nsnippet = "import os\\nimport sys\\nimport json"\nfingerprint = 1\n',
            "exactly one",
        ),
        ('[[allow]]\nid = "x"\nreason = "wrong pass"\nfingerprint = 1\npass = "everything"\n', "pass must be"),
        ('[[allow]]\nreason = "nameless"\nfingerprint = 1\n', "'id'"),
        ("allow = 3\n", "list of tables"),
        ('[[allow]]\nid = "x"\nreason = "tokens must be text"\ntokens = 7\n', "string or a number"),
    ],
)
def test_allowlist_rejects_malformed_entries(tmp_path: Path, body: str, expected: str) -> None:
    with pytest.raises(similarity.ScanError, match=expected):
        similarity.load_allowlist(_allowlist(tmp_path, body))


def test_allowlist_file_missing_is_a_configuration_error(tmp_path: Path) -> None:
    with pytest.raises(similarity.ScanError, match="cannot read"):
        similarity.load_allowlist(tmp_path / "absent.toml")


def test_tokens_entry_masks_only_its_own_pass(tmp_path: Path) -> None:
    path = _allowlist(
        tmp_path,
        '[[allow]]\nid = "call"\nreason = "one call shape, in the shape pass only"\n'
        'pass = "shape"\ntokens = "N = N ( S ) N = N ( S )"\n',
    )
    entry = similarity.load_allowlist(path)[0]
    assert entry.masks(similarity.SHAPE) is True
    assert entry.masks(similarity.EXACT) is False
    assert entry.sequences[similarity.EXACT] == ()
    tokens = similarity.tokenise("a = b('c')\nd = e('f')\n", similarity.SHAPE)
    assert len(similarity.mask_spans(tokens, [entry.sequences[similarity.SHAPE]])) == 1
    assert similarity.mask_spans(tokens, [entry.sequences[similarity.EXACT]]) == []


# --------------------------------------------------------------------------- #
# references, cache, command line
# --------------------------------------------------------------------------- #


def test_ref_spec_parses_label_repo_rev_and_subpath() -> None:
    ref = similarity.parse_ref_spec("hist=/srv/repo@v1.2.3:pkg/deep")
    assert (ref.label, ref.rev, ref.subpath) == ("hist", "v1.2.3", "pkg/deep")
    assert ref.display == "hist@v1.2.3:pkg/deep"
    whole = similarity.parse_ref_spec("all=/srv/repo@HEAD")
    assert whole.subpath == ""
    assert whole.display == "all@HEAD:."
    assert whole.repo.name == "repo"


def test_ref_spec_rejects_nonsense() -> None:
    for spec in ("no-equals", "label=repo-no-at", "=repo@rev", "label=@rev", "label=repo@-r", "label=repo@two words"):
        with pytest.raises(similarity.ScanError, match=r"bad --ref"):
            similarity.parse_ref_spec(spec)


def test_corpus_is_cached_and_reusable_offline(reference_repository: Path, tmp_path: Path) -> None:
    directory = tmp_path / "cache"
    first = _corpus_from_repo(reference_repository, directory=directory)
    assert first.size > 0
    cached = sorted(directory.glob("*.json"))
    assert len(cached) == len(similarity.PASSES), "one fingerprint set per pass"
    text = "\n".join(path.read_text(encoding="utf-8") for path in cached)
    assert "def read_records" not in text, "the cache holds fingerprints, never source"
    again = _corpus_from_repo(reference_repository, directory=directory, offline=True)
    assert again.owners(similarity.EXACT) == first.owners(similarity.EXACT)
    assert (
        again.owner_of(next(iter(first.owners(similarity.EXACT))), pass_name=similarity.EXACT)
        == "golden:reference_impl.py"
    )
    assert again.owner_of(-1, pass_name=similarity.EXACT) == "unknown"
    assert again.refs[0][0].startswith("golden@HEAD")


def test_missing_cached_corpus_fails_offline(reference_repository: Path, tmp_path: Path) -> None:
    with pytest.raises(similarity.ScanError, match="offline"):
        _corpus_from_repo(reference_repository, directory=tmp_path / "cold", offline=True)


def test_unreadable_reference_is_reported(tmp_path: Path, corpus_cache: Path) -> None:
    with pytest.raises(similarity.ScanError, match="git"):
        similarity.build_corpus([similarity.parse_ref_spec(f"x={tmp_path}@HEAD:")], directory=corpus_cache)


def test_reference_without_python_files_is_an_error(tmp_path: Path, corpus_cache: Path) -> None:
    (tmp_path / "notes.txt").write_text("nothing to fingerprint", encoding="utf-8")
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "text only")
    with pytest.raises(similarity.ScanError, match="no Python files"):
        similarity.build_corpus([similarity.parse_ref_spec(f"x={tmp_path}@HEAD:")], directory=corpus_cache)


def test_target_files_skips_caches_and_keeps_python_only(tmp_path: Path) -> None:
    package = tmp_path / "pkg"
    (package / "__pycache__").mkdir(parents=True)
    (package / "a.py").write_text("x = 1\n", encoding="utf-8")
    (package / "notes.md").write_text("text\n", encoding="utf-8")
    (package / "__pycache__" / "a.cpython-313.pyc").write_bytes(b"\x00")
    assert [path.name for path in similarity.target_files([package])] == ["a.py"]
    assert similarity.target_files([package / "notes.md"]) == [package / "notes.md"]
    with pytest.raises(similarity.ScanError, match="neither a file nor a directory"):
        similarity.target_files([tmp_path / "absent"])


def _cli_args(reference_repository: Path, tmp_path: Path, target: Path, *extra: str) -> list[str]:
    return [
        "--ref",
        f"golden={reference_repository}@HEAD:reference_impl.py",
        "--cache-dir",
        str(tmp_path / "cache"),
        "--allowlist",
        str(ALLOWLIST),
        *extra,
        str(target),
    ]


def test_main_flags_a_renamed_copy_and_exits_one(
    reference_repository: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "renamed.py"
    target.write_text(_golden("renamed_copy.py"), encoding="utf-8")
    code = similarity.main(_cli_args(reference_repository, tmp_path, target, "--json", str(tmp_path / "report.json")))
    out = capsys.readouterr().out
    assert code == 1
    assert "FLAG" in out
    assert "renamed.py" in out
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    assert report["tool"].startswith("similarity/")
    assert report["thresholds"][similarity.EXACT] == 0.0
    assert report["files"][0]["violated"] is True
    assert report["files"][0]["passes"][similarity.SHAPE]["hits"] > 0
    assert report["refs"][0]["label"] == "golden"
    assert len(report["refs"][0]["resolved"]) == 40


def test_main_report_only_exits_zero_and_shows_shapes(
    reference_repository: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "renamed.py"
    target.write_text(_golden("renamed_copy.py"), encoding="utf-8")
    assert similarity.main(_cli_args(reference_repository, tmp_path, target, "--report-only", "--show-shapes")) == 0
    out = capsys.readouterr().out
    assert "fingerprint" in out, "--show-shapes prints the window a reviewer would allow-list"
    assert "tokens" in out


def test_main_without_reference_or_with_bad_input_exits_two(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert similarity.main([str(tmp_path)]) == 2
    assert "at least one reference" in capsys.readouterr().err
    assert similarity.main(["--ref", "broken-spec", str(tmp_path)]) == 2
    assert "bad --ref" in capsys.readouterr().err
    assert (
        similarity.main(["--ref", f"x={tmp_path}@HEAD:", "--allowlist", str(tmp_path / "gone.toml"), str(tmp_path)])
        == 2
    )
    assert "cannot read allow-list" in capsys.readouterr().err


def test_main_reports_a_file_that_is_too_short(
    reference_repository: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    target = tmp_path / "tiny.py"
    target.write_text("X = 1\n", encoding="utf-8")
    assert similarity.main(_cli_args(reference_repository, tmp_path, target, "--all-files")) == 0
    assert "too short" in capsys.readouterr().out


def test_main_reports_a_file_it_cannot_read(reference_repository: Path, tmp_path: Path) -> None:
    directory = tmp_path / "not-a-file.py"
    with pytest.raises(similarity.ScanError, match="cannot read"):
        similarity.scan_file(directory, corpus=_corpus_from_text())


def test_shape_report_skips_a_file_it_cannot_show(corpus_cache: Path) -> None:
    corpus = _corpus_from_text()
    entries = similarity.load_allowlist(ALLOWLIST)
    result = similarity.FileResult(
        path="gone.py",
        passes=tuple(_scan(_golden("renamed_copy.py"), corpus, name, entries) for name in similarity.PASSES),
    )
    assert (
        similarity.shape_report([Path("/nonexistent/gone.py")], result, corpus=corpus, entries=entries, root=None) == ""
    )
    assert similarity.hit_shapes(_golden("renamed_copy.py"), pass_name=similarity.SHAPE, corpus=corpus, entries=entries)


# --------------------------------------------------------------------------- #
# the interface mask (--mask-interface, WP-F.1)
# --------------------------------------------------------------------------- #

#: What a stubgen snapshot of the golden reference looks like: literals copied,
#: private names (``_LABEL``, ``_LIMIT``) absent, bodies gone. Hand-written here
#: so the test does not depend on a stubgen run.
_MASK_SNAPSHOT = """from __future__ import annotations
import struct

RECORD_SIZE = 28
IDENTIFIER_SIZE = 16
VALUE_OFFSET = 16
FLAG_OFFSET = 24
HEADER_SIZE = 8
COUNT_OFFSET = 4
MINIMUM_PAYLOAD = 8

def read_records(payload: bytes) -> dict[str, tuple[int, float]]: ...
def summarise(found: dict[str, tuple[int, float]]) -> str: ...
"""

#: A rebuild that kept the interface and nothing else: byte-identical public
#: declarations (what CG-5 obliges) plus new names of its own.
_INTERFACE_ONLY = """from __future__ import annotations
import struct

RECORD_SIZE = 28
IDENTIFIER_SIZE = 16
VALUE_OFFSET = 16
FLAG_OFFSET = 24
HEADER_SIZE = 8
COUNT_OFFSET = 4
MINIMUM_PAYLOAD = 8
VERSION = "1.0"


def read_records(payload: bytes) -> dict[str, tuple[int, float]]: ...


def summarise(found: dict[str, tuple[int, float]]) -> str: ...


def version() -> str:
    return VERSION


def parse_tag(tag: bytes) -> str:
    parts = tag.split(b"-")
    cleaned = [part.decode("ascii").strip() for part in parts if part]
    return ".".join(cleaned)
"""

#: The interface-only module with the original ``read_records`` body pasted
#: back: everything CG-5 allows, plus the behaviour R.3 must rebuild.
_WITH_PASTED_BODY = r"""from __future__ import annotations
import struct

RECORD_SIZE = 28
IDENTIFIER_SIZE = 16
VALUE_OFFSET = 16
FLAG_OFFSET = 24
HEADER_SIZE = 8
COUNT_OFFSET = 4
MINIMUM_PAYLOAD = 8
VERSION = "1.0"


def read_records(payload: bytes) -> dict[str, tuple[int, float]]:
    if len(payload) < MINIMUM_PAYLOAD:
        msg = f"payload too short: {len(payload)} bytes"
        raise ValueError(msg)
    count = struct.unpack_from("<I", payload, COUNT_OFFSET)[0]
    if count > 4096:
        msg = f"absurd record count: {count}"
        raise ValueError(msg)
    body = payload[HEADER_SIZE:]
    if len(body) < count * RECORD_SIZE:
        msg = f"truncated: want {count * RECORD_SIZE}, have {len(body)}"
        raise ValueError(msg)
    found: dict[str, tuple[int, float]] = {}
    for index in range(count):
        start = index * RECORD_SIZE
        identifier = body[start : start + IDENTIFIER_SIZE].rstrip(b"\x00").decode("ascii")
        value = struct.unpack_from("<d", body, start + VALUE_OFFSET)[0]
        flags = struct.unpack_from("<I", body, start + FLAG_OFFSET)[0]
        found[identifier] = (flags, value)
    return found


def summarise(found: dict[str, tuple[int, float]]) -> str: ...


def version() -> str:
    return VERSION


def parse_tag(tag: bytes) -> str:
    parts = tag.split(b"-")
    cleaned = [part.decode("ascii").strip() for part in parts if part]
    return ".".join(cleaned)
"""


def _interface_slice(snapshot_text: str = _MASK_SNAPSHOT) -> Any:
    return similarity.InterfaceSlice(
        names=similarity.snapshot_names(snapshot_text),
        pinned=similarity.pinned_statements(snapshot_text),
    )


def test_statement_key_ignores_quote_style_comments_and_layout() -> None:
    assert similarity.statement_key("A = 'idle'") == similarity.statement_key('A = "idle"  # state')
    assert similarity.statement_key("A = (\n  1,\n)") == similarity.statement_key("A = (1,)")
    assert similarity.statement_key("A = 1") != similarity.statement_key("A = 2")


def test_snapshot_pins_statements_but_never_a_signature_body() -> None:
    pinned = similarity.pinned_statements(_MASK_SNAPSHOT)
    assert similarity.statement_key("RECORD_SIZE = 28") in pinned
    assert similarity.statement_key("import struct") in pinned
    assert not any("def" in text for text in pinned), "signatures are masked by name, not pinned as text"


def test_interface_only_rebuild_passes_the_pre_rewrite_scan_with_the_mask() -> None:
    """The L-1 golden pair, half one: the interface CG-5 forces is not a flag."""
    corpus = _corpus_from_text()
    result = similarity.scan_source(
        _INTERFACE_ONLY, pass_name=similarity.EXACT, corpus=corpus, interface=_interface_slice()
    )
    assert result.scannable, "the additions keep the file long enough to compare"
    assert result.masked > 0, "the mask has to mask something"
    assert result.hits == 0, "keeping the interface byte-identical is not derivation"
    assert not result.violated


def test_interface_only_rebuild_fails_without_the_mask() -> None:
    """Non-vacuity of the golden pair, half two: without the mask the same file flags."""
    corpus = _corpus_from_text()
    result = similarity.scan_source(_INTERFACE_ONLY, pass_name=similarity.EXACT, corpus=corpus)
    assert result.violated, "the identical declarations must score above the exact threshold unmasked"


def test_mask_cannot_hide_a_pasted_body_even_when_it_reuses_snapshot_names() -> None:
    """The mask covers declarations; a body built only from snapshot names still counts."""
    corpus = _corpus_from_text()
    result = similarity.scan_source(
        _WITH_PASTED_BODY, pass_name=similarity.EXACT, corpus=corpus, interface=_interface_slice()
    )
    assert result.hits > 0, "the pasted body is the flag the mask must not swallow"
    assert result.violated
    body_start = next(
        number for number, line in enumerate(_WITH_PASTED_BODY.splitlines(), 1) if "if len(payload)" in line
    )
    assert all(first >= body_start for first, _ in result.lines), "every hit line is inside the pasted body"


def test_mask_never_reaches_into_a_function_body() -> None:
    """A body statement identical to a pinned declaration is still body, not interface."""
    source = _MASK_SNAPSHOT.replace(
        "def read_records(payload: bytes) -> dict[str, tuple[int, float]]: ...",
        "def read_records(payload: bytes) -> dict[str, tuple[int, float]]:\n    RECORD_SIZE = 28\n    return {}",
    )
    tokens = similarity.tokenise(source, similarity.EXACT)
    spans = similarity.interface_spans(source, _interface_slice(), tokens)
    body_line = next(number for number, line in enumerate(source.splitlines(), 1) if "return {}" in line)
    masked_lines = {token.line for index, token in enumerate(tokens) if any(a <= index <= b for a, b in spans)}
    assert body_line not in masked_lines


def test_mask_excludes_parameter_defaults() -> None:
    source = "def f(x: int = 17) -> int: ...\n"
    tokens = similarity.tokenise(source, similarity.EXACT)
    spans = similarity.interface_spans(source, _interface_slice(source), tokens)
    default_index = next(i for i, token in enumerate(tokens) if token.text == "17")
    assert not any(a <= default_index <= b for a, b in spans), "a default carries logic, not interface"


def test_load_interface_mask_maps_paths_by_suffix_and_refuses_empty_dirs(tmp_path: Path) -> None:
    snapshot = tmp_path / "aioloxone" / "protocol"
    snapshot.mkdir(parents=True)
    (snapshot / "framing.pyi").write_text(_MASK_SNAPSHOT, encoding="utf-8")
    mask = similarity.load_interface_mask(tmp_path)
    assert mask.interface_for(Path("work/checkout/src/aioloxone/protocol/framing.py")) is not None
    assert mask.interface_for(Path("tests/provenance/golden/reference_impl.py")) is None
    with pytest.raises(similarity.ScanError, match="does not exist"):
        similarity.load_interface_mask(tmp_path / "gone")
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(similarity.ScanError, match=r"holds no \.pyi"):
        similarity.load_interface_mask(empty)


def test_main_with_mask_passes_and_without_mask_fails(
    reference_repository: Path, corpus_cache: Path, tmp_path: Path
) -> None:
    """The L-1 acceptance in miniature through the CLI: mask on exits 0, mask off exits 1."""
    snapshot_dir = tmp_path / "snap"
    (snapshot_dir / "reference_impl_pkg").mkdir(parents=True)
    (snapshot_dir / "reference_impl_pkg" / "reference_impl.pyi").write_text(_MASK_SNAPSHOT, encoding="utf-8")
    target_dir = tmp_path / "lane" / "reference_impl_pkg"
    target_dir.mkdir(parents=True)
    target = target_dir / "reference_impl.py"
    target.write_text(_INTERFACE_ONLY, encoding="utf-8")
    base = ["--ref", f"golden={reference_repository}@HEAD:reference_impl.py", "--cache-dir", str(corpus_cache)]
    assert similarity.main([*base, "--mask-interface", str(snapshot_dir), str(target)]) == 0
    assert similarity.main([*base, str(target)]) == 1, "without the mask the interface itself flags"


# --------------------------------------------------------------------------- #
# --clean-baseline: a Clean file is judged on what changed since the pin (patch 28)
# --------------------------------------------------------------------------- #

#: A Clean harness module for the baseline repository: written for these tests,
#: shaped nothing like the golden reference, long enough for both windows.
_CLEAN_HARNESS = '''"""A Clean harness module: present at the pin, classed Clean there."""


def tally(rows: list[tuple[str, int]], floor: int) -> dict[str, int]:
    """Sum the counts per key, dropping rows under the floor."""
    out: dict[str, int] = {}
    for key, count in rows:
        if count < floor:
            continue
        out[key] = out.get(key, 0) + count
    return out


def widest(names: list[str]) -> str:
    """Return the longest name, the first one on a tie."""
    best = ""
    for name in names:
        if len(name) > len(best):
            best = name
    return best


def describe(rows: list[tuple[str, int]], floor: int) -> str:
    """Render the tally as one sorted line."""
    totals = tally(rows, floor)
    head = widest(list(totals))
    parts = [f"{key}={totals[key]}" for key in sorted(totals)]
    return head + ": " + ", ".join(parts)
'''

_AUDIT = """# Provenance audit

| file | class | package | exact / shape | cit | evidence |
|---|---|---|---|---|---|
| `src/pkg/clean.py` | Clean | A.2 (bootstrap) | 0.0 / 0.0 | 0 | none |
| `src/pkg/ported.py` | Ported | A.3 | 9.9 / 9.9 | 1 | a file:line citation |
"""


@pytest.fixture
def pin_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, str]:
    """A repository whose pin carries an audit, one Clean and one Ported file.

    The scan reads the baseline from the repository of the current directory,
    as ``run_gate.sh`` runs it, so the test changes into it.
    """
    repo = tmp_path / "repo"
    (repo / "src" / "pkg").mkdir(parents=True)
    (repo / "docs" / "provenance").mkdir(parents=True)
    (repo / "src" / "pkg" / "clean.py").write_text(_CLEAN_HARNESS, encoding="utf-8")
    (repo / "src" / "pkg" / "ported.py").write_text(_golden("reference_impl.py"), encoding="utf-8")
    (repo / "docs" / "provenance" / "AUDIT.md").write_text(_AUDIT, encoding="utf-8")
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "pin")
    pin = subprocess.run(
        ["git", "rev-parse", "HEAD"],  # noqa: S607 - git from PATH
        cwd=repo,
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    monkeypatch.chdir(repo)
    return repo, pin


def _pin_args(repo: Path, pin: str, tmp_path: Path, *extra: str) -> list[str]:
    return [
        "--ref",
        f"pre={repo}@{pin}:src",
        "--cache-dir",
        str(tmp_path / "cache"),
        "--allowlist",
        str(ALLOWLIST),
        "--json",
        str(tmp_path / "report.json"),
        *extra,
    ]


def _file_report(tmp_path: Path, path: str) -> dict[str, Any]:
    report = json.loads((tmp_path / "report.json").read_text(encoding="utf-8"))
    return next(item for item in report["files"] if item["path"] == path)


def test_clean_baseline_judges_an_untouched_clean_file_on_nothing(
    pin_repository: tuple[Path, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The R.3 false positive: a Clean file compared with its own pin copy.

    The control run without the option is the defect (100 % exact against
    itself); with the pin as baseline nothing changed, so nothing is judged.
    """
    repo, pin = pin_repository
    target = "src/pkg/clean.py"
    assert similarity.main(_pin_args(repo, pin, tmp_path, target)) == 1, "control: the self-match flags"
    assert _file_report(tmp_path, target)["passes"][similarity.EXACT]["share"] == pytest.approx(1.0)
    capsys.readouterr()

    assert similarity.main(_pin_args(repo, pin, tmp_path, "--clean-baseline", pin, target)) == 0
    out = capsys.readouterr().out
    assert "1 target file(s) judged on their changes only: src/pkg/clean.py" in out
    entry = _file_report(tmp_path, target)
    assert entry["clean_baseline"] == pin
    assert entry["passes"][similarity.EXACT]["grams"] == 0
    assert entry["passes"][similarity.EXACT]["inherited"] > 0


def test_clean_baseline_still_flags_a_paste_from_another_pre_rewrite_file(
    pin_repository: tuple[Path, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The abuse case: derived code pasted into a Clean file is judged in full.

    The paste is the golden *renamed* copy of the Ported file, so it is caught
    by the shape pass alone — inheritance never reaches a window the Clean
    version did not have.
    """
    repo, pin = pin_repository
    clean = repo / "src" / "pkg" / "clean.py"
    clean.write_text(_CLEAN_HARNESS + "\n\n" + _golden("renamed_copy.py"), encoding="utf-8")
    first_pasted = _CLEAN_HARNESS.count("\n") + 3
    assert similarity.main(_pin_args(repo, pin, tmp_path, "--clean-baseline", pin, "src/pkg/clean.py")) == 1
    out = capsys.readouterr().out
    assert "FLAG src/pkg/clean.py" in out
    shape = _file_report(tmp_path, "src/pkg/clean.py")["passes"][similarity.SHAPE]
    assert shape["share"] > similarity.SHARE_MAX[similarity.SHAPE]
    assert shape["reference"] == ["pre:src/pkg/ported.py"]
    assert all(first >= first_pasted for first, _ in shape["lines"]), "only the pasted lines are hits"


def test_clean_baseline_inherits_a_moved_and_renamed_clean_body(
    pin_repository: tuple[Path, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Adapting a Clean file — reordering it, renaming inside it — is not derivation.

    The pin here also holds a *Ported* twin of the Clean module (the R.3 case:
    ``tests/test_contract.py`` shares windows with the Ported
    ``tests/protocol/test_ll.py``), so the twin keeps every window in the
    corpus. Every line of the adapted version differs from the pin, yet each
    window it produces is one the Clean version already produced in the same
    pass: inherited, not a hit.
    """
    repo, _ = pin_repository
    (repo / "src" / "pkg" / "twin.py").write_text(_CLEAN_HARNESS, encoding="utf-8")
    audit = repo / "docs" / "provenance" / "AUDIT.md"
    audit.write_text(
        audit.read_text(encoding="utf-8") + "| `src/pkg/twin.py` | Ported | A.3 | 9.9 / 9.9 | 0 | none |\n",
        encoding="utf-8",
    )
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "a ported twin")
    pin = subprocess.run(
        ["git", "rev-parse", "HEAD"],  # noqa: S607 - git from PATH
        cwd=repo,
        env=isolated_env(),
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    blocks = _CLEAN_HARNESS.split("\n\n\n")
    adapted = "\n\n\n".join([blocks[0], blocks[3], blocks[2], blocks[1]])
    adapted = adapted.replace("rows", "entries").replace("floor", "minimum").replace("totals", "sums")
    (repo / "src" / "pkg" / "clean.py").write_text(adapted, encoding="utf-8")
    assert similarity.main(_pin_args(repo, pin, tmp_path, "src/pkg/clean.py")) == 1, "control: the shape pass sees it"
    capsys.readouterr()
    assert similarity.main(_pin_args(repo, pin, tmp_path, "--clean-baseline", pin, "src/pkg/clean.py")) == 0
    shape = _file_report(tmp_path, "src/pkg/clean.py")["passes"][similarity.SHAPE]
    assert shape["grams"] > 0, "the changed lines were judged"
    assert shape["baseline_excused"] > 0, "the twin's windows were found and inherited"
    assert shape["hits"] == 0


def test_clean_baseline_never_covers_a_file_the_pin_does_not_class_clean(
    pin_repository: tuple[Path, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Only the pin's own audit decides what is Clean, never the working tree's.

    A working-tree ``AUDIT.md`` that reclassifies the Ported file is what a
    judged process could write; the scan reads the classification from the
    baseline revision, so the untouched Ported file still flags in full.
    """
    repo, pin = pin_repository
    audit = repo / "docs" / "provenance" / "AUDIT.md"
    audit.write_text(audit.read_text(encoding="utf-8").replace("| Ported |", "| Clean |"), encoding="utf-8")
    assert similarity.main(_pin_args(repo, pin, tmp_path, "--clean-baseline", pin, "src/pkg/ported.py")) == 1
    out = capsys.readouterr().out
    assert "0 target file(s) judged on their changes only" in out
    entry = _file_report(tmp_path, "src/pkg/ported.py")
    assert entry["clean_baseline"] is None
    assert entry["passes"][similarity.EXACT]["share"] == pytest.approx(1.0)


def test_clean_baseline_without_an_audit_is_a_configuration_error(
    pin_repository: tuple[Path, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A baseline revision with no audit to read is exit 2, never a silent pass or full scan."""
    repo, pin = pin_repository
    _git(repo, "rm", "-q", "docs/provenance/AUDIT.md")
    _git(repo, "commit", "-q", "-m", "no audit")
    assert similarity.main(_pin_args(repo, pin, tmp_path, "--clean-baseline", "HEAD", "src/pkg/clean.py")) == 2
    assert "docs/provenance/AUDIT.md" in capsys.readouterr().err


def test_changed_lines_marks_edits_and_inserts_only() -> None:
    before = "a\nb\nc\nd\n"
    after = "a\nB\nc\nnew\nd\n"
    assert similarity.changed_lines(before, after) == frozenset({2, 4})
    assert similarity.changed_lines(before, before) == frozenset()


def test_clean_baseline_takes_the_clean_files_out_of_the_corpus_only(
    pin_repository: tuple[Path, str], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """A new file that reuses Clean pin code is not flagged; one that reuses Ported code is.

    The Clean files are what the lane build copies in (RUN-R.3), so they are no
    evidence in the prerewrite corpus — the derived files stay in it.
    """
    repo, pin = pin_repository
    (repo / "src" / "pkg" / "from_clean.py").write_text(_CLEAN_HARNESS, encoding="utf-8")
    (repo / "src" / "pkg" / "from_ported.py").write_text(_golden("renamed_copy.py"), encoding="utf-8")
    assert similarity.main(_pin_args(repo, pin, tmp_path, "src/pkg/from_clean.py")) == 1, "control"
    capsys.readouterr()
    assert similarity.main(_pin_args(repo, pin, tmp_path, "--clean-baseline", pin, "src/pkg/from_clean.py")) == 0
    capsys.readouterr()
    assert similarity.main(_pin_args(repo, pin, tmp_path, "--clean-baseline", pin, "src/pkg/from_ported.py")) == 1
    entry = _file_report(tmp_path, "src/pkg/from_ported.py")
    assert entry["clean_baseline"] is None, "a new path is never Clean"
    assert entry["passes"][similarity.SHAPE]["reference"] == ["pre:src/pkg/ported.py"]
