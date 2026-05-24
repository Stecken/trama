from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama.cli import main
from trama.toolchain import (
    detect_wsl,
    parse_wsl_list,
    resolve_tool,
    selected_backend,
    windows_to_wsl_path,
)


class ToolchainTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
