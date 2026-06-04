# mobile-auto-doubao

Small Android emulator probes for Doubao mobile automation research.

## Runner

Run task JSON through the Python + ADB mobile runner:

```bash
python3 runner.py --task tasks/example.json --dry-run
python3 runner.py --task tasks/example.json
```

The runner uses one fresh Doubao chat per question and writes aggregate JSON to the task's `output` path.

Chinese question input requires ADB Keyboard on the emulator:

```text
com.android.adbkeyboard/.AdbIME
```

If it is missing, live runs return `adb_keyboard_not_installed`. AutoJS is not used.

Task examples:

```text
tasks/example.json
tasks/two-questions.example.json
```

Skill wrapper:

```text
/home/xjw2005123/.config/opencode/skills/doubao-mobile-automation/SKILL.md
```

## Current scripts

### Probe current UI for URLs

Read-only. Dumps the current Android UI XML and searches visible text, resource ids, and content descriptions for real `http(s)` URLs.

```bash
python3 scripts/probe_current_ui_urls_adb.py --serial emulator-5556
```

### Probe source items by clicking

Clicks visible Doubao source list items one by one, dumps the opened page UI, searches for real URLs, then presses Back to return.

```bash
python3 scripts/probe_source_urls_by_click_adb.py --serial emulator-5556 --limit 3 --wait-seconds 5
```

This script only clicks source entries with resource id:

```text
com.larus.nova:id/tv_reference_content
```

It does not click login, share, publish, or send buttons.

### Extract real links through share-copy

Clicks each visible source item, taps the page share button, taps `复制链接`, returns to the chat page, pastes the copied value into the input box without sending, reads the pasted URL from UI XML, then clears the input.

```bash
python3 scripts/probe_source_urls_by_share_copy_adb.py --serial emulator-5556 --limit 3
```

This is slower than reading the clipboard directly, but Android restricts ADB shell clipboard reads on this emulator. The paste-read step is the current no-extra-APK workaround.

## Probe result so far

On the tested Doubao Android source list:

- The source list exposes titles in UI XML.
- The source list does not expose real `http(s)` URLs.
- Clicking the first 3 source items opened source pages, including Douyin WebView pages.
- The opened pages still did not expose real `http(s)` URLs in UI XML.
- No `webview_devtools_remote_*` socket was visible from `/proc/net/unix`, so direct WebView CDP URL extraction is not currently available.
- The share-copy route can extract real links. The first 3 tested source items succeeded.

Evidence:

```text
outputs/url-probe-20260603-134433.json
outputs/source-click-probe/source-click-probe-20260603-145054.json
outputs/source-share-copy-clean/source-share-copy-20260603-150950.json
```
