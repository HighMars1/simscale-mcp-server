from __future__ import annotations

import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from mcp.server.mcpserver.exceptions import ToolError

import simscale_mcp_server as srv
from tests.helpers import FakeResponse, SimScaleTestCase


class TestValidationAndSecurity(SimScaleTestCase):
    """Verify SI unit enforcement, input validation, download security, and error handling."""

    def test_si_unit_enforcement_across_write_tools(self) -> None:
        with self.assertRaises(ToolError):
            srv.create_project(name="Imperial", measurement_system="US_CUSTOMARY")

        cad_file = self.make_local_file("part.step")
        with self.assertRaises(ToolError):
            srv.upload_geometry(
                project_id="12345",
                file_path=str(cad_file),
                geometry_name="Part",
                input_unit="mm",
            )

        bad_spec = json.dumps({"inlet": {"velocity": {"value": 10, "unit": "mm/s"}}})
        for fn in (
            lambda: srv.create_geometry_primitive("12345", bad_spec),
            lambda: srv.create_simulation("12345", bad_spec),
            lambda: srv.update_simulation("12345", "sim-1", bad_spec),
            lambda: srv.create_mesh_operation("12345", bad_spec),
            lambda: srv.update_mesh_operation("12345", "mo-1", bad_spec),
        ):
            with self.subTest(fn=fn):
                with self.assertRaises(ToolError) as ctx:
                    fn()
                self.assertIn("Non-SI unit", str(ctx.exception))

        # Allowed special SI/dimensionless units pass validation
        srv._validate_si_units(
            {
                "items": [
                    {"unit": ""},
                    {"unit": "%"},
                    {"unit": "kg/kmol"},
                    {"unit": "W/(m·K)"},
                    {"unit": "m/s²"},
                ]
            }
        )

    def test_create_simulation_rejects_non_si_project(self) -> None:
        self.mock_session_requests(
            FakeResponse(200, json_data={"projectId": "12345", "measurementSystem": "US_CUSTOMARY"})
        )
        valid_spec = json.dumps({"model": {"gravity": {"value": 9.81, "unit": "m/s²"}}})
        with self.assertRaises(ToolError) as ctx:
            srv.create_simulation("12345", valid_spec)
        self.assertIn("US_CUSTOMARY", str(ctx.exception))

    def test_input_and_pagination_guards(self) -> None:
        for bad_pid in ("", "abc", "123/45", "12 34"):
            with self.assertRaises(ToolError):
                srv.get_project(bad_pid)

        for bad_limit in (0, -1, 1001):
            with self.assertRaises(ToolError):
                srv.list_projects(limit=bad_limit, page=1)

        for bad_page in (0, -1, 1001):
            with self.assertRaises(ToolError):
                srv.list_projects(limit=10, page=bad_page)

        with self.assertRaises(ToolError):
            srv.get_geometry_mappings("12345", "geo-1", entity_class="edge")

        with self.assertRaises(ToolError):
            srv._esc("   ", name="simulation_id")
        self.assertEqual(srv._esc("a/b c", name="id"), "a%2Fb%20c")

        with self.assertRaises(ToolError):
            srv.create_simulation("12345", "{not-json")
        with self.assertRaises(ToolError):
            srv.create_simulation("12345", "[1, 2, 3]")

        with self.assertRaises(ToolError):
            srv.create_result_export("12345", " ", "STL")

        with patch.dict(os.environ, {"SIMSCALE_API_KEY": "   "}, clear=False):
            with self.assertRaises(ToolError) as ctx:
                srv.list_projects()
            self.assertIn("SIMSCALE_API_KEY", str(ctx.exception))

    def test_upload_validation_and_file_guards(self) -> None:
        cad_file = self.make_local_file("part.step", b"DATA")
        with self.assertRaises(ToolError):
            srv.upload_geometry("12345", str(cad_file), geometry_name="   ")
        with self.assertRaises(ToolError):
            srv.upload_geometry("12345", str(cad_file), geometry_name="Part", format_type="RHINO")

        missing_file = self.tmp_path / "does_not_exist.step"
        with self.assertRaises(ToolError):
            srv.upload_geometry("12345", str(missing_file), geometry_name="Part")

        empty_file = self.make_local_file("empty.step", b"")
        with self.assertRaises(ToolError):
            srv.upload_geometry("12345", str(empty_file), geometry_name="Part")

    def test_download_security_path_confinement_and_overwrite(self) -> None:
        with self.assertRaises(ToolError):
            srv.download_simulation_result("http://api.simscale.com/file.vtk", "out.vtk")

        with self.assertRaises(ToolError):
            srv.download_simulation_result("https://api.simscale.com/file.vtk", "../outside.vtk")

        existing_dir = self.download_dir / "folder"
        existing_dir.mkdir()
        with self.assertRaises(ToolError):
            srv.download_simulation_result("https://api.simscale.com/file.vtk", "folder")

        existing_file = self.download_dir / "result.vtk"
        existing_file.write_bytes(b"OLD")
        with self.assertRaises(ToolError):
            srv.download_simulation_result("https://cdn.example.com/result.vtk", "result.vtk", overwrite=False)
        self.assertEqual(existing_file.read_bytes(), b"OLD")

        self.mock_session_requests(FakeResponse(200, body=b"NEW"))
        parsed = json.loads(
            srv.download_simulation_result("https://cdn.example.com/result.vtk", "result.vtk", overwrite=True)
        )
        self.assertEqual(parsed["bytes_written"], 3)
        self.assertEqual(existing_file.read_bytes(), b"NEW")

    def test_download_redirect_strips_api_key_cross_host_and_preserves_same_host(self) -> None:
        # Cross-host redirect: hop 1 to api.simscale.com sends X-API-KEY (allow_redirects=False);
        # hop 2 to s3.amazonaws.com must NOT send X-API-KEY.
        mock_req = self.mock_session_requests(
            [
                FakeResponse(
                    302,
                    headers={"Location": "https://s3.amazonaws.com/bucket/res.vtk?X-Amz-Signature=secret"},
                ),
                FakeResponse(200, body=b"S3-BYTES"),
            ]
        )
        srv.download_simulation_result(
            "https://api.simscale.com/v0/projects/12345/export/exp-1/download",
            "cross_host.vtk",
        )
        self.assertEqual(mock_req.call_count, 2)
        hop1 = mock_req.call_args_list[0].kwargs
        hop2 = mock_req.call_args_list[1].kwargs
        self.assertFalse(hop1["allow_redirects"])
        self.assertEqual(hop1["headers"].get("X-API-KEY"), "test-api-key-12345")
        self.assertNotIn("X-API-KEY", hop2["headers"])
        self.assertEqual((self.download_dir / "cross_host.vtk").read_bytes(), b"S3-BYTES")

        # Same-host redirect keeps X-API-KEY
        mock_same = self.mock_session_requests(
            [
                FakeResponse(302, headers={"Location": "https://api.simscale.com/v0/other/file.vtk"}),
                FakeResponse(200, body=b"API-BYTES"),
            ]
        )
        srv.download_simulation_result(
            "https://api.simscale.com/v0/projects/12345/export/exp-2/download",
            "same_host.vtk",
        )
        self.assertEqual(mock_same.call_args_list[1].kwargs["headers"].get("X-API-KEY"), "test-api-key-12345")

        # Non-HTTPS redirect is rejected and pre-signed query token is stripped from error text
        self.mock_session_requests(
            FakeResponse(302, headers={"Location": "http://insecure.example.com/res.vtk"})
        )
        with self.assertRaises(ToolError) as ctx:
            srv.download_simulation_result(
                "https://api.simscale.com/v0/download?token=SUPER_SECRET_TOKEN",
                "bad_redir.vtk",
            )
        self.assertNotIn("SUPER_SECRET_TOKEN", str(ctx.exception))

    def test_download_cleans_up_temp_file_on_stream_failure(self) -> None:
        class BrokenStreamResponse(FakeResponse):
            def iter_content(self, chunk_size: int = 1024):
                yield b"partial-"
                raise OSError("disk read/write interrupted")

        self.mock_session_requests(BrokenStreamResponse(200))
        with self.assertRaises(ToolError):
            srv.download_simulation_result("https://cdn.example.com/broken.vtk", "broken.vtk")

        self.assertFalse((self.download_dir / "broken.vtk").exists())
        part_files = list(self.download_dir.glob("*.part"))
        self.assertEqual(part_files, [])

    def test_handle_response_status_codes_encoding_and_url_redaction(self) -> None:
        # 202/204 empty bodies succeed
        for code in (202, 204):
            parsed = json.loads(srv._handle_response(FakeResponse(code)))
            self.assertEqual(parsed, {"status": "success", "status_code": code})

        # Non-2xx (including 3xx or 4xx/5xx) raises ToolError with parsed JSON error details
        for code in (302, 404, 500):
            with self.assertRaises(ToolError) as ctx:
                srv._handle_response(FakeResponse(code, json_data={"message": "boom"}, reason="Err"))
            err_payload = json.loads(str(ctx.exception))
            self.assertTrue(err_payload["error"])
            self.assertEqual(err_payload["status_code"], code)
            self.assertEqual(err_payload["details"], {"message": "boom"})

        # UTF-8 fallback when requests defaults to iso-8859-1
        utf8_resp = FakeResponse(200, body="m/s² Ω·m".encode("utf-8"), encoding="iso-8859-1")
        self.assertEqual(srv._decode_text(utf8_resp), "m/s² Ω·m")

        # Network errors strip query strings from URL
        self.mock_session_requests(requests.exceptions.Timeout("read timed out"))
        with self.assertRaises(ToolError) as ctx:
            srv._request("GET", "https://storage.example.com/obj?X-Amz-Credential=SECRET")
        self.assertNotIn("SECRET", str(ctx.exception))
        self.assertIn("https://storage.example.com/obj", str(ctx.exception))
