import time

from .adb_client import AdbClient
from .artifacts import save_state
from .constants import INPUT_ID, REFERENCE_CONTENT_ID, REFERENCE_TITLE_ID, SHARE_BUTTON_ID
from .doubao_app import center, clear_input_if_visible
from .ui_xml import extract_urls_from_text, find_nodes, visible_source_items


def paste_clipboard_into_input_and_read(adb: AdbClient, output_dir: str, label: str) -> dict:
    state = save_state(adb, output_dir, f"{label}-before-paste")
    input_nodes = find_nodes(state["nodes"], resource_id=INPUT_ID)
    if not input_nodes:
        return {"urls": [], "error": "input_not_found", "state": state}
    x, y = center(input_nodes[-1])
    adb.tap(x, y)
    time.sleep(0.3)
    adb.keyevent(279)
    time.sleep(0.8)
    pasted = save_state(adb, output_dir, f"{label}-after-paste")
    urls = []
    for node in find_nodes(pasted["nodes"], resource_id=INPUT_ID):
        urls.extend(extract_urls_from_text(node.get("text", "")))
    clear_result = clear_input_if_visible(adb, pasted["nodes"], verify=True)
    return {"urls": list(dict.fromkeys(urls)), "state": pasted, "clear": clear_result}


def expand_references_if_needed(adb: AdbClient, nodes: list[dict], output_dir: str) -> dict:
    items = visible_source_items(nodes, REFERENCE_CONTENT_ID)
    if items:
        return {"expanded": False, "reason": "source_items_already_visible", "items": items}
    title_nodes = find_nodes(nodes, resource_id=REFERENCE_TITLE_ID)
    if not title_nodes:
        title_nodes = find_nodes(nodes, text_contains="资料作为参考")
    if not title_nodes:
        return {"expanded": False, "reason": "reference_title_not_found", "items": []}
    x, y = center(title_nodes[0])
    adb.tap(x, y)
    time.sleep(1.2)
    expanded = save_state(adb, output_dir, "sources-after-expand-references")
    return {
        "expanded": True,
        "tap": {"x": x, "y": y, "bounds": title_nodes[0].get("bounds", "")},
        "items": visible_source_items(expanded["nodes"], REFERENCE_CONTENT_ID),
        "state": expanded,
    }


def resolve_source_limit(source_limit, item_count: int) -> int:
    if isinstance(source_limit, str) and source_limit.lower() == "all":
        return item_count
    return min(int(source_limit), item_count)


def extract_sources(adb: AdbClient, options: dict, output_dir: str) -> dict:
    initial = save_state(adb, output_dir, "sources-initial")
    clear_input_if_visible(adb, initial["nodes"], verify=True)
    initial = save_state(adb, output_dir, "sources-after-input-clear")
    expand = expand_references_if_needed(adb, initial["nodes"], output_dir)
    items = expand["items"]
    limit = resolve_source_limit(options.get("sourceLimit", 5), len(items))
    sources = []
    for index, item in enumerate(items[:limit], start=1):
        source = {
            "index": index,
            "title": item["title"],
            "url": "",
            "method": "share_copy_paste_read",
            "status": "pending",
            "error": None,
            "debug": {"sourceTap": {"x": item["centerX"], "y": item["centerY"], "bounds": item["bounds"]}},
        }
        try:
            adb.tap(item["centerX"], item["centerY"])
            time.sleep(4.0)
            source_page = save_state(adb, output_dir, f"source-{index}-page")
            share_nodes = find_nodes(source_page["nodes"], resource_id=SHARE_BUTTON_ID)
            if not share_nodes:
                source.update({"status": "unsupported", "error": "share_button_not_found"})
                adb.keyevent(4)
                time.sleep(1.0)
                sources.append(source)
                continue
            x, y = center(share_nodes[-1])
            adb.tap(x, y)
            time.sleep(1.5)
            share_sheet = save_state(adb, output_dir, f"source-{index}-share-sheet")
            copy_nodes = find_nodes(share_sheet["nodes"], text_contains="复制链接")
            if not copy_nodes:
                source.update({"status": "unsupported", "error": "copy_link_not_found"})
                adb.keyevent(4)
                time.sleep(0.5)
                adb.keyevent(4)
                time.sleep(1.0)
                sources.append(source)
                continue
            x, y = center(copy_nodes[0])
            adb.tap(x, y)
            time.sleep(1.0)
            adb.keyevent(4)
            time.sleep(1.0)
            paste = paste_clipboard_into_input_and_read(adb, output_dir, f"source-{index}")
            urls = paste.get("urls", [])
            clear_result = paste.get("clear", {})
            if urls and clear_result.get("clear", {}).get("verified") is not False:
                source.update({"url": urls[0], "status": "success"})
            elif urls:
                source.update({"url": urls[0], "status": "failed", "error": "input_clear_failed_after_paste"})
            else:
                source.update({"status": "no_url_found", "error": paste.get("error") or "no_url_after_paste"})
            source["debug"].update({
                "sourcePageXml": source_page["xml"],
                "shareSheetXml": share_sheet["xml"],
                "pasteStateXml": paste.get("state", {}).get("xml"),
                "clear": clear_result,
            })
            if source.get("error") == "input_clear_failed_after_paste":
                sources.append(source)
                break
        except Exception as exc:
            source.update({"status": "failed", "error": str(exc)})
            adb.keyevent(4)
            time.sleep(1.0)
        sources.append(source)
    return {"sources": sources, "visibleSourceCount": len(items), "attemptedCount": limit, "referenceExpansion": {key: value for key, value in expand.items() if key not in {"items", "state"}}}
