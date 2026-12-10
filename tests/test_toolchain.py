from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama.cli import main
from trama.toolchain import (
    discover_toolchain,
    detect_wsl,
    eda_runtime_env,
    parse_wsl_list,
    probe_formal_compatibility,
    resolve_tool,
    selected_backend,
    windows_to_wsl_path,
)


class ToolchainTests(unittest.TestCase):
    def test_formal_compatibility_detects_old_yosys(self) -> None:
        completed = type(
            "Completed",
            (),
            {
                "returncode": 0,
                "stdout": "No such command or cell type: write_jny\nNo such command or cell type: write_rtlil\n",
                "stderr": "",
            },
        )()
        tools = {
            "sby": {"available": True},
            "yosys": {"available": True, "path": "/usr/bin/yosys"},
        }
        with patch("subprocess.run", return_value=completed):
            result = probe_formal_compatibility(tools)

        self.assertEqual(result["status"], "incompatible")
        self.assertIn("write_jny", result["missing_commands"])

    def test_formal_compatibility_accepts_required_commands(self) -> None:
        completed = type(
            "Completed",
            (),
            {
                "returncode": 0,
                "stdout": "hierarchy -smtcheck\nwrite_jny\nwrite_rtlil\n",
                "stderr": "",
            },
        )()
        tools = {
            "sby": {"available": True},
            "yosys": {"available": True, "path": "/usr/bin/yosys"},
        }
        with patch("subprocess.run", return_value=completed):
            result = probe_formal_compatibility(tools)

        self.assertEqual(result["status"], "compatible")

    def test_parse_wsl_list_detects_default_distribution(self) -> None:
        text = """
          NAME      STATE           VERSION
        * Ubuntu    Running         2
          Debian    Stopped         2
        """

        distributions, default_distribution = parse_wsl_list(text)

        self.assertEqual(distributions, ["Ubuntu", "Debian"])
        self.assertEqual(default_distribution, "Ubuntu")

    def test_detect_wsl_handles_no_distributions(self) -> None:
        completed = type(
            "Completed",
            (),
            {
                "returncode": 1,
                "stdout": "",
                "stderr": "Windows Subsystem for Linux has no installed distributions.",
            },
        )()
        with patch("shutil.which", return_value="wsl"), patch(
            "subprocess.run",
            return_value=completed,
        ):
            result = detect_wsl()

        self.assertTrue(result["available"])
        self.assertEqual(result["distributions"], [])
        self.assertIn("no installed distributions", result["error"])

    def test_backend_selection_honors_valid_env_values(self) -> None:
        with patch.dict("os.environ", {"TRAMA_EDA_BACKEND": "wsl"}):
            self.assertEqual(selected_backend(None), "wsl")
        with patch.dict("os.environ", {"TRAMA_EDA_BACKEND": "surprise"}):
            self.assertEqual(selected_backend(None), "auto")

    def test_resolve_tool_prefers_explicit_env_path(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "yosys"
            fake.write_text("", encoding="utf-8")
            with patch.dict("os.environ", {"TRAMA_YOSYS": str(fake)}):
                info = resolve_tool("yosys", include_version=False)

        self.assertTrue(info.available)
        self.assertEqual(info.source, "env")
        self.assertEqual(info.path, str(fake))

    def test_windows_to_wsl_path_translates_drive_paths(self) -> None:
        self.assertEqual(
            windows_to_wsl_path(r"C:\stecken\projects\TRAMA"),
            "/mnt/c/stecken/projects/TRAMA",
        )

    def test_doctor_writes_toolchain_report(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "doctor"
            code = main(["doctor", "--eda-backend", "native", "-o", str(out_dir)])

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "toolchain.json").read_text(encoding="utf-8"))
            self.assertIn("tools", data)
            self.assertIn("yosys", data["tools"])
            self.assertIn("wsl", data)

    @unittest.skipUnless(os.name == "posix", "WSL process environment is POSIX")
    def test_eda_runtime_env_normalizes_wsl_windows_temp(self) -> None:
        windows_temp = "/mnt/c/Users/yurim/AppData/Local/Temp"
        with patch.dict(
            "os.environ",
            {
                "WSL_DISTRO_NAME": "Ubuntu",
                "TMP": windows_temp,
                "TEMP": windows_temp,
                "TMPDIR": windows_temp,
                "TRAMA_EDA_TMPDIR": "",
            },
        ):
            env = eda_runtime_env(["/usr/bin/iverilog"])

        self.assertEqual(env["TMP"], "/tmp")
        self.assertEqual(env["TEMP"], "/tmp")
        self.assertEqual(env["TMPDIR"], "/tmp")

    def test_wsl_toolchain_uses_explicit_ubuntu_distro(self) -> None:
        def fake_run(args, **kwargs):
            command = " ".join(str(item) for item in args)
            if "-l -v" in command:
                return type(
                    "Completed",
                    (),
                    {
                        "returncode": 0,
                        "stdout": "  NAME      STATE           VERSION\n* Ubuntu    Running         2\n",
                        "stderr": "",
                    },
                )()
            if "command -v sby" in command:
                return type("Completed", (), {"returncode": 0, "stdout": "/usr/local/bin/sby\n", "stderr": ""})()
            if "/usr/local/bin/sby --version" in command:
                return type("Completed", (), {"returncode": 0, "stdout": "SBY v0.65\n", "stderr": ""})()
            if "command -v yosys" in command:
                return type("Completed", (), {"returncode": 0, "stdout": "/usr/bin/yosys\n", "stderr": ""})()
            if "/usr/bin/yosys -V" in command:
                return type("Completed", (), {"returncode": 0, "stdout": "Yosys 0.40\n", "stderr": ""})()
            return type("Completed", (), {"returncode": 1, "stdout": "", "stderr": "missing"})()

        with patch("shutil.which", return_value="wsl"), patch(
            "subprocess.run",
            side_effect=fake_run,
        ), patch.dict("os.environ", {"TRAMA_WSL_DISTRO": "Ubuntu"}):
            report = discover_toolchain(backend="wsl")

        self.assertTrue(report["wsl"]["environment_can_access_wsl"])
        self.assertEqual(report["tools"]["sby"]["path"], "/usr/local/bin/sby")
        self.assertEqual(report["tools"]["sby"]["backend"], "wsl")
        self.assertIn("tool_probes", report["wsl"])

    def test_wsl_isolation_report_preserves_host_confirmation(self) -> None:
        completed = type(
            "Completed",
            (),
            {
                "returncode": 1,
                "stdout": "",
                "stderr": "Windows Subsystem for Linux has no installed distributions.",
            },
        )()
        with patch("shutil.which", return_value="wsl"), patch(
            "subprocess.run",
            return_value=completed,
        ), patch.dict("os.environ", {"TRAMA_WSL_DISTRO": "Ubuntu"}):
            report = discover_toolchain(backend="wsl")

        self.assertTrue(report["wsl"]["host_wsl_confirmed_by_user"])
        self.assertFalse(report["wsl"]["environment_can_access_wsl"])
        self.assertIn("execution environment isolation", report["wsl"]["reason"])


if __name__ == "__main__":
    unittest.main()
