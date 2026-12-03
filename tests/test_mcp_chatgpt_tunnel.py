"""Exercise the optional ChatGPT launcher from the MCP command entry point."""

import os
import shlex
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from src.me_finder import mcp_server


class ChatGPTTunnelTests(unittest.TestCase):
    def test_packaged_sidecar_launches_without_recursion_or_key_in_argv(self):
        executable = r"C:\Users\Jane Doe\文献's folder\MEFinderMCP.exe"
        with (
            patch.object(sys, "frozen", True, create=True),
            patch.object(sys, "executable", executable),
            patch.dict(os.environ, CONTROL_PLANE_API_KEY="dummy-test-key"),
            patch("shutil.which", return_value="/bin/tunnel-client"),
            patch("subprocess.run") as run,
            self.assertRaises(SystemExit) as exit_status,
        ):
            run.return_value.returncode = 7
            mcp_server.main(["--chatgpt-tunnel", "tunnel_example"])
        self.assertEqual(exit_status.exception.code, 7)
        command = run.call_args.args[0]
        self.assertEqual(command[:4], ["/bin/tunnel-client", "run", "--control-plane.tunnel-id", "tunnel_example"])
        self.assertEqual(shlex.split(command[command.index("--mcp.command") + 1]), [executable])
        self.assertNotIn("dummy-test-key", repr(run.call_args))

    def test_source_mode_reuses_absolute_entry_point_and_requested_library(self):
        root = Path("临时文献 库")
        with (
            patch.dict(os.environ, CONTROL_PLANE_API_KEY="dummy-test-key"),
            patch("shutil.which", return_value="/bin/tunnel-client"),
            patch("subprocess.run") as run,
            self.assertRaises(SystemExit),
        ):
            mcp_server.main(["--runtime-root", str(root), "--chatgpt-tunnel", "tunnel_example"])
        command = run.call_args.args[0]
        sidecar = shlex.split(command[command.index("--mcp.command") + 1])
        self.assertEqual(sidecar, [
            sys.executable, str(Path(__file__).resolve().parents[1] / "mefinder_mcp.py"),
            "--runtime-root", str(root.resolve()),
        ])

    def test_read_only_reaches_the_stdio_child_in_source_and_packaged_modes(self):
        root = Path("测试 库").resolve()
        for frozen in (False, True):
            with (
                self.subTest(frozen=frozen),
                patch.object(sys, "frozen", frozen, create=True),
                patch.dict(os.environ, CONTROL_PLANE_API_KEY="dummy-test-key"),
                patch("shutil.which", return_value="/bin/tunnel-client"),
                patch("subprocess.run") as run,
                self.assertRaises(SystemExit),
            ):
                mcp_server.main(["--chatgpt-tunnel", "tunnel_example", "--read-only",
                                 "--runtime-root", str(root)])
            command = run.call_args.args[0]
            child = shlex.split(command[command.index("--mcp.command") + 1])
            entry = [sys.executable]
            if not frozen:
                entry.append(str(Path(__file__).resolve().parents[1] / "mefinder_mcp.py"))
            self.assertEqual(child, [*entry, "--runtime-root", str(root), "--read-only"])
            self.assertNotIn("--read-only", command)

    def test_missing_prerequisites_do_not_start_the_tunnel_or_stdio(self):
        for binary, message in [(None, "PATH"), ("/bin/tunnel-client", "CONTROL_PLANE_API_KEY")]:
            with (
                self.subTest(binary=binary),
                patch.dict(os.environ, CONTROL_PLANE_API_KEY=""),
                patch("shutil.which", return_value=binary),
                patch("subprocess.run") as run,
                self.assertRaisesRegex(SystemExit, message),
            ):
                mcp_server.main(["--chatgpt-tunnel", "tunnel_example"])
            run.assert_not_called()
