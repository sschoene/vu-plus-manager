"""Shared test fixtures for isolated Home Assistant integration tests."""

import pytest
import pytest_socket


@pytest.fixture(autouse=True)
def enable_sockets_for_explicitly_marked_tests(request):
    """Re-enable sockets after HA's setup hook, but only for opted-in tests."""
    if request.node.get_closest_marker("enable_socket"):
        pytest_socket.enable_socket()
        yield
        pytest_socket.disable_socket(allow_unix_socket=True)
        return
    yield
