from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

from requests.structures import CaseInsensitiveDict

import simscale_mcp_server as srv


class FakeResponse:
    """Minimal requests.Response stand-in supporting JSON bodies, redirects, and streaming."""

    def __init__(
        self,
        status_code: int = 200,
        *,
        json_data: Any = None,
        body: bytes | str | None = None,
        headers: dict[str, str] | None = None,
        reason: str = "OK",
        encoding: str | None = "utf-8",
        chunks: list[bytes] | None = None,
    ) -> None:
        self.status_code = status_code
        self.reason = reason
        self.headers = CaseInsensitiveDict(headers or {})
        self.encoding = encoding
        self._chunks = chunks

        if json_data is not None:
            self.content = json.dumps(json_data).encode("utf-8")
        elif isinstance(body, bytes):
            self.content = body
        elif isinstance(body, str):
            self.content = body.encode("utf-8")
        elif chunks is not None:
            self.content = b"".join(chunks)
        else:
            self.content = b""

    @property
    def text(self) -> str:
        return self.content.decode(self.encoding or "utf-8", errors="replace")

    @property
    def is_redirect(self) -> bool:
        return "location" in self.headers and self.status_code in (301, 302, 303, 307, 308)

    @property
    def is_permanent_redirect(self) -> bool:
        return "location" in self.headers and self.status_code in (301, 308)

    def iter_content(self, chunk_size: int = 1024):
        if self._chunks is not None:
            for chunk in self._chunks:
                yield chunk
            return
        for idx in range(0, len(self.content), chunk_size):
            yield self.content[idx : idx + chunk_size]

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> bool:
        return False


def list_registered_mcp_tools():
    """Synchronously evaluate MCPServer.list_tools() without requiring socket-based loops."""
    coro = srv.mcp.list_tools()
    try:
        coro.send(None)
    except StopIteration as done:
        return done.value
    raise AssertionError("Expected MCPServer.list_tools() to return synchronously")


class SimScaleTestCase(unittest.TestCase):
    """Base TestCase providing isolated env vars, temp download directory, and mocked HTTP sessions."""

    def setUp(self) -> None:
        self._temp_dir = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._temp_dir.name)
        self.download_dir = self.tmp_path / "downloads"
        self.download_dir.mkdir(parents=True, exist_ok=True)

        self._env_patch = patch.dict(
            os.environ,
            {
                "SIMSCALE_API_KEY": "test-api-key-12345",
                "SIMSCALE_DOWNLOAD_DIR": str(self.download_dir),
            },
            clear=False,
        )
        self._env_patch.start()
        srv._thread_local.session = None

    def tearDown(self) -> None:
        srv._thread_local.session = None
        self._env_patch.stop()
        self._temp_dir.cleanup()

    def make_local_file(self, name: str, content: bytes = b"STEP-DATA") -> Path:
        path = self.tmp_path / name
        path.write_bytes(content)
        return path

    def mock_session_requests(self, responses: list[Any] | Any) -> MagicMock:
        """Patch requests.Session.request with a side_effect list or callable."""
        if callable(responses):
            side_effect = responses
        elif isinstance(responses, list):
            side_effect = list(responses)
        else:
            side_effect = [responses]

        patcher = patch("requests.Session.request", side_effect=side_effect)
        mock_req = patcher.start()
        self.addCleanup(patcher.stop)
        return mock_req
