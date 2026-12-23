"""Structural, modularity, security, plist, CI, and proto-parity tests for the SwiftUI iOS app."""

from __future__ import annotations

import plistlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IOS_DIR = ROOT / "ios-app"
APP_DIR = IOS_DIR / "MissionControlApp"
CI_WORKFLOW = ROOT / ".github" / "workflows" / "build-ios.yml"
CODEMAGIC_YAML = ROOT / "codemagic.yaml"

EXPECTED_FILES = [
    ROOT / "proto" / "generate_swift.sh",
    CI_WORKFLOW,
    CODEMAGIC_YAML,
    IOS_DIR / "Package.swift",
    IOS_DIR / "project.yml",
    IOS_DIR / "Info.plist",
    IOS_DIR / "Info.plist.snippet",
    IOS_DIR / "README_XCODE.md",
    APP_DIR / "Resources" / "Assets.xcassets" / "Contents.json",
    APP_DIR / "Core" / "KeychainStore.swift",
    APP_DIR / "Core" / "AppModels.swift",
    APP_DIR / "Core" / "TransportProtocol.swift",
    APP_DIR / "Core" / "GRPCMapping.swift",
    APP_DIR / "Core" / "GRPCTransport.swift",
    APP_DIR / "Core" / "AudioRecorderManager.swift",
    APP_DIR / "Models" / "AppState.swift",
    APP_DIR / "App" / "BiometricGateView.swift",
    APP_DIR / "App" / "MissionControlApp.swift",
    APP_DIR / "Views" / "MainTabView.swift",
    APP_DIR / "Views" / "DashboardView.swift",
    APP_DIR / "Views" / "TelemetryRTXView.swift",
    APP_DIR / "Views" / "CommandSTTView.swift",
    APP_DIR / "Views" / "ApprovalsView.swift",
    APP_DIR / "Views" / "SettingsView.swift",
]


def _extract_proto_rpcs() -> list[str]:
    proto_text = (ROOT / "proto" / "mission_control.proto").read_text(encoding="utf-8")
    return re.findall(r"^\s*rpc\s+(\w+)\s*\(", proto_text, flags=re.MULTILINE)


def _strip_strings_and_comments(src: str) -> str:
    pattern = re.compile(r'"(?:\\.|[^"\\])*"|//.*')
    return pattern.sub(lambda m: '""' if m.group(0).startswith('"') else "", src)


def test_ios_expected_files_exist() -> None:
    missing = [str(p.relative_to(ROOT)) for p in EXPECTED_FILES if not p.exists()]
    assert not missing, f"Missing iOS files: {missing}"


def test_swift_files_modular_and_balanced() -> None:
    swift_files = sorted(APP_DIR.rglob("*.swift"))
    assert len(swift_files) >= 14
    for path in swift_files:
        text = path.read_text(encoding="utf-8")
        lines = text.splitlines()
        assert len(lines) <= 250, f"{path.relative_to(ROOT)} has {len(lines)} lines (>250)"
        cleaned = _strip_strings_and_comments(text)
        assert cleaned.count("{") == cleaned.count("}"), f"Unbalanced braces in {path.name}"
        assert cleaned.count("(") == cleaned.count(")"), f"Unbalanced parens in {path.name}"


def test_ios_security_and_observable_markers() -> None:
    keychain = (APP_DIR / "Core" / "KeychainStore.swift").read_text(encoding="utf-8")
    assert "SecItemAdd" in keychain and "SecItemCopyMatching" in keychain and "SecItemDelete" in keychain

    biometric = (APP_DIR / "App" / "BiometricGateView.swift").read_text(encoding="utf-8")
    assert "LAContext" in biometric and "deviceOwnerAuthentication" in biometric

    app_state = (APP_DIR / "Models" / "AppState.swift").read_text(encoding="utf-8")
    assert "@Observable" in app_state and "KeychainStore" in app_state


def test_grpc_mapping_and_transport_contract() -> None:
    mapping = (APP_DIR / "Core" / "GRPCMapping.swift").read_text(encoding="utf-8")
    assert "a.payloadJson" in mapping and "t.lanIp" in mapping and "t.tailscaleIp" in mapping
    assert "a.payloadJSON" not in mapping and "t.lanIP" not in mapping and "t.tailscaleIP" not in mapping

    rpcs = _extract_proto_rpcs()
    assert len(rpcs) == 16
    transport = (APP_DIR / "Core" / "GRPCTransport.swift").read_text(encoding="utf-8")
    assert "GRPCChannelPool" in transport
    transport_lower = transport.lower()
    for rpc_name in rpcs:
        assert rpc_name.lower() in transport_lower, f"RPC '{rpc_name}' missing in GRPCTransport.swift"


def test_info_plist_and_cloud_build_workflow() -> None:
    plist_bytes = (IOS_DIR / "Info.plist").read_bytes()
    plist = plistlib.loads(plist_bytes)
    for key in ("NSFaceIDUsageDescription", "NSMicrophoneUsageDescription", "NSLocalNetworkUsageDescription"):
        assert key in plist and str(plist[key]).strip(), f"Missing Info.plist key: {key}"

    ci = CI_WORKFLOW.read_text(encoding="utf-8")
    for required in ("1.24.2", "generate_swift.sh", "xcodegen", "xcodebuild", "upload-artifact"):
        assert required in ci, f"Missing '{required}' in build-ios.yml"

    cm = CODEMAGIC_YAML.read_text(encoding="utf-8")
    for required in ("mac_mini_m2", "1.24.2", "generate_swift.sh", "xcodegen", "xcodebuild", "MissionControl-v2-unsigned.ipa"):
        assert required in cm, f"Missing '{required}' in codemagic.yaml"


def test_ios_has_no_hardcoded_legacy_model_ids() -> None:
    forbidden = ("gemini-3.8", "gemini-3.5", "gemini-2.5", "gemini-3.1", "gemini-3-flash", "gemini-4-", "grok-3")
    for path in IOS_DIR.rglob("*"):
        if path.is_file() and path.suffix in {".swift", ".md", ".plist", ".snippet", ".yml"}:
            lower = path.read_text(encoding="utf-8").lower()
            for token in forbidden:
                assert token not in lower, f"Forbidden model ID '{token}' found in {path.relative_to(ROOT)}"
