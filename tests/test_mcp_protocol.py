from __future__ import annotations

import io
import logging
import sys
import unittest

import simscale_mcp_server as srv
from tests.helpers import list_registered_mcp_tools

READ_ONLY_TOOLS = {
    "list_projects",
    "get_project",
    "list_geometries",
    "get_geometry",
    "get_geometry_import_status",
    "get_geometry_import_event_log",
    "get_geometry_mappings",
    "list_simulations",
    "get_simulation_spec",
    "list_mesh_operations",
    "get_mesh_operation",
    "get_mesh_operation_event_log",
    "list_meshes",
    "get_mesh",
    "list_material_groups",
    "list_materials",
    "get_material_data",
    "get_simulation_runs",
    "get_simulation_run",
    "get_simulation_run_spec",
    "get_simulation_run_event_log",
    "get_simulation_run_results",
    "get_result_export",
    "check_simulation_setup",
    "estimate_simulation_setup",
    "check_mesh_operation_setup",
    "estimate_mesh_operation",
}

WRITE_TOOLS = {
    "create_project",
    "upload_geometry",
    "import_table",
    "create_geometry_primitive",
    "create_simulation",
    "update_simulation",
    "create_mesh_operation",
    "update_mesh_operation",
    "create_result_export",
}

DESTRUCTIVE_TOOLS = {
    "download_simulation_result",
    "start_mesh_operation",
    "cancel_mesh_operation",
    "start_simulation_run",
    "start_existing_simulation_run",
    "cancel_simulation_run",
}


class TestMcpProtocolMetadata(unittest.TestCase):
    """Verify MCP tool registration, schema completeness, annotations, and stdio safety."""

    def test_all_42_tools_registered_with_expected_annotations(self) -> None:
        tools = list_registered_mcp_tools()
        tools_by_name = {tool.name: tool for tool in tools}

        expected_all = READ_ONLY_TOOLS | WRITE_TOOLS | DESTRUCTIVE_TOOLS
        self.assertEqual(len(expected_all), 42)
        self.assertEqual(set(tools_by_name.keys()), expected_all)

        for name, tool in tools_by_name.items():
            dumped = tool.model_dump(by_alias=True)
            self.assertTrue(dumped.get("description"), f"{name} is missing a description")
            self.assertEqual(dumped["inputSchema"].get("type"), "object", f"{name} schema must be an object")

            ann = dumped["annotations"]
            self.assertIsNotNone(ann, f"{name} is missing annotations")
            self.assertTrue(ann["openWorldHint"], f"{name} should set openWorldHint=True")

            if name in READ_ONLY_TOOLS:
                self.assertTrue(ann["readOnlyHint"], f"{name} must be readOnlyHint=True")
                self.assertFalse(ann["destructiveHint"], f"{name} must be destructiveHint=False")
                self.assertTrue(ann["idempotentHint"], f"{name} must be idempotentHint=True")
            elif name in WRITE_TOOLS:
                self.assertFalse(ann["readOnlyHint"], f"{name} must be readOnlyHint=False")
                self.assertFalse(ann["destructiveHint"], f"{name} must be destructiveHint=False")
                self.assertFalse(ann["idempotentHint"], f"{name} must be idempotentHint=False")
            elif name in DESTRUCTIVE_TOOLS:
                self.assertFalse(ann["readOnlyHint"], f"{name} must be readOnlyHint=False")
                self.assertTrue(ann["destructiveHint"], f"{name} must be destructiveHint=True")
                self.assertFalse(ann["idempotentHint"], f"{name} must be idempotentHint=False")

    def test_download_simulation_result_has_destructive_hint_while_updates_stay_write(self) -> None:
        tools_by_name = {tool.name: tool.model_dump(by_alias=True) for tool in list_registered_mcp_tools()}
        self.assertTrue(tools_by_name["download_simulation_result"]["annotations"]["destructiveHint"])
        self.assertFalse(tools_by_name["update_simulation"]["annotations"]["destructiveHint"])
        self.assertFalse(tools_by_name["update_mesh_operation"]["annotations"]["destructiveHint"])

    def test_configure_stderr_logging_strips_stdout_handlers(self) -> None:
        root = logging.getLogger()
        original_handlers = list(root.handlers)
        original_level = root.level
        stdout_handler = logging.StreamHandler(sys.stdout)
        stderr_capture = logging.StreamHandler(io.StringIO())
        try:
            root.handlers = [stdout_handler, stderr_capture]
            srv._configure_stderr_logging(logging.WARNING)
            streams = [getattr(h, "stream", None) for h in root.handlers]
            self.assertNotIn(sys.stdout, streams)
            self.assertGreaterEqual(len(root.handlers), 1)
        finally:
            root.handlers = original_handlers
            root.setLevel(original_level)
