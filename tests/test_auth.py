"""Login outcomes, as Greenchoice's SSO answers them. None may leave a session open."""

import re

import pytest
from aioresponses import aioresponses

from custom_components.greenchoice.api import BASE_URL
from custom_components.greenchoice.auth import (
    Auth,
    InvalidCredentialsError,
    LoginError,
)

_SSO_URL = "https://sso.greenchoice.nl"


async def _login(**login_response) -> None:
    """Log in against an SSO that answers the password with *login_response*."""
    with aioresponses() as mocked:
        mocked.get(f"{_SSO_URL}/api/antiforgery", payload={"requestToken": "token"})
        mocked.get(re.compile(re.escape(BASE_URL)), body="")
        mocked.post(f"{_SSO_URL}/api/login", **login_response)
        auth = Auth(BASE_URL, "user@example.com", "hunter2")
        try:
            async with auth:
                pass
        finally:
            with pytest.raises(RuntimeError, match="not open"):
                _ = auth.session


async def test_refused_password_is_a_credentials_error():
    """The answer the live SSO gives to an unknown account or wrong password."""
    with pytest.raises(InvalidCredentialsError):
        await _login(
            payload={
                "redirectUri": None,
                "validationProblemDetails": {
                    "title": "One or more validation errors occurred.",
                    "errors": {"Credentials": ["Incorrect"]},
                },
            }
        )


@pytest.mark.parametrize(
    "login_response",
    [
        {"status": 400},
        {"status": 500},
        {"payload": {"redirectUri": None}},
        {
            "payload": {
                "redirectUri": None,
                "validationProblemDetails": {
                    "title": "One or more validation errors occurred.",
                    "errors": {"ReturnUrl": ["Invalid"]},
                },
            }
        },
    ],
    ids=["bad-request", "outage", "no-redirect", "other-validation-error"],
)
async def test_other_login_failures_do_not_blame_the_credentials(login_response):
    with pytest.raises(LoginError) as raised:
        await _login(**login_response)

    assert not isinstance(raised.value, InvalidCredentialsError)
