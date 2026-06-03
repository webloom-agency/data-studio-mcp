"""HTTP client for the Looker Studio (Data Studio) REST API.

googleapiclient discovery fails for datastudio.googleapis.com because the
discovery document fetch is rejected for unregistered callers. This client
calls the REST API directly with OAuth bearer tokens instead.
"""
import json
import logging
from typing import Any, Dict, Optional

import httpx
from google.auth.transport.requests import Request
from googleapiclient.errors import HttpError

logger = logging.getLogger(__name__)

BASE_URL = "https://datastudio.googleapis.com/v1"


class _MockResponse:
    def __init__(self, status: int):
        self.status = status


class _DataStudioRequest:
    def __init__(
        self,
        client: "DataStudioClient",
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
    ):
        self._client = client
        self._method = method
        self._path = path
        self._params = params
        self._json_body = json_body

    def execute(self) -> Dict[str, Any]:
        return self._client._execute(self._method, self._path, self._params, self._json_body)


class _PermissionsMethods:
    def __init__(self, client: "DataStudioClient"):
        self._client = client

    def get(self, name: str) -> _DataStudioRequest:
        return _DataStudioRequest(self._client, "GET", f"assets/{name}/permissions")

    def addMembers(self, name: str, body: Dict[str, Any]) -> _DataStudioRequest:
        return _DataStudioRequest(
            self._client, "POST", f"assets/{name}/permissions:addMembers", json_body=body
        )

    def revokeAllPermissions(self, name: str, body: Dict[str, Any]) -> _DataStudioRequest:
        return _DataStudioRequest(
            self._client,
            "POST",
            f"assets/{name}/permissions:revokeAllPermissions",
            json_body=body,
        )

    def patch(self, name: str, body: Dict[str, Any]) -> _DataStudioRequest:
        return _DataStudioRequest(
            self._client, "PATCH", f"assets/{name}/permissions", json_body=body
        )


class _PermissionsResource:
    def __init__(self, client: "DataStudioClient"):
        self._client = client

    def permissions(self) -> _PermissionsMethods:
        return _PermissionsMethods(self._client)


class _AssetsMethods:
    def __init__(self, client: "DataStudioClient"):
        self._client = client

    def search(self, **params: Any) -> _DataStudioRequest:
        return _DataStudioRequest(self._client, "GET", "assets:search", params=params)

    def permissions(self) -> _PermissionsMethods:
        return _PermissionsMethods(self._client)


class DataStudioClient:
    """Drop-in replacement for googleapiclient service.assets() pattern."""

    def __init__(self, credentials):
        self._credentials = credentials

    def assets(self) -> _AssetsMethods:
        return _AssetsMethods(self)

    def _get_access_token(self) -> str:
        if not self._credentials.valid:
            self._credentials.refresh(Request())
        return self._credentials.token

    def _execute(
        self,
        method: str,
        path: str,
        params: Optional[Dict[str, Any]] = None,
        json_body: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        url = f"{BASE_URL}/{path}"
        headers = {"Authorization": f"Bearer {self._get_access_token()}"}

        query_params = {}
        if params:
            for key, value in params.items():
                if value is None:
                    continue
                if isinstance(value, bool):
                    query_params[key] = str(value).lower()
                else:
                    query_params[key] = value

        logger.debug("Data Studio API %s %s params=%s", method, url, query_params)

        with httpx.Client(timeout=30.0) as client:
            response = client.request(
                method,
                url,
                params=query_params or None,
                json=json_body,
                headers=headers,
            )

        if response.status_code >= 400:
            content = response.content
            try:
                detail = json.loads(content).get("error", {}).get("message", content.decode())
            except (json.JSONDecodeError, AttributeError):
                detail = content.decode() if content else response.reason_phrase
            logger.warning("Data Studio API error %s: %s", response.status_code, detail)
            raise HttpError(_MockResponse(response.status_code), content, uri=url)

        if not response.content:
            return {}
        return response.json()


def build_datastudio_client(credentials) -> DataStudioClient:
    """Build an authenticated Looker Studio API client."""
    return DataStudioClient(credentials)
