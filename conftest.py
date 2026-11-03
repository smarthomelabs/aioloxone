"""Repository-wide pytest configuration that has to live at the root.

Two things here, both about the shipped fake-Miniserver fixtures:

``aioloxone.testing.pytest_plugin`` is registered as a ``pytest11`` entry point,
so a *consumer* gets ``fake_miniserver`` by installing the library.  For this
repository's own suite that early import is wrong for two reasons: the suite
must load the fixtures the way its own code does rather than through package
metadata, and an entry-point plugin is imported before ``pytest-cov`` starts
measuring, which would report the whole testing package as never executed.
``-p no:aioloxone`` (in ``addopts``) switches the auto-load off here; loading
the plugin from this file keeps the fixtures and the coverage honest, and
``tests/testing/test_plugin.py`` still asserts the entry point is registered.
"""

import os

# The fast-tests hook runs this suite inside a `git commit`, and git exports
# GIT_DIR and friends to hook processes — GIT_DIR absolute inside a linked
# worktree. Several tests spawn their own scratch repositories
# (tests/provenance/** builds one and commits in it); with the ambient plumbing
# inherited, those scratch commands act on the repository under commit instead:
# they fire its installed hooks against a directory holding no config, and a
# `git add -A` rewrites its index. Nothing in the suite needs the ambient
# plumbing — every git is either rooted by cwd or pointed somewhere with -C —
# so drop it before any test builds an environment out of `os.environ`.
for _plumbing in (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
    "GIT_PREFIX",
):
    os.environ.pop(_plumbing, None)

pytest_plugins = ["aioloxone.testing.pytest_plugin"]
