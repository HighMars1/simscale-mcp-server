from __future__ import annotations

import json
import unittest
from typing import Any
from unittest.mock import patch

from mcp.server.mcpserver.exceptions import ToolError

import simscale_mcp_server as srv
from tests.helpers import FakeResponse, SimScaleTestCase, list_registered_mcp_tools


# Single-request tools exercised in test_single_request_tools (37 tools).
# The remaining 5 multi-step / file-I/O tools are tested in dedicated methods below.
SINGLE_REQUEST_CASES: list[dict[str, Any]] = [
    {
        "tool": "list_projects",
        "kwargs": {"limit": 10, "page": 2},
        "method": "GET",
        "path": "/projects",
        "params": {"limit": 10, "page": 2},
    },
    {
        "tool": "get_project",
        "kwargs": {"project_id": "12345"},
        "method": "GET",
        "path": "/projects/12345",
    },
    {
        "tool": "list_geometries",
        "kwargs": {"project_id": "12345", "limit": 25, "page": 1},
        "method": "GET",
        "path": "/projects/12345/geometries",
        "params": {"limit": 25, "page": 1},
    },
    {
        "tool": "get_geometry",
        "kwargs": {"project_id": "12345", "geometry_id": "geo-1"},
        "method": "GET",
        "path": "/projects/12345/geometries/geo-1",
    },
    {
        "tool": "get_geometry_import_status",
        "kwargs": {"project_id": "12345", "geometry_import_id": "imp-1"},
        "method": "GET",
        "path": "/projects/12345/geometryimports/imp-1",
    },
    {
        "tool": "get_geometry_import_event_log",
        "kwargs": {"project_id": "12345", "geometry_import_id": "imp-1"},
        "method": "GET",
        "path": "/projects/12345/geometryimports/imp-1/eventlog",
    },
    {
        "tool": "get_geometry_mappings",
        "kwargs": {
            "project_id": "12345",
            "geometry_id": "geo-1",
            "entity_class": "FACE",
            "bodies": ["body1"],
            "entities": ["face1"],
            "attributes": ["color"],
            "values": ["red"],
            "limit": 50,
            "page": 2,
        },
        "method": "GET",
        "path": "/projects/12345/geometries/geo-1/mappings",
        "params": {
            "limit": 50,
            "page": 2,
            "class": "face",
            "bodies": ["body1"],
            "entities": ["face1"],
            "attributes": ["color"],
            "values": ["red"],
        },
    },
    {
        "tool": "list_simulations",
        "kwargs": {"project_id": "12345", "limit": 100, "page": 1},
        "method": "GET",
        "path": "/projects/12345/simulations",
        "params": {"limit": 100, "page": 1},
    },
    {
        "tool": "get_simulation_spec",
        "kwargs": {
            "project_id": "12345",
            "simulation_id": "sim-1",
            "simulation_spec_schema_version": " 33.0 ",
        },
        "method": "GET",
        "path": "/projects/12345/simulations/sim-1",
        "params": {"simulationSpecSchemaVersion": "33.0"},
    },
    {
        "tool": "list_mesh_operations",
        "kwargs": {"project_id": "12345", "limit": 50, "page": 1},
        "method": "GET",
        "path": "/projects/12345/meshoperations",
        "params": {"limit": 50, "page": 1},
    },
    {
        "tool": "get_mesh_operation",
        "kwargs": {
            "project_id": "12345",
            "mesh_operation_id": "mo-1",
            "meshing_spec_schema_version": "5.0",
        },
        "method": "GET",
        "path": "/projects/12345/meshoperations/mo-1",
        "params": {"meshingSpecSchemaVersion": "5.0"},
    },
    {
        "tool": "get_mesh_operation_event_log",
        "kwargs": {"project_id": "12345", "mesh_operation_id": "mo-1"},
        "method": "GET",
        "path": "/projects/12345/meshoperations/mo-1/eventlog",
    },
    {
        "tool": "list_meshes",
        "kwargs": {"project_id": "12345", "limit": 20, "page": 3},
        "method": "GET",
        "path": "/projects/12345/meshes",
        "params": {"limit": 20, "page": 3},
    },
    {
        "tool": "get_mesh",
        "kwargs": {"project_id": "12345", "mesh_id": "mesh-1"},
        "method": "GET",
        "path": "/projects/12345/meshes/mesh-1",
    },
    {
        "tool": "list_material_groups",
        "kwargs": {"limit": 15, "page": 1},
        "method": "GET",
        "path": "/materialgroups",
        "params": {"limit": 15, "page": 1},
    },
    {
        "tool": "list_materials",
        "kwargs": {"material_group_id": "mg-1", "limit": 30, "page": 2},
        "method": "GET",
        "path": "/materialgroups/mg-1/materials",
        "params": {"limit": 30, "page": 2},
    },
    {
        "tool": "get_material_data",
        "kwargs": {"material_group_id": "mg-1", "material_id": "mat-1"},
        "method": "GET",
        "path": "/materialgroups/mg-1/materials/mat-1",
    },
    {
        "tool": "get_simulation_runs",
        "kwargs": {"project_id": "12345", "simulation_id": "sim-1", "limit": 10, "page": 1},
        "method": "GET",
        "path": "/projects/12345/simulations/sim-1/runs",
        "params": {"limit": 10, "page": 1},
    },
    {
        "tool": "get_simulation_run",
        "kwargs": {"project_id": "12345", "simulation_id": "sim-1", "run_id": "run-1"},
        "method": "GET",
        "path": "/projects/12345/simulations/sim-1/runs/run-1",
    },
    {
        "tool": "get_simulation_run_spec",
        "kwargs": {
            "project_id": "12345",
            "simulation_id": "sim-1",
            "run_id": "run-1",
            "simulation_spec_schema_version": "33.0",
        },
        "method": "GET",
        "path": "/projects/12345/simulations/sim-1/runs/run-1/spec",
        "params": {"simulationSpecSchemaVersion": "33.0"},
    },
    {
        "tool": "get_simulation_run_event_log",
        "kwargs": {"project_id": "12345", "simulation_id": "sim-1", "run_id": "run-1"},
        "method": "GET",
        "path": "/projects/12345/simulations/sim-1/runs/run-1/eventlog",
    },
    {
        "tool": "get_simulation_run_results",
        "kwargs": {
            "project_id": "12345",
            "simulation_id": "sim-1",
            "run_id": "run-1",
            "result_type": "PLOT",
            "category": "FORCE_PLOT",
            "quantity": "Ux",
            "name": "Forces",
            "direction": 90.0,
            "limit": 10,
            "page": 1,
        },
        "method": "GET",
        "path": "/projects/12345/simulations/sim-1/runs/run-1/results",
        "params": {
            "limit": 10,
            "page": 1,
            "type": "PLOT",
            "category": "FORCE_PLOT",
            "quantity": "Ux",
            "name": "Forces",
            "direction": 90.0,
        },
    },
    {
        "tool": "get_result_export",
        "kwargs": {"project_id": "12345", "export_id": "exp-1"},
        "method": "GET",
        "path": "/projects/12345/export/exp-1",
    },
    {
        "tool": "create_project",
        "kwargs": {"name": " Wing CFD ", "description": "Airfoil study", "measurement_system": "si"},
        "method": "POST",
        "path": "/projects",
        "json": {"name": "Wing CFD", "description": "Airfoil study", "measurementSystem": "SI"},
        "content_type": True,
    },
    {
        "tool": "create_geometry_primitive",
        "kwargs": {
            "project_id": "12345",
            "geometry_primitive_json": json.dumps({"type": "POINT", "position": {"x": {"value": 1.0, "unit": "m"}}}),
        },
        "method": "POST",
        "path": "/projects/12345/geometryprimitives",
        "json": {"type": "POINT", "position": {"x": {"value": 1.0, "unit": "m"}}},
        "content_type": True,
    },
    {
        "tool": "update_simulation",
        "kwargs": {
            "project_id": "12345",
            "simulation_id": "sim-1",
            "simulation_spec_json": json.dumps({"model": {"gravity": {"value": 9.81, "unit": "m/s²"}}}),
        },
        "method": "PUT",
        "path": "/projects/12345/simulations/sim-1",
        "json": {"model": {"gravity": {"value": 9.81, "unit": "m/s²"}}},
        "content_type": True,
        "status_code": 204,
        "response_json": None,
    },
    {
        "tool": "check_simulation_setup",
        "kwargs": {"project_id": "12345", "simulation_id": "sim-1"},
        "method": "POST",
        "path": "/projects/12345/simulations/sim-1/check",
    },
    {
        "tool": "estimate_simulation_setup",
        "kwargs": {"project_id": "12345", "simulation_id": "sim-1"},
        "method": "POST",
        "path": "/projects/12345/simulations/sim-1/estimate",
    },
    {
        "tool": "create_mesh_operation",
        "kwargs": {
            "project_id": "12345",
            "mesh_spec_json": json.dumps({"sizing": {"minimumEdgeLength": {"value": 0.01, "unit": "m"}}}),
        },
        "method": "POST",
        "path": "/projects/12345/meshoperations",
        "json": {"sizing": {"minimumEdgeLength": {"value": 0.01, "unit": "m"}}},
        "content_type": True,
    },
    {
        "tool": "update_mesh_operation",
        "kwargs": {
            "project_id": "12345",
            "mesh_operation_id": "mo-1",
            "mesh_spec_json": json.dumps({"sizing": {"maximumEdgeLength": {"value": 0.1, "unit": "m"}}}),
        },
        "method": "PUT",
        "path": "/projects/12345/meshoperations/mo-1",
        "json": {"sizing": {"maximumEdgeLength": {"value": 0.1, "unit": "m"}}},
        "content_type": True,
    },
    {
        "tool": "check_mesh_operation_setup",
        "kwargs": {"project_id": "12345", "mesh_operation_id": "mo-1", "simulation_id": "sim-1"},
        "method": "POST",
        "path": "/projects/12345/meshoperations/mo-1/check",
        "params": {"simulationId": "sim-1"},
    },
    {
        "tool": "estimate_mesh_operation",
        "kwargs": {"project_id": "12345", "mesh_operation_id": "mo-1"},
        "method": "POST",
        "path": "/projects/12345/meshoperations/mo-1/estimate",
    },
    {
        "tool": "start_mesh_operation",
        "kwargs": {"project_id": "12345", "mesh_operation_id": "mo-1", "simulation_id": "sim-1"},
        "method": "POST",
        "path": "/projects/12345/meshoperations/mo-1/start",
        "params": {"simulationId": "sim-1"},
        "status_code": 202,
        "response_json": None,
    },
    {
        "tool": "cancel_mesh_operation",
        "kwargs": {"project_id": "12345", "mesh_operation_id": "mo-1"},
        "method": "POST",
        "path": "/projects/12345/meshoperations/mo-1/cancel",
        "status_code": 202,
        "response_json": None,
    },
    {
        "tool": "start_existing_simulation_run",
        "kwargs": {"project_id": "12345", "simulation_id": "sim-1", "run_id": "run-1"},
        "method": "POST",
        "path": "/projects/12345/simulations/sim-1/runs/run-1/start",
        "status_code": 202,
        "response_json": None,
    },
    {
        "tool": "cancel_simulation_run",
        "kwargs": {"project_id": "12345", "simulation_id": "sim-1", "run_id": "run-1"},
        "method": "POST",
        "path": "/projects/12345/simulations/sim-1/runs/run-1/cancel",
        "status_code": 202,
        "response_json": None,
    },
    {
        "tool": "create_result_export",
        "kwargs": {"project_id": "12345", "result_id": "res-1", "export_format": "STL"},
        "method": "POST",
        "path": "/projects/12345/export",
        "json": {"resultId": "res-1", "format": "STL"},
        "content_type": True,
    },
]

MULTI_STEP_TOOLS = {
    "upload_geometry",
    "import_table",
    "create_simulation",
    "start_simulation_run",
    "download_simulation_result",
}


class TestAllDeclaredTools(SimScaleTestCase):
    """Exercise every declared MCP tool against mocked SimScale HTTP responses."""

    def test_execution_suite_covers_every_registered_tool(self) -> None:
        registered = {tool.name for tool in list_registered_mcp_tools()}
        covered = {case["tool"] for case in SINGLE_REQUEST_CASES} | MULTI_STEP_TOOLS
        self.assertEqual(covered, registered)

    def test_single_request_tools(self) -> None:
        for case in SINGLE_REQUEST_CASES:
            with self.subTest(tool=case["tool"]):
                status_code = case.get("status_code", 200)
                response_json = case.get("response_json", {"ok": True, "tool": case["tool"]})
                mock_req = self.mock_session_requests(
                    FakeResponse(status_code=status_code, json_data=response_json)
                )

                raw_result = getattr(srv, case["tool"])(**case["kwargs"])
                parsed = json.loads(raw_result)

                mock_req.assert_called_once()
                call_kwargs = mock_req.call_args.kwargs
                self.assertEqual(call_kwargs["method"], case["method"])
                self.assertEqual(call_kwargs["url"], f"{srv.BASE_URL}{case['path']}")
                self.assertEqual(call_kwargs["params"], case.get("params"))
                self.assertEqual(call_kwargs["json"], case.get("json"))

                headers = call_kwargs["headers"]
                self.assertEqual(headers["X-API-KEY"], "test-api-key-12345")
                if case.get("content_type"):
                    self.assertEqual(headers.get("Content-Type"), "application/json")
                else:
                    self.assertNotIn("Content-Type", headers)

                if response_json is None:
                    self.assertEqual(parsed, {"status": "success", "status_code": status_code})
                else:
                    self.assertEqual(parsed, response_json)

    def test_upload_geometry_polls_until_finished(self) -> None:
        cad_file = self.make_local_file("part.step", b"ISO-10303-21;END-ISO-10303-21;")
        mock_req = self.mock_session_requests(
            [
                FakeResponse(
                    200,
                    json_data={"storageId": "st-1", "url": "https://storage.example.com/upload?sig=secret"},
                ),
                FakeResponse(200),
                FakeResponse(201, json_data={"geometryImportId": "imp-99", "status": "READY"}),
                FakeResponse(200, json_data={"geometryImportId": "imp-99", "status": "QUEUED"}),
                FakeResponse(200, json_data={"geometryImportId": "imp-99", "status": "RUNNING"}),
                FakeResponse(
                    200,
                    json_data={"geometryImportId": "imp-99", "status": "FINISHED", "geometryId": "geo-77"},
                ),
            ]
        )

        with patch("simscale_mcp_server.time.sleep") as mock_sleep:
            raw = srv.upload_geometry(
                project_id="12345",
                file_path=str(cad_file),
                geometry_name="Wing",
                format_type="step",
                input_unit="m",
                wait_for_completion=True,
                poll_timeout_s=30,
            )

        parsed = json.loads(raw)
        self.assertEqual(parsed["status"], "FINISHED")
        self.assertEqual(parsed["geometryId"], "geo-77")
        self.assertEqual(mock_req.call_count, 6)
        self.assertEqual(mock_sleep.call_count, 3)

        put_call = mock_req.call_args_list[1].kwargs
        self.assertEqual(put_call["method"], "PUT")
        self.assertEqual(put_call["headers"], {"Content-Type": "application/octet-stream"})

        import_call = mock_req.call_args_list[2].kwargs
        self.assertEqual(import_call["json"]["format"], "STEP")
        self.assertEqual(import_call["json"]["inputUnit"], "m")
        self.assertEqual(import_call["json"]["location"], {"storageId": "st-1"})

    def test_upload_geometry_no_wait_and_failure_states(self) -> None:
        cad_file = self.make_local_file("part.stl", b"solid test\nendsolid test\n")

        self.mock_session_requests(
            [
                FakeResponse(200, json_data={"storageId": "st-2", "url": "https://storage.example.com/u"}),
                FakeResponse(200),
                FakeResponse(201, json_data={"geometryImportId": "imp-100", "status": "READY"}),
            ]
        )
        no_wait = json.loads(
            srv.upload_geometry(
                project_id="12345",
                file_path=str(cad_file),
                geometry_name="Box",
                format_type="STL",
                wait_for_completion=False,
            )
        )
        self.assertEqual(no_wait["geometryImportId"], "imp-100")

        for fail_state in ("FAILED", "CANCELED"):
            with self.subTest(fail_state=fail_state):
                self.mock_session_requests(
                    [
                        FakeResponse(200, json_data={"storageId": "st-3", "url": "https://storage.example.com/u"}),
                        FakeResponse(200),
                        FakeResponse(201, json_data={"geometryImportId": "imp-101", "status": "READY"}),
                        FakeResponse(200, json_data={"geometryImportId": "imp-101", "status": fail_state}),
                    ]
                )
                with patch("simscale_mcp_server.time.sleep"):
                    with self.assertRaises(ToolError) as ctx:
                        srv.upload_geometry(
                            project_id="12345",
                            file_path=str(cad_file),
                            geometry_name="Box",
                            format_type="STL",
                        )
                self.assertIn(fail_state.lower(), str(ctx.exception))

    def test_upload_geometry_timeout_raises_tool_error(self) -> None:
        cad_file = self.make_local_file("part.iges", b"IGES-DATA")
        self.mock_session_requests(
            [
                FakeResponse(200, json_data={"storageId": "st-4", "url": "https://storage.example.com/u"}),
                FakeResponse(200),
                FakeResponse(201, json_data={"geometryImportId": "imp-timeout", "status": "QUEUED"}),
            ]
        )
        with patch("simscale_mcp_server.time.monotonic", side_effect=[0.0, 100.0]):
            with self.assertRaises(ToolError) as ctx:
                srv.upload_geometry(
                    project_id="12345",
                    file_path=str(cad_file),
                    geometry_name="TimeoutPart",
                    format_type="IGES",
                    poll_timeout_s=10,
                )
        self.assertIn("imp-timeout", str(ctx.exception))

    def test_import_table_uploads_and_registers(self) -> None:
        csv_file = self.make_local_file("bc.csv", b"time,value\n0,1.5\n1,3.0\n")
        mock_req = self.mock_session_requests(
            [
                FakeResponse(200, json_data={"storageId": "tbl-st-1", "url": "https://storage.example.com/tbl"}),
                FakeResponse(200),
                FakeResponse(201, json_data={"tableId": "tbl-9"}),
            ]
        )

        parsed = json.loads(srv.import_table(project_id="12345", file_path=str(csv_file)))
        self.assertEqual(parsed, {"tableId": "tbl-9"})
        self.assertEqual(mock_req.call_count, 3)
        post_call = mock_req.call_args_list[2].kwargs
        self.assertEqual(post_call["url"], f"{srv.BASE_URL}/projects/12345/tableimports")
        self.assertEqual(post_call["json"], {"location": {"storageId": "tbl-st-1"}})

    def test_create_simulation_checks_si_project_then_posts(self) -> None:
        spec = {"name": "SteadyCFD", "model": {"viscosity": {"value": 1.8e-5, "unit": "Pa"}}}
        mock_req = self.mock_session_requests(
            [
                FakeResponse(200, json_data={"projectId": "12345", "measurementSystem": "SI"}),
                FakeResponse(201, json_data={"simulationId": "sim-77"}),
            ]
        )

        parsed = json.loads(srv.create_simulation(project_id="12345", simulation_spec_json=json.dumps(spec)))
        self.assertEqual(parsed, {"simulationId": "sim-77"})
        self.assertEqual(mock_req.call_count, 2)
        self.assertEqual(mock_req.call_args_list[0].kwargs["method"], "GET")
        self.assertEqual(mock_req.call_args_list[1].kwargs["method"], "POST")
        self.assertEqual(mock_req.call_args_list[1].kwargs["json"], spec)

    def test_start_simulation_run_success_and_step2_failure(self) -> None:
        mock_req = self.mock_session_requests(
            [
                FakeResponse(201, json_data={"runId": "run-50", "status": "READY"}),
                FakeResponse(202),
                FakeResponse(200, json_data={"runId": "run-50", "status": "QUEUED"}),
            ]
        )
        parsed = json.loads(srv.start_simulation_run(project_id="12345", simulation_id="sim-1", run_name="Run A"))
        self.assertEqual(parsed["status"], "QUEUED")
        self.assertEqual(parsed["start_status_code"], 202)
        self.assertEqual(parsed["runId"], "run-50")
        self.assertEqual(mock_req.call_count, 3)

        # If POST /start fails after POST /runs succeeds, preserve runId in ToolError
        self.mock_session_requests(
            [
                FakeResponse(201, json_data={"runId": "run-51", "status": "READY"}),
                FakeResponse(400, json_data={"message": "Insufficient quota"}, reason="Bad Request"),
            ]
        )
        with self.assertRaises(ToolError) as ctx:
            srv.start_simulation_run(project_id="12345", simulation_id="sim-1", run_name="Run B")
        self.assertIn("run-51", str(ctx.exception))
        self.assertIn("start_existing_simulation_run", str(ctx.exception))

    def test_download_simulation_result_streams_to_disk(self) -> None:
        self.mock_session_requests(
            FakeResponse(200, chunks=[b"VTK ", b"HEADER ", b"DATA"])
        )
        parsed = json.loads(
            srv.download_simulation_result(
                download_url="https://cdn.example.com/results/out.vtk?token=abc",
                output_path="sub/result.vtk",
            )
        )
        expected_dest = (self.download_dir / "sub/result.vtk").resolve()
        self.assertEqual(parsed["status"], "downloaded")
        self.assertEqual(parsed["output_path"], str(expected_dest))
        self.assertEqual(parsed["bytes_written"], 15)
        self.assertEqual(expected_dest.read_bytes(), b"VTK HEADER DATA")
