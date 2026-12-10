"""Repository-wide pytest configuration that has to live at the root.

Two things here, both about the shipped fake-Miniserver fixtures:

``aioloxone.testing.pytest_plugin`` is not a ``pytest11`` entry point, so
installing the library never loads it into someone else's pytest run (finding
L-M19, WP-P.9): a consumer names the module in its own ``conftest.py``, and so
does this one.  Naming it is also what keeps the kit's coverage honest — the
plugin is imported after ``pytest-cov`` starts measuring, so
``tests/testing/test_plugin.py`` can read the shipped fixture code as executed.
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
