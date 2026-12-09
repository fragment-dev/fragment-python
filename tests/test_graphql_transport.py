"""The GraphQL request the clients send and how they read the response.

Offline: every request goes to an `httpx2.MockTransport`.
"""

import json
import subprocess
import sys
from typing import Any, Callable, Dict, List

import httpx2
import pytest
from pydantic import BaseModel, Field

from fragment.client.async_client import AsyncFragmentClient
from fragment.client.sync_client import SyncFragmentClient
from fragment.exceptions import (
    GraphQLClientGraphQLMultiError,
    GraphQLClientHttpError,
    GraphQLClientInvalidResponseError,
)

API_URL = "https://api.example.test/graphql"
CREDENTIALS = {
    "api_url": API_URL,
    "auth_url": "https://auth.example.test/oauth2/token",
    "auth_scope": "scope",
    "client_id": "id",
    "client_secret": "secret",
}
TOKEN = {"access_token": "tok", "expires_in": 3600}
QUERY = "query getLedger($ik: SafeString!) { ledger(ledger: {ik: $ik}) { ik } }"
DATA = {"ledger": {"ik": "ledger-1"}}

Handler = Callable[[httpx2.Request], httpx2.Response]


class LedgerMatch(BaseModel):
    ledger_ik: str = Field(alias="ik")
    name: str = "unset"


@pytest.fixture(autouse=True)
def token(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fetch_token_async(*_: str) -> Dict[str, Any]:
        return TOKEN

    monkeypatch.setattr("fragment.client.sync_client.fetch_token", lambda *_: TOKEN)
    monkeypatch.setattr(
        "fragment.client.async_client.fetch_token_async", fetch_token_async
    )


def sync_client(handler: Handler) -> SyncFragmentClient:
    http_client = httpx2.Client(transport=httpx2.MockTransport(handler))
    return SyncFragmentClient(**CREDENTIALS, http_client=http_client)


def async_client(handler: Handler) -> AsyncFragmentClient:
    http_client = httpx2.AsyncClient(transport=httpx2.MockTransport(handler))
    return AsyncFragmentClient(**CREDENTIALS, http_client=http_client)


def record(seen: List[httpx2.Request]) -> Handler:
    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return httpx2.Response(200, json={"data": DATA})

    return handler


def assert_is_the_graphql_request(request: httpx2.Request) -> None:
    assert request.method == "POST"
    assert str(request.url) == API_URL
    assert request.headers["content-type"] == "application/json"
    assert request.headers["authorization"] == f"Bearer {TOKEN['access_token']}"
    assert json.loads(request.content) == {
        "query": QUERY,
        "operationName": "getLedger",
        "variables": {"match": {"ik": "ledger-1"}, "matches": [{"ik": "ledger-2"}]},
    }


VARIABLES = {
    "match": LedgerMatch(ik="ledger-1"),
    "matches": [LedgerMatch(ik="ledger-2")],
}


def test_sync_posts_the_operation_as_json_with_the_bearer_token() -> None:
    seen: List[httpx2.Request] = []
    with sync_client(record(seen)) as client:
        response = client.execute(QUERY, "getLedger", VARIABLES)

    (request,) = seen
    assert_is_the_graphql_request(request)
    assert client.get_data(response) == DATA
    assert client.http_client.is_closed


@pytest.mark.asyncio
async def test_async_posts_the_same_request() -> None:
    seen: List[httpx2.Request] = []
    async with async_client(record(seen)) as client:
        response = await client.execute(QUERY, "getLedger", VARIABLES)

    (request,) = seen
    assert_is_the_graphql_request(request)
    assert client.get_data(response) == DATA
    assert client.http_client.is_closed


def test_caller_headers_override_the_defaults() -> None:
    seen: List[httpx2.Request] = []
    sync_client(record(seen)).execute(
        QUERY, headers={"Authorization": "Bearer other", "X-Trace": "abc"}
    )

    (request,) = seen
    assert request.headers["authorization"] == "Bearer other"
    assert request.headers["x-trace"] == "abc"
    assert request.headers["content-type"] == "application/json"


def test_graphql_errors_raise_with_the_partial_data() -> None:
    errors = [{"message": "Ledger not found", "path": ["ledger"]}]
    client = sync_client(
        lambda _: httpx2.Response(200, json={"data": None, "errors": errors})
    )

    with pytest.raises(GraphQLClientGraphQLMultiError) as raised:
        client.get_data(client.execute(QUERY))

    (error,) = raised.value.errors
    assert error.message == "Ledger not found"
    assert error.path == ["ledger"]
    assert raised.value.data is None
    assert str(raised.value) == "Ledger not found"


def test_an_http_error_raises_with_the_status_and_response() -> None:
    client = sync_client(lambda _: httpx2.Response(503, text="unavailable"))

    with pytest.raises(GraphQLClientHttpError) as raised:
        client.get_data(client.execute(QUERY))

    assert raised.value.status_code == 503
    assert raised.value.response.text == "unavailable"


@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(200, text="<html>"),
        httpx2.Response(200, json=["data"]),
        httpx2.Response(200, json={"unexpected": True}),
        httpx2.Response(200, json={"errors": []}),
    ],
    ids=[
        "not JSON",
        "not an object",
        "neither data nor errors",
        "empty errors and no data",
    ],
)
def test_a_malformed_body_raises_invalid_response(response: httpx2.Response) -> None:
    client = sync_client(lambda _: response)

    with pytest.raises(GraphQLClientInvalidResponseError):
        client.get_data(client.execute(QUERY))


@pytest.mark.parametrize("package", ["fragment.sdk", "fragment.sync_sdk"])
def test_importing_the_sdk_loads_neither_httpx_nor_the_codegen(package: str) -> None:
    """Checked in a fresh interpreter, because the test session itself imports
    the codegen and so has both modules loaded."""
    loaded = subprocess.run(
        [
            sys.executable,
            "-c",
            f"import sys, {package}; "
            "print(sorted({'httpx', 'ariadne_codegen', 'graphql'} & set(sys.modules)))",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    assert loaded.stdout.strip() == "[]"
