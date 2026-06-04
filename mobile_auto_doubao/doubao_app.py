import time

from .adb_client import AdbClient
from .artifacts import save_state
from .constants import ADB_KEYBOARD_IME, DOUBAO_PACKAGE, INPUT_ID, ACTION_SEND_ID
from .ui_xml import find_nodes, visible_texts


LOGIN_KEYWORDS = ("登录", "手机号", "验证码", "注册", "同意并")
NEW_CHAT_KEYWORDS = ("新对话", "新建", "开启新对话")
CREATE_NEW_CHAT_KEYWORDS = ("创建新对话",)
THINKING_TEXT = "深度思考"
SEND_TEXTS = ("发送",)


def detect_blocked(nodes: list[dict]) -> str | None:
    text = "\n".join(visible_texts(nodes))
    for keyword in LOGIN_KEYWORDS:
        if keyword in text:
            return "login_required"
    return None


def center(node: dict) -> tuple[int, int]:
    bounds = node["parsedBounds"]
    return bounds["centerX"], bounds["centerY"]


def ensure_app(adb: AdbClient, package: str = DOUBAO_PACKAGE) -> None:
    focus = adb.current_focus()
    if package not in focus:
        adb.start_app(package)
        time.sleep(2.5)


def tap_first_by_text(adb: AdbClient, nodes: list[dict], keywords: tuple[str, ...]) -> bool:
    for keyword in keywords:
        for node in find_nodes(nodes, text_contains=keyword):
            x, y = center(node)
            adb.tap(x, y)
            return True
    return False


def tap_top_right_plus(adb: AdbClient, nodes: list[dict]) -> bool:
    candidates = []
    for node in nodes:
        bounds = node.get("parsedBounds")
        if not bounds:
            continue
        text = node.get("text", "") + node.get("content_desc", "")
        if "+" in text or "加" in text or node.get("clickable") == "true":
            if bounds["centerX"] > 430 and bounds["centerY"] < 130:
                candidates.append(node)
    if not candidates:
        return False
    candidate = sorted(candidates, key=lambda item: item["parsedBounds"]["centerX"], reverse=True)[0]
    x, y = center(candidate)
    adb.tap(x, y)
    return True


def has_input(nodes: list[dict]) -> bool:
    return bool(find_nodes(nodes, resource_id=INPUT_ID))


def containing_clickable_node(nodes: list[dict], child: dict) -> dict | None:
    child_bounds = child.get("parsedBounds")
    if not child_bounds:
        return None
    containing = []
    for node in nodes:
        bounds = node.get("parsedBounds")
        if not bounds or node.get("clickable") != "true":
            continue
        if (bounds["left"] <= child_bounds["centerX"] <= bounds["right"]
                and bounds["top"] <= child_bounds["centerY"] <= bounds["bottom"]):
            area = (bounds["right"] - bounds["left"]) * (bounds["bottom"] - bounds["top"])
            containing.append((area, node))
    if not containing:
        return None
    return sorted(containing, key=lambda item: item[0])[0][1]


def tap_text_or_container(adb: AdbClient, nodes: list[dict], text: str) -> bool:
    matches = find_nodes(nodes, text_contains=text)
    if not matches:
        return False
    match = matches[-1]
    target = containing_clickable_node(nodes, match) or match
    x, y = center(target)
    adb.tap(x, y)
    return True


def tap_send_button(adb: AdbClient, nodes: list[dict]) -> bool:
    send_nodes = find_nodes(nodes, resource_id=ACTION_SEND_ID)
    if not send_nodes:
        return False
    x, y = center(send_nodes[-1])
    adb.tap(x, y)
    return True


def is_new_chat_page(nodes: list[dict]) -> bool:
    if not has_input(nodes):
        return False
    if not find_nodes(nodes, text_contains=THINKING_TEXT):
        return False
    return bool(find_nodes(nodes, text_exact="聊聊新话题"))


def is_chat_list_page(nodes: list[dict]) -> bool:
    return bool(find_nodes(nodes, text_exact="对话") and find_nodes(nodes, text_exact="豆包"))


def navigate_to_chat_list(adb: AdbClient, output_dir: str, max_steps: int = 4) -> dict:
    states = []
    for step in range(max_steps + 1):
        state = save_state(adb, output_dir, f"new-chat-list-step-{step}")
        texts = visible_texts(state["nodes"])
        states.append({"step": step, "xml": state["xml"], "texts": texts[:8]})
        if is_chat_list_page(state["nodes"]):
            return {"ok": True, "method": "back-loop", "steps": states, "state": state}
        if step == max_steps:
            break
        adb.keyevent(4)
        time.sleep(0.8)
    return {"ok": False, "method": "back-loop", "steps": states}


def create_new_chat(adb: AdbClient, output_dir: str) -> dict:
    before = save_state(adb, output_dir, "new-chat-before")
    if detect_blocked(before["nodes"]):
        return {"created": False, "method": "blocked", "error": detect_blocked(before["nodes"])}
    if is_new_chat_page(before["nodes"]):
        return {"created": True, "method": "already-blank-new-chat"}
    if tap_first_by_text(adb, before["nodes"], CREATE_NEW_CHAT_KEYWORDS):
        time.sleep(1.5)
        after = save_state(adb, output_dir, "new-chat-after-create")
        return {"created": is_new_chat_page(after["nodes"]) or has_input(after["nodes"]), "method": "visible-create-control"}
    chat_list = navigate_to_chat_list(adb, output_dir)
    if not chat_list["ok"]:
        return {"created": False, "method": "navigate-list", "error": "chat_list_not_reached", "steps": chat_list["steps"]}
    list_state = chat_list["state"]
    if tap_top_right_plus(adb, list_state["nodes"]):
        time.sleep(0.8)
        after_plus = save_state(adb, output_dir, "new-chat-after-plus")
        if tap_first_by_text(adb, after_plus["nodes"], CREATE_NEW_CHAT_KEYWORDS):
            time.sleep(1.5)
            after_create = save_state(adb, output_dir, "new-chat-after-create")
            return {"created": is_new_chat_page(after_create["nodes"]) or has_input(after_create["nodes"]), "method": "list-plus-create", "navigation": {"method": chat_list["method"]}}
        return {"created": False, "method": "list-plus", "error": "create_new_chat_menu_item_not_found"}
    return {"created": False, "method": "list-plus", "error": "top_right_plus_not_found"}


def thinking_selected(nodes: list[dict]) -> bool | None:
    for node in find_nodes(nodes, text_contains=THINKING_TEXT):
        text = " ".join([node.get("text", ""), node.get("content_desc", "")])
        if any(mark in text for mark in ("已开启", "已选择", "选中", "关闭深度思考")):
            return True
        if node.get("selected") == "true" or node.get("checked") == "true":
            return True
        if node.get("selected") == "false" or node.get("checked") == "false":
            return False
    return None


def thinking_chip_target(nodes: list[dict]) -> tuple[int, int, str] | None:
    matches = find_nodes(nodes, text_contains=THINKING_TEXT)
    if not matches:
        return None
    match = matches[-1]
    target = containing_clickable_node(nodes, match)
    if target:
        x, y = center(target)
        return x, y, target.get("bounds", "")
    bounds = match.get("parsedBounds")
    if not bounds:
        return None
    return max(18, bounds["left"] - 45), bounds["centerY"], match.get("bounds", "")


def set_thinking_mode(adb: AdbClient, output_dir: str, enabled: bool) -> dict:
    before = save_state(adb, output_dir, "thinking-before")
    nodes = before["nodes"]
    current = thinking_selected(nodes)
    if not enabled:
        if current is False:
            return {"requested": enabled, "changed": False, "verified": True, "state": current}
        target = thinking_chip_target(nodes)
        if not target:
            return {"requested": enabled, "changed": False, "verified": False, "error": "thinking_chip_not_found"}
        x, y, bounds = target
        adb.tap(x, y)
        time.sleep(0.8)
        after = save_state(adb, output_dir, "thinking-after")
        new_state = thinking_selected(after["nodes"])
        return {"requested": enabled, "changed": True, "verified": new_state is False, "stateBefore": current, "stateAfter": new_state, "tap": {"x": x, "y": y, "bounds": bounds}}
    target = thinking_chip_target(nodes)
    if not target:
        return {"requested": enabled, "changed": False, "verified": False, "error": "thinking_chip_not_found"}
    x, y, bounds = target
    adb.tap(x, y)
    time.sleep(1.2)
    after = save_state(adb, output_dir, "thinking-after")
    new_state = thinking_selected(after["nodes"])
    return {
        "requested": enabled,
        "changed": True,
        "verified": new_state is True,
        "stateBefore": current,
        "stateAfter": new_state,
        "tap": {"x": x, "y": y, "bounds": bounds},
        "reason": None if new_state is True else "state_not_exposed_in_xml_or_visual_only",
    }


def input_texts_from_xml(adb: AdbClient) -> list[str]:
    nodes = find_nodes(__import__("mobile_auto_doubao.ui_xml", fromlist=["collect_nodes"]).collect_nodes(adb.dump_xml()), resource_id=INPUT_ID)
    return [node.get("text", "") for node in nodes]


def input_is_empty_text(text: str) -> bool:
    return not text or text in {"发消息...", "发消息或按住说话..."}


def clear_focused_text(adb: AdbClient, verify: bool = False) -> dict:
    result = {"method": "adb_clear_text", "verified": False, "fallback": False}
    try:
        previous_ime = adb.current_ime()
        if previous_ime != ADB_KEYBOARD_IME:
            adb.set_ime(ADB_KEYBOARD_IME)
        adb.broadcast_clear_text()
        time.sleep(0.4)
        if not verify:
            return result
        texts = input_texts_from_xml(adb)
        result["textsAfterClear"] = texts
        if texts and all(input_is_empty_text(text) for text in texts):
            result["verified"] = True
            return result
    except Exception as exc:
        result["error"] = str(exc)
    result["fallback"] = True
    adb.keyevent(123)
    for _ in range(320):
        adb.keyevent(67)
    time.sleep(0.3)
    if verify:
        texts = input_texts_from_xml(adb)
        result["textsAfterFallback"] = texts
        result["verified"] = bool(texts) and all(input_is_empty_text(text) for text in texts)
    return result


def clear_input_if_visible(adb: AdbClient, nodes: list[dict], verify: bool = False) -> dict:
    input_nodes = find_nodes(nodes, resource_id=INPUT_ID)
    if not input_nodes:
        return {"ok": False, "error": "input_not_found"}
    x, y = center(input_nodes[-1])
    adb.tap(x, y)
    time.sleep(0.3)
    clear = clear_focused_text(adb, verify=verify)
    return {"ok": True, "tap": {"x": x, "y": y, "bounds": input_nodes[-1].get("bounds", "")}, "clear": clear}


def focus_input(adb: AdbClient, nodes: list[dict]) -> bool:
    input_nodes = find_nodes(nodes, resource_id=INPUT_ID)
    if not input_nodes:
        return False
    x, y = center(input_nodes[-1])
    adb.tap(x, y)
    time.sleep(0.5)
    return True


def type_question(adb: AdbClient, question: str) -> dict:
    imes = adb.list_imes()
    if ADB_KEYBOARD_IME not in imes:
        return {"ok": False, "error": "adb_keyboard_not_installed", "availableImes": imes}
    previous_ime = adb.current_ime()
    adb.set_ime(ADB_KEYBOARD_IME)
    time.sleep(0.5)
    adb.broadcast_text(question)
    time.sleep(0.8)
    if previous_ime and previous_ime != ADB_KEYBOARD_IME:
        adb.set_ime(previous_ime)
    state = adb.dump_xml()
    if question not in state:
        return {"ok": False, "error": "question_text_not_visible_after_adb_keyboard_input", "previousIme": previous_ime}
    return {"ok": True, "method": "adb_keyboard", "previousIme": previous_ime}


def send_question(adb: AdbClient, question: str, output_dir: str) -> tuple[bool, dict]:
    state = save_state(adb, output_dir, "before-send")
    blocked = detect_blocked(state["nodes"])
    if blocked:
        return False, {"error": blocked, "state": state}
    if not focus_input(adb, state["nodes"]):
        return False, {"error": "input_not_found", "state": state}
    clear_focused_text(adb)
    input_result = type_question(adb, question)
    if not input_result.get("ok"):
        return False, {"error": input_result.get("error"), "input": input_result, "state": state}
    time.sleep(0.5)
    after_type = save_state(adb, output_dir, "after-type")
    if tap_send_button(adb, after_type["nodes"]):
        time.sleep(1.0)
        return True, {"method": "action-send-button", "input": input_result, "state": after_type}
    return False, {"error": "send_button_not_found", "input": input_result, "state": after_type}
