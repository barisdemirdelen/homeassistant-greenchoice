"""Test config flow for Greenchoice integration."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.const import CONF_EMAIL, CONF_NAME, CONF_PASSWORD
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.greenchoice.api import ApiError
from custom_components.greenchoice.auth import InvalidCredentialsError, LoginError
from custom_components.greenchoice.config_flow import GreenchoiceConfigFlow
from custom_components.greenchoice.const import (
    CONF_AGREEMENT_ID,
    CONF_CUSTOMER_NUMBER,
    CONF_PROFILE,
    DOMAIN,
)
from custom_components.greenchoice.model import Account


@pytest.fixture
def mock_profiles(account_response):
    return Account.model_validate(account_response).profiles


@pytest.fixture
def flow(hass):
    flow = GreenchoiceConfigFlow()
    flow.hass = hass
    return flow


@pytest.mark.asyncio
async def test_form_user_step(flow, mock_api):
    """Test the initial user step shows the form."""
    mock_api(has_gas=True, has_rates=True)

    result = await flow.async_step_user()

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {}


@pytest.mark.asyncio
async def test_form_user_step_success(flow, mock_api):
    """Test successful authentication moves to profile step."""
    mock_api(has_gas=True, has_rates=True)

    result = await flow.async_step_user(
        {CONF_EMAIL: "test@example.com", CONF_PASSWORD: "password123"}
    )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "profile"
    assert flow.email == "test@example.com"
    assert flow.password == "password123"
    assert len(flow.profiles) == 2


@pytest.mark.asyncio
async def test_form_user_step_no_profiles(flow, mock_api):
    """Test error when no profiles are found."""
    mock_api(has_profiles=False)

    result = await flow.async_step_user(
        {CONF_EMAIL: "test@example.com", CONF_PASSWORD: "password123"}
    )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "no_profiles"}


@pytest.mark.asyncio
async def test_form_user_step_cannot_connect(flow):
    """Test error when connection fails."""

    with patch("custom_components.greenchoice.config_flow.GreenchoiceApi") as mock_api:
        mock_instance = AsyncMock()
        mock_instance.get_profiles.side_effect = ApiError("(TEST) Connection error")
        mock_api.return_value = mock_instance

        result = await flow.async_step_user(
            {CONF_EMAIL: "test@example.com", CONF_PASSWORD: "password123"}
        )

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "cannot_connect"}


def _login(side_effect=None):
    """Stub the login itself: *side_effect* is what Greenchoice answers."""
    return patch(
        "custom_components.greenchoice.auth.Auth.refresh_session",
        new=AsyncMock(side_effect=side_effect),
    )


async def test_form_user_step_invalid_credentials(flow):
    with _login(InvalidCredentialsError("refused")):
        result = await flow.async_step_user(
            {CONF_EMAIL: "test@example.com", CONF_PASSWORD: "wrong"}
        )

    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "invalid_auth"}


async def test_reauth_replaces_only_the_password(
    recorder_mock, hass, enable_custom_integrations
):
    """Asked once, refused, unreachable, then accepted and stored."""
    data = {
        CONF_NAME: "My Home",
        CONF_EMAIL: "test@example.com",
        CONF_PASSWORD: "old-password",
        CONF_CUSTOMER_NUMBER: 2222,
        CONF_AGREEMENT_ID: 1111,
    }
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)

    result = await entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    schema = result["data_schema"]
    assert schema is not None
    assert set(schema.schema) == {CONF_PASSWORD}
    placeholders = result["description_placeholders"] or {}
    assert placeholders[CONF_EMAIL] == "test@example.com"

    for failure, error in (
        (InvalidCredentialsError("refused"), "invalid_auth"),
        (LoginError("Authentication failed: 500"), "cannot_connect"),
    ):
        with _login(failure):
            result = await hass.config_entries.flow.async_configure(
                result["flow_id"], {CONF_PASSWORD: "still-wrong"}
            )
        assert result["step_id"] == "reauth_confirm"
        assert result["errors"] == {"base": error}
        assert entry.data == data

    with (
        _login(),
        patch("custom_components.greenchoice.async_setup_entry", return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_PASSWORD: "new-password"}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data == {**data, CONF_PASSWORD: "new-password"}


@pytest.mark.asyncio
async def test_profile_step_shows_form(flow, mock_profiles):
    """Test profile selection step shows the form."""
    flow.email = "test@example.com"
    flow.password = "password123"
    flow.profiles = mock_profiles

    result = await flow.async_step_profile()

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "profile"
    assert result["errors"] == {}


@pytest.mark.asyncio
async def test_profile_step_creates_entry(flow, mock_profiles):
    """Test successful profile selection creates entry."""
    flow.email = "test@example.com"
    flow.password = "password123"
    flow.profiles = mock_profiles

    result = await flow.async_step_profile(
        {CONF_PROFILE: "2222_1111", "name": "My Home"}
    )

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Greenchoice (My Home)"
    assert result["data"] == {
        "name": "My Home",
        CONF_EMAIL: "test@example.com",
        CONF_PASSWORD: "password123",
        CONF_CUSTOMER_NUMBER: 2222,
        CONF_AGREEMENT_ID: 1111,
    }


@pytest.mark.asyncio
async def test_profile_step_creates_entry_without_custom_name(flow, mock_profiles):
    """Test profile selection uses address when no custom name provided."""
    flow.email = "test@example.com"
    flow.password = "password123"
    flow.profiles = mock_profiles

    result = await flow.async_step_profile({CONF_PROFILE: "2222_1111"})

    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["title"] == "Greenchoice (Address Street 1 1234AB City (1111))"


@pytest.mark.asyncio
async def test_profile_step_invalid_profile(flow, mock_profiles):
    """Test error when invalid profile is selected."""
    flow.email = "test@example.com"
    flow.password = "password123"
    flow.profiles = mock_profiles

    result = await flow.async_step_profile({CONF_PROFILE: "invalid_key"})

    assert result["type"] == FlowResultType.FORM
    assert result["step_id"] == "profile"
    assert result["errors"] == {"base": "invalid_profile"}


def test_get_profile_key(mock_profiles):
    """Test profile key generation."""
    flow = GreenchoiceConfigFlow()

    key = flow._get_profile_key(mock_profiles[0])

    assert key == "2222_1111"
