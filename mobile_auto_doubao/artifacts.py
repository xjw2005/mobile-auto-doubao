from pathlib import Path

from .adb_client import AdbClient
from .time_utils import stamp
from .ui_xml import collect_nodes, extract_urls_from_nodes


_CAPTURE_OPTIONS = {"screenshots": True, "currentFocus": True}


def set_capture_options(screenshots: bool = True, current_focus: bool = True) -> None:
    _CAPTURE_OPTIONS["screenshots"] = screenshots
    _CAPTURE_OPTIONS["currentFocus"] = current_focus


def save_state(adb: AdbClient, output_dir: str | Path, label: str) -> dict:
    base = Path(output_dir)
    base.mkdir(parents=True, exist_ok=True)
    ts = stamp()
    xml = adb.dump_xml()
    nodes = collect_nodes(xml)
    xml_path = base / f"{label}-{ts}.xml"
    screenshot_path = base / f"{label}-{ts}.png"
    xml_path.write_text(xml, encoding="utf-8")
    screenshot = None
    if _CAPTURE_OPTIONS["screenshots"]:
        screenshot = str(screenshot_path) if adb.screenshot(screenshot_path) else None
    current_focus = adb.current_focus() if _CAPTURE_OPTIONS["currentFocus"] else ""
    return {
        "xml": str(xml_path),
        "screenshot": screenshot,
        "nodes": nodes,
        "urls": extract_urls_from_nodes(nodes),
        "currentFocus": current_focus,
    }
