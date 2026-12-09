"""The GraphQL-over-HTTP wire format, shared by the sync and async clients."""

import json
from typing import Any, Dict, Optional

import httpx2
from pydantic import BaseModel
from pydantic_core import to_jsonable_python

from fragment.exceptions import (
    GraphQLClientGraphQLMultiError,
    GraphQLClientHttpError,
    GraphQLClientInvalidResponseError,
)

JSON_HEADERS = {"Content-Type": "application/json"}


def _to_variable(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(by_alias=True, exclude_unset=True)
    if isinstance(value, list):
        return [_to_variable(item) for item in value]
    return value


def encode_request(
    query: str, operation_name: Optional[str], variables: Optional[Dict[str, Any]]
) -> str:
    return json.dumps(
        {
            "query": query,
            "operationName": operation_name,
            "variables": {
                key: _to_variable(value) for key, value in (variables or {}).items()
            },
        },
        default=to_jsonable_python,
    )


def decode_response(response: httpx2.Response) -> Dict[str, Any]:
    if not response.is_success:
        raise GraphQLClientHttpError(
            status_code=response.status_code, response=response
        )
    try:
        body = response.json()
    except ValueError as exc:
        raise GraphQLClientInvalidResponseError(response=response) from exc
    if not isinstance(body, dict) or ("data" not in body and "errors" not in body):
        raise GraphQLClientInvalidResponseError(response=response)
    if body.get("errors"):
        raise GraphQLClientGraphQLMultiError.from_errors_dicts(
            errors_dicts=body["errors"], data=body.get("data")
        )
    if "data" not in body:
        raise GraphQLClientInvalidResponseError(response=response)
    data: Dict[str, Any] = body["data"]
    return data
