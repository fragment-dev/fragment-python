from typing import Any, Dict, List, Optional

import httpx2


class MissingTokenException(ValueError):
    """Token not found."""

    def __init__(self) -> None:
        super().__init__("Token is None")


class MissingArgumentException(ValueError):
    """Argument not present."""

    def __init__(self, argument: str) -> None:
        super().__init__(f"{argument} must be provided")


class TokenRequestException(Exception):
    """The auth endpoint did not return an access token."""

    def __init__(self, error: str, description: Optional[str] = None) -> None:
        self.error = error
        self.description = description
        super().__init__(f"{error}: {description}" if description else error)


class GraphQLClientError(Exception):
    """Base class for every error raised while calling the GraphQL API."""


class GraphQLClientHttpError(GraphQLClientError):
    def __init__(self, status_code: int, response: httpx2.Response) -> None:
        self.status_code = status_code
        self.response = response
        super().__init__(f"HTTP status code: {status_code}")


class GraphQLClientInvalidResponseError(GraphQLClientError):
    def __init__(self, response: httpx2.Response) -> None:
        self.response = response
        super().__init__("Invalid response format.")


class GraphQLClientGraphQLError(GraphQLClientError):
    def __init__(
        self,
        message: str,
        locations: Optional[List[Dict[str, int]]] = None,
        path: Optional[List[str]] = None,
        extensions: Optional[Dict[str, object]] = None,
        original: Optional[Dict[str, object]] = None,
    ) -> None:
        self.message = message
        self.locations = locations
        self.path = path
        self.extensions = extensions
        self.original = original
        super().__init__(message)

    @classmethod
    def from_dict(cls, error: Dict[str, Any]) -> "GraphQLClientGraphQLError":
        return cls(
            message=error["message"],
            locations=error.get("locations"),
            path=error.get("path"),
            extensions=error.get("extensions"),
            original=error,
        )


class GraphQLClientGraphQLMultiError(GraphQLClientError):
    def __init__(
        self,
        errors: List[GraphQLClientGraphQLError],
        data: Optional[Dict[str, Any]] = None,
    ) -> None:
        self.errors = errors
        self.data = data
        super().__init__("; ".join(str(error) for error in errors))

    @classmethod
    def from_errors_dicts(
        cls, errors_dicts: List[Dict[str, Any]], data: Optional[Dict[str, Any]] = None
    ) -> "GraphQLClientGraphQLMultiError":
        return cls(
            errors=[GraphQLClientGraphQLError.from_dict(e) for e in errors_dicts],
            data=data,
        )
