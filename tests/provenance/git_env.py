"""A subprocess environment that cannot see an enclosing git repository.

The provenance tests build throw-away repositories (a one-file reference
corpus, a corpus with a renamed copy) and run ``git init/add/commit`` in them.
``git`` also reads its target from the environment, and a **git hook exports
those variables**: ``prek`` and ``pre-commit`` both set ``GIT_DIR`` before
running a hook, and the pytest hook runs the whole suite. Inheriting it made
the fixture's ``git add -A`` stage the temporary directory into the
*developer's own index* — a normal ``git commit`` then died in the pytest hook
with the index rewritten to a tree of two synthetic files — and made
``git commit`` pick up the enclosing repository's hooks, so the fixture failed
with ``No prek.toml or .pre-commit-config.yaml found``.

The root cause is already handled for the whole suite: ``conftest.py`` drops
the inherited plumbing from ``os.environ`` at import time (``3354464``). This
helper is the per-fixture half that the conftest scrub does not cover, so a
scratch repository is isolated even when the ambient environment is clean:

* ``GIT_NAMESPACE`` and ``GIT_SPARSE_CHECKOUT``, which conftest leaves alone;
* :func:`git_identity`, which pins an author, an empty ``GIT_CONFIG_GLOBAL`` /
  ``GIT_CONFIG_SYSTEM`` and ``HOME``, so a scratch commit cannot pick up the
  developer's identity, aliases, GPG settings or global hooks.

Nothing in these tests wants the caller's repository context, so every
pointer to it is dropped and the identity/config overrides are set explicitly
by the caller.
"""

from __future__ import annotations

import os

#: Variables that point git at an enclosing repository, a staged index or an
#: alternate object store. Exported by git itself (`git hook` and hook scripts)
#: and by hook managers.
GIT_REPO_ENV: tuple[str, ...] = (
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


def isolated_env(**overrides: str) -> dict[str, str]:
    """Return the environment without any enclosing-repository pointer.

    *overrides* are applied last, so a test still sets its own identity,
    ``GIT_CONFIG_GLOBAL``/``GIT_CONFIG_SYSTEM`` (to ``os.devnull``) and
    ``HOME``.
    """
    env = {key: value for key, value in os.environ.items() if key not in GIT_REPO_ENV}
    env.update(overrides)
    return env


def git_identity(repo: object) -> dict[str, str]:
    """Return a throw-away identity and no user config, for a fixture repo *repo*."""
    return {
        "GIT_AUTHOR_NAME": "gate",
        "GIT_AUTHOR_EMAIL": "gate@example.invalid",
        "GIT_COMMITTER_NAME": "gate",
        "GIT_COMMITTER_EMAIL": "gate@example.invalid",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_SYSTEM": os.devnull,
        "HOME": str(repo),
    }
