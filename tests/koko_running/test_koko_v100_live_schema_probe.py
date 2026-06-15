from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
PROBE_PATH = PACKAGE_DIR / "koko_v100_live_schema_probe.py"
RESULT_PATH = PACKAGE_DIR / "out" / "koko_v100_live_schema_probe_result.json"
REPORT_PATH = PACKAGE_DIR / "out" / "koko_v100_live_schema_probe_report.md"
SHAPES_PATH = PACKAGE_DIR / "out" / "koko_v100_live_schema_probe_shapes.json"


def load_probe_module():
    spec = importlib.util.spec_from_file_location("koko_v100_live_schema_probe", PROBE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def probe_result() -> dict:
    if RESULT_PATH.exists():
        return json.loads(RESULT_PATH.read_text(encoding="utf-8"))
    module = load_probe_module()
    return module.run_probe()


def test_live_schema_probe_result_has_required_contract_fields():
    result = probe_result()
    required = {
        "schema_version",
        "run_id",
        "dry_run",
        "live_probe_attempted",
        "live_business_actions_executed",
        "max_samples_or_items",
        "secret_values_printed",
        "secret_files_read",
        "scripts_modified",
        "status",
        "block_reason",
        "next_action",
        "probes",
    }
    assert required <= set(result)
    assert result["schema_version"] == "koko_running.v1_0_0.live_schema_probe.v1"
    assert result["live_business_actions_executed"] is False
    assert result["max_samples_or_items"] == 1
    assert result["secret_values_printed"] is False
    assert result["status"] in {"passed", "partial", "blocked", "failed"}
    assert set(result["probes"]) == {
        "amazon",
        "temu",
        "aliprice_reverse_lookup",
        "ali1688",
        "dianxiaomi_queue_dry_run",
    }
    for probe in result["probes"].values():
        assert {"attempted", "status", "source_tool_or_endpoint_redacted", "raw_shape_summary"} <= set(probe)
        assert {"normalized_preview", "pending_mapping_updates", "warnings", "blocker"} <= set(probe)


def test_temu_probe_is_reference_only_even_when_live_shape_passes():
    temu = probe_result()["probes"]["temu"]
    if temu["status"] != "passed":
        assert temu["blocker"]
        return
    preview = temu["normalized_preview"]
    assert preview["source_platform"] == "temu"
    assert preview["listing_policy"] == "reference_only"
    assert preview["collection_eligibility"] == "not_eligible"
    assert preview["listing_allowed"] is False


def test_dianxiaomi_queue_dry_run_has_no_temu_source():
    dxm = probe_result()["probes"]["dianxiaomi_queue_dry_run"]
    assert dxm["attempted"] is True
    assert dxm["source_tool_or_endpoint_redacted"].startswith("local://")
    if dxm["status"] == "passed":
        preview = dxm["normalized_preview"]
        assert preview["dry_run"] is True
        assert preview["source_platform"] == "amazon"
        assert "temu" not in json.dumps(preview, ensure_ascii=False).lower()


def test_sensitive_scan_helper_finds_no_leaks_in_probe_outputs():
    module = load_probe_module()
    if not (RESULT_PATH.exists() and REPORT_PATH.exists() and SHAPES_PATH.exists()):
        return
    combined = "\n".join(path.read_text(encoding="utf-8") for path in [RESULT_PATH, REPORT_PATH, SHAPES_PATH])
    assert not module.SENSITIVE_PATTERN.search(combined)
    extra_patterns = [
        re.compile(r"AKIA[0-9A-Z]{16}"),
        re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
        re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
    ]
    assert all(pattern.search(combined) is None for pattern in extra_patterns)
