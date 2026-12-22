"""External API degradation tests for Overseerr integration."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from integrations.overseerr_integration import call_overseerr, call_overseerr_api


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [5, "5"])
async def test_approval_accepts_completed_request_status(status):
    with patch(
        "integrations.overseerr_integration.call_overseerr_api",
        new=AsyncMock(return_value={"status": status}),
    ) as api:
        await call_overseerr("123", "approve")

    api.assert_awaited_once_with("/api/v1/request/123/approve")


@pytest.mark.asyncio
async def test_approval_accepts_completed_status_from_followup_get():
    with patch(
        "integrations.overseerr_integration.call_overseerr_api",
        new=AsyncMock(side_effect=[{}, {"status": 5}]),
    ) as api:
        await call_overseerr("123", "approve")

    assert api.await_count == 2
    api.assert_any_await("/api/v1/request/123/approve")
    api.assert_any_await("/api/v1/request/123", method="GET")


@pytest.mark.asyncio
@pytest.mark.parametrize(("action", "status"), [("decline", 5), ("approve", 1), ("approve", 4)])
async def test_request_action_rejects_unconfirmed_status(action, status):
    with patch(
        "integrations.overseerr_integration.call_overseerr_api",
        new=AsyncMock(return_value={"status": status}),
    ):
        with pytest.raises(Exception, match=f"last known status={status}"):
            await call_overseerr("123", action)


@pytest.mark.asyncio
async def test_call_overseerr_api_raises_on_upstream_http_error():
    response = MagicMock(status=503)
    response.text = AsyncMock(return_value="upstream unavailable")
    request_context = MagicMock()
    request_context.__aenter__ = AsyncMock(return_value=response)
    request_context.__aexit__ = AsyncMock(return_value=None)

    session = MagicMock()
    session.post.return_value = request_context
    session.close.return_value = None

    with patch("integrations.overseerr_integration.aiohttp.ClientSession", return_value=session):
        with pytest.raises(Exception, match="Overseerr API error 503"):
            await call_overseerr_api("/api/v1/request")

    session.close.assert_called_once()
    response.text.assert_not_awaited()


@pytest.mark.asyncio
async def test_call_overseerr_api_propagates_timeout_and_closes_session():
    session = MagicMock()
    session.post.side_effect = asyncio.TimeoutError()
    session.close.return_value = None

    with patch("integrations.overseerr_integration.aiohttp.ClientSession", return_value=session):
        with pytest.raises(asyncio.TimeoutError):
            await call_overseerr_api("/api/v1/request")

    session.close.assert_called_once()


@pytest.mark.asyncio
async def test_call_overseerr_api_propagates_client_error_and_closes_session():
    session = MagicMock()
    session.post.side_effect = aiohttp.ClientConnectionError("connection refused")
    session.close.return_value = None

    with patch("integrations.overseerr_integration.aiohttp.ClientSession", return_value=session):
        with pytest.raises(aiohttp.ClientConnectionError):
            await call_overseerr_api("/api/v1/request")

    session.close.assert_called_once()
