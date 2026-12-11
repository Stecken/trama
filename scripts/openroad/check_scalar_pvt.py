"""Report the forward bundled-data margin for the routed Sky130HD scalar design."""
import json
from pathlib import Path

from collect_openroad_evidence import timing_path


def check_design(root: Path) -> dict:
    points = {}
    for corner in ("ff_n40C_1v95", "tt_025C_1v80", "ss_100C_1v60"):
        data = timing_path(root / corner / "data_max.json")
        request = timing_path(root / corner / "request_min.json")
        if not data or not request:
            raise ValueError(f"{corner} lacks a timed request or data path")
        points[corner] = {"data_max": data, "request_min": request,
                          "margin_ns": request["propagation_ns"] - data["propagation_ns"]}
    passed = all(p["margin_ns"] > 0 and min(p["data_max"]["slack_ns"], p["request_min"]["slack_ns"]) >= 0
                 for p in points.values())
    for corner, point in points.items():
        print(f"{root.name}/{corner}: margin {point['margin_ns']:.3f} ns; request slack {point['request_min']['slack_ns']:.3f} ns")
    return {"corners": points, "passed": passed}


def main() -> int:
    root = Path("build/openroad/measurements/scalar_sky130_pvt")
    designs = {name: check_design(root / name) for name in ("scalar_sky130", "scalar_sky130_guardband")}
    report = {"interconnect": "one extracted nominal SPEF per layout across three cell corners",
              "constraints": "data at most 4 ns, request at least 5 ns, positive forward separation",
              "designs": designs}
    (root / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if designs["scalar_sky130_guardband"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
