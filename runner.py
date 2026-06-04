import argparse
import json
import time
from pathlib import Path

from mobile_auto_doubao.adb_client import AdbClient
from mobile_auto_doubao.answer_capture import wait_for_answer
from mobile_auto_doubao.artifacts import save_state, set_capture_options
from mobile_auto_doubao.constants import DOUBAO_PACKAGE
from mobile_auto_doubao.doubao_app import create_new_chat, detect_blocked, ensure_app, send_question, set_thinking_mode
from mobile_auto_doubao.result_writer import create_aggregate, write_result
from mobile_auto_doubao.source_links import extract_sources
from mobile_auto_doubao.task_schema import load_task, summarize_task
from mobile_auto_doubao.time_utils import now_iso, stamp


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Doubao mobile automation through Python + adb.exe.")
    parser.add_argument("--task", required=True)
    parser.add_argument("--adb")
    parser.add_argument("--serial")
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def question_artifact_dir(output: str, session_name: str, index: int) -> str:
    base = Path(output).parent / "snapshots" / f"{session_name}-{index}-{stamp()}"
    base.mkdir(parents=True, exist_ok=True)
    return str(base)


def run_question(adb: AdbClient, task: dict, session_name: str, question_item: dict, index: int) -> dict:
    question = question_item["text"]
    output_dir = question_artifact_dir(task["output"], session_name, index)
    asked_at = now_iso()
    debug = {"notes": [], "artifactsDir": output_dir}
    try:
        ensure_app(adb, DOUBAO_PACKAGE)
        initial = save_state(adb, output_dir, "question-initial")
        blocked = detect_blocked(initial["nodes"])
        if blocked:
            return {
                "index": index,
                "question": question,
                "askedAt": asked_at,
                "finishedAt": now_iso(),
                "answer": "",
                "sources": [],
                "status": "blocked",
                "error": blocked,
                "debug": {**debug, "initialXml": initial["xml"], "screenshot": initial["screenshot"]},
            }
        if question_item["newChat"]:
            new_chat = create_new_chat(adb, output_dir)
        else:
            new_chat = {"created": False, "method": "skipped", "requested": False}
        debug["newChat"] = {"requested": question_item["newChat"], "result": new_chat}
        if question_item["newChat"] and not new_chat.get("created"):
            return {
                "index": index,
                "question": question,
                "askedAt": asked_at,
                "finishedAt": now_iso(),
                "answer": "",
                "sources": [],
                "status": "failed",
                "error": new_chat.get("error") or "new_chat_failed",
                "debug": debug,
            }
        if question_item["thinking"] is None:
            thinking = {"requested": None, "changed": False, "method": "skipped"}
        else:
            thinking = set_thinking_mode(adb, output_dir, question_item["thinking"])
        debug["thinking"] = thinking
        sent, send_debug = send_question(adb, question, output_dir)
        debug["send"] = send_debug
        if not sent:
            return {
                "index": index,
                "question": question,
                "askedAt": asked_at,
                "finishedAt": now_iso(),
                "answer": "",
                "sources": [],
                "status": "failed",
                "error": send_debug.get("error") or "send_failed",
                "debug": debug,
            }
        answer_result = wait_for_answer(adb, question, task["options"], output_dir)
        answer = answer_result["answer"]
        debug["answerSamples"] = answer_result["samples"]
        if answer_result.get("state"):
            debug["answerXml"] = answer_result["state"]["xml"]
            debug["screenshot"] = answer_result["state"].get("screenshot")
        source_result = extract_sources(adb, task["options"], output_dir) if answer else {"sources": [], "visibleSourceCount": 0, "attemptedCount": 0}
        sources = source_result["sources"]
        success_sources = [source for source in sources if source.get("status") == "success" and source.get("url")]
        debug["sourceExtraction"] = {"visibleSourceCount": source_result["visibleSourceCount"], "attemptedCount": source_result["attemptedCount"]}
        if answer and (not sources or len(success_sources) == len(sources)):
            status = "success"
        elif answer:
            status = "partial"
        else:
            status = "failed"
        return {
            "index": index,
            "question": question,
            "askedAt": asked_at,
            "finishedAt": now_iso(),
            "answer": answer,
            "sources": sources,
            "status": status,
            "error": None if answer else "answer_not_found",
            "debug": debug,
        }
    except Exception as exc:
        return {
            "index": index,
            "question": question,
            "askedAt": asked_at,
            "finishedAt": now_iso(),
            "answer": "",
            "sources": [],
            "status": "failed",
            "error": str(exc),
            "debug": debug,
        }


def run_task(task: dict) -> str:
    debug_options = task.get("options", {}).get("debug", {})
    set_capture_options(
        screenshots=bool(debug_options.get("screenshots", True)),
        current_focus=bool(debug_options.get("currentFocus", True)),
    )
    device = task["device"]
    adb = AdbClient(device.get("adb"), device.get("serial"))
    adb.resolve_serial()
    aggregate = create_aggregate(task)
    output = task["output"]
    for session_index, session in enumerate(task["sessions"], start=1):
        session_out = {"sessionName": session["sessionName"], "newChat": session["newChat"], "thinking": session["thinking"], "results": []}
        for question_index, question in enumerate(session["questions"], start=1):
            result = run_question(adb, task, session["sessionName"], question, question_index)
            result["debug"]["sessionIndex"] = session_index
            session_out["results"].append(result)
            partial = {**aggregate, "sessions": [*aggregate["sessions"], session_out], "finishedAt": now_iso()}
            write_result(output, partial)
            interval_ms = int(task["options"].get("intervalMs", 0))
            if interval_ms:
                time.sleep(interval_ms / 1000)
        aggregate["sessions"].append(session_out)
    write_result(output, aggregate, finished=True)
    return output


def main() -> None:
    args = parse_args()
    task = load_task(args.task)
    if args.adb:
        task["device"]["adb"] = args.adb
    if args.serial:
        task["device"]["serial"] = args.serial
    if args.dry_run:
        print(json.dumps({"dryRun": True, "taskPath": str(Path(args.task).resolve()), "summary": summarize_task(task)}, ensure_ascii=False, indent=2))
        return
    output = run_task(task)
    print(json.dumps({"status": "finished", "output": output}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
