import json
from pathlib import Path

from mobile_auto_doubao.task_schema import load_task, normalize_task, summarize_task
from mobile_auto_doubao.ui_xml import extract_urls_from_text, parse_bounds


def test_schema():
    task = load_task("tasks/example.json")
    summary = summarize_task(task)
    assert summary["totalSessions"] == 1
    assert summary["totalQuestions"] == 1
    assert summary["sessions"][0]["newChat"] is True
    assert summary["sessions"][0]["thinking"] is None
    assert summary["sessions"][0]["questions"][0]["newChat"] is True


def test_schema_flags():
    task = normalize_task({
        "thinking": True,
        "sessions": [
            {
                "sessionName": "reuse",
                "newChat": False,
                "thinking": False,
                "questions": [
                    "复用当前对话",
                    {"text": "新开并深思", "newChat": True, "thinking": True},
                ],
            }
        ],
    })
    session = task["sessions"][0]
    assert session["newChat"] is False
    assert session["thinking"] is False
    assert session["questions"][0] == {"text": "复用当前对话", "newChat": False, "thinking": False}
    assert session["questions"][1] == {"text": "新开并深思", "newChat": True, "thinking": True}
    summary = summarize_task(task)
    assert summary["sessions"][0]["newChat"] is False
    assert summary["sessions"][0]["questions"][1]["thinking"] is True


def test_schema_thinking_null():
    task = normalize_task({
        "thinking": None,
        "sessions": [{"sessionName": "q", "newChat": True, "thinking": None, "questions": ["不碰思考"]}],
    })
    question = task["sessions"][0]["questions"][0]
    assert task["thinking"] is None
    assert task["sessions"][0]["thinking"] is None
    assert question["thinking"] is None


def test_schema_source_limit_all():
    task = normalize_task({
        "sessions": [{"sessionName": "q", "newChat": True, "questions": ["抓全部来源"]}],
        "options": {"sourceLimit": "all"},
    })
    assert task["options"]["sourceLimit"] == "all"


def test_ui_helpers():
    assert parse_bounds("[1,2][5,8]") == {"left": 1, "top": 2, "right": 5, "bottom": 8, "centerX": 3, "centerY": 5}
    urls = extract_urls_from_text("复制 https://example.com/a?b=1 链接")
    assert urls == ["https://example.com/a?b=1"]


if __name__ == "__main__":
    test_schema()
    test_schema_flags()
    test_schema_thinking_null()
    test_schema_source_limit_all()
    test_ui_helpers()
    print(json.dumps({"status": "ok", "tests": 5, "cwd": str(Path.cwd())}, ensure_ascii=False))
