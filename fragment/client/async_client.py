import time
from typing import Any, Dict, Optional, Self

import httpx2

from fragment.client.graphql import JSON_HEADERS, decode_response, encode_request
from fragment.client.oauth import fetch_token_async
from fragment.exceptions import MissingArgumentException, MissingTokenException


class AsyncFragmentClient:
    def __init__(
        self,
        api_url: str = "",
        auth_url: str = "",
        auth_scope: str = "",
        client_id: str = "",
        client_secret: str = "",
        http_client: Optional[httpx2.AsyncClient] = None,
    ):
        if api_url == "":
            raise MissingArgumentException("api_url")
        if auth_url == "":
            raise MissingArgumentException("auth_url")
        if auth_scope == "":
            raise MissingArgumentException("auth_scope")
        if client_id == "":
            raise MissingArgumentException("client_id")
        if client_secret == "":
            raise MissingArgumentException("client_secret")
        self.url = api_url
        self.http_client = http_client if http_client else httpx2.AsyncClient()

        self.auth_url = auth_url
        self.expiration_time: Optional[float] = None
        self.token: Optional[Dict[str, Any]] = None
        self.client_id = client_id
        self.client_secret = client_secret
        self.auth_scope = auth_scope

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, exc_type: object, exc_val: object, exc_tb: object
    ) -> None:
        await self.http_client.aclose()

    async def refresh_token(self) -> None:
        now = time.time()
        if self.expiration_time is None or self.expiration_time <= now:
            # Held in a local because `self.token` is declared `dict | None`,
            # so reading the attribute back is not narrowed by the assignment.
            token = await fetch_token_async(
                self.auth_url, self.client_id, self.client_secret, self.auth_scope
            )
            self.token = token
            self.expiration_time = now + token["expires_in"]

    async def execute(
        self,
        query: str,
        operation_name: Optional[str] = None,
        variables: Optional[Dict[str, Any]] = None,
        **kwargs: Any,
    ) -> httpx2.Response:
        await self.refresh_token()
        if self.token is None:
            raise MissingTokenException()
        kwargs["headers"] = {
            **JSON_HEADERS,
            "Authorization": f'Bearer {self.token["access_token"]}',
            **kwargs.get("headers", {}),
        }
        return await self.http_client.post(
            url=self.url,
            content=encode_request(query, operation_name, variables),
            **kwargs,
        )

    def get_data(self, response: httpx2.Response) -> Dict[str, Any]:
        return decode_response(response)
