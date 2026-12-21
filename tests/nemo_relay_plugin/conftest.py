"""Collection guard for the NeMo Relay plugin tests.

NeMo Relay publishes no wheel for Intel macOS, so the `nemo-relay` dependency group
installs the plugin on every other platform only. These test modules import
`temporalio.nemo_relay` at module load, which would raise `ImportError` during
collection on Intel macOS, or in an environment synced without the group, and fail
the whole session.

`collect_ignore_glob` is evaluated before any test module is imported, so it skips
these files when the plugin is unavailable. The guard does a real import rather than
`find_spec`, because the package can exist on disk while its runtime dependencies do
not. When the guard is active, `pytest_report_header` says so in the pytest header.
"""

collect_ignore_glob: list[str] = []

try:
    import temporalio.nemo_relay  # noqa: F401
except ImportError:
    collect_ignore_glob = ["*_test.py"]


def pytest_report_header(config) -> str | None:
    """Make the guard visible in the pytest header instead of silent."""
    if collect_ignore_glob:
        return (
            "nemo_relay_plugin: temporalio.nemo_relay not importable on this "
            "platform/environment; sample tests NOT collected "
            "(see tests/nemo_relay_plugin/conftest.py)"
        )
    return None
