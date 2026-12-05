"""Shared test fixtures for isolated Home Assistant integration tests."""

import pytest
import pytest_socket
from homeassistant.auth.const import GROUP_ID_USER
from homeassistant.auth.models import Credentials
from pytest_homeassistant_custom_component.common import CLIENT_ID, MockUser


@pytest.fixture
async def hass_standard_access_token(hass, local_auth):
    """Provide an authenticated non-admin user with HA control permissions."""
    group = await hass.auth.async_get_group(GROUP_ID_USER)
    user = MockUser(groups=[group]).add_to_hass(hass)
    credential = Credentials(
        id="mock-standard-credential-id",
        auth_provider_type="homeassistant",
        auth_provider_id=None,
        data={"username": "standard"},
        is_new=False,
    )
    user.credentials.append(credential)
    token = await hass.auth.async_create_refresh_token(user, CLIENT_ID, credential=credential)
    return hass.auth.async_create_access_token(token)


@pytest.fixture(autouse=True)
def enable_sockets_for_explicitly_marked_tests(request):
    """Re-enable sockets after HA's setup hook, but only for opted-in tests."""
    if request.node.get_closest_marker("enable_socket"):
        pytest_socket.enable_socket()
        yield
        pytest_socket.disable_socket(allow_unix_socket=True)
        return
    yield
