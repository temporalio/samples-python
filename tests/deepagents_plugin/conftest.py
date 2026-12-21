"""Collection guard for the Deep Agents plugin tests.

The plugin ships as the standalone `temporalio-deepagents` package, which
the `deepagents` dependency group installs on Python >= 3.11.
These test modules import `temporalio.deepagents` at module load,
which would raise `ImportError` during collection whenever the plugin's
runtime deps are absent — an interpreter below 3.11 (where the group
resolves to nothing) or an environment synced without the group — failing
the whole session.

A module-level `pytest.mark.skipif` cannot help here: the mark is only read
*after* the module is imported, so the import error fires first. `collect_ignore`
is evaluated before any test module is imported, so it skips these files
cleanly when the plugin is unavailable while still running them on any
3.11+ environment synced with the group — the canonical CI run included.

The guard performs a real (guarded) import rather than `find_spec`: the
subpackage can exist on disk while its runtime deps do not — e.g. the
standalone plugin installed without its dependencies — and
only an actual import proves the test modules can load. The version check
runs first so the import is never attempted on interpreters the plugin does
not support. When the guard is active, `pytest_report_header` announces it
so the non-collection is visible in CI output rather than silent.
"""

import sys

collect_ignore_glob: list[str] = []
collect_ignore: list[str] = []

_plugin_available = False
if sys.version_info >= (3, 11):
    try:
        import temporalio.deepagents  # noqa: F401

        _plugin_available = True
    except ImportError:
        _plugin_available = False

if not _plugin_available:
    collect_ignore_glob = ["*_test.py"]

else:
    try:
        import moto  # noqa: F401
    except ImportError:
        collect_ignore = ["external_storage_test.py"]


def pytest_report_header(config) -> str | None:
    """Make the guard visible in the pytest header instead of silent."""
    if collect_ignore_glob:
        return (
            "deepagents_plugin: temporalio.deepagents not importable "
            "on this interpreter/environment; sample tests NOT collected "
            "(see tests/deepagents_plugin/conftest.py)"
        )
    if collect_ignore:
        return "deepagents_plugin: moto not importable; external-storage tests NOT collected"
    return None
