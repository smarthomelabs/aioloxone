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

pytest_plugins = ["aioloxone.testing.pytest_plugin"]
