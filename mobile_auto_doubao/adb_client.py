import subprocess
from pathlib import Path

from .constants import DEFAULT_ADB, DEFAULT_SERIAL


class AdbError(RuntimeError):
    pass


class AdbClient:
    def __init__(self, adb: str = DEFAULT_ADB, serial: str | None = DEFAULT_SERIAL):
        self.adb = adb
        self.serial = serial

    def command(self, args: list[str], check: bool = True, text: bool = True) -> subprocess.CompletedProcess:
        command = [self.adb]
        if self.serial:
            command.extend(["-s", self.serial])
        command.extend(args)
        result = subprocess.run(command, capture_output=True, text=text)
        if check and result.returncode != 0:
            stderr = result.stderr if isinstance(result.stderr, str) else ""
            stdout = result.stdout if isinstance(result.stdout, str) else ""
            raise AdbError(stderr.strip() or stdout.strip() or f"adb failed: {command}")
        return result

    def devices(self) -> list[str]:
        result = subprocess.run([self.adb, "devices"], capture_output=True, text=True, check=True)
        devices = []
        for line in result.stdout.splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2 and parts[1] == "device":
                devices.append(parts[0])
        return devices

    def resolve_serial(self) -> str:
        if self.serial:
            return self.serial
        devices = self.devices()
        if not devices:
            raise AdbError("No connected adb device found.")
        self.serial = devices[0]
        return self.serial

    def tap(self, x: int, y: int) -> None:
        self.command(["shell", "input", "tap", str(x), str(y)])

    def keyevent(self, code: int) -> None:
        self.command(["shell", "input", "keyevent", str(code)])

    def text(self, value: str) -> None:
        escaped = value.replace("%", "%s").replace(" ", "%s")
        self.command(["shell", "input", "text", escaped])

    def broadcast_text(self, value: str) -> None:
        self.command(["shell", "am", "broadcast", "-a", "ADB_INPUT_TEXT", "--es", "msg", value])

    def broadcast_clear_text(self) -> None:
        self.command(["shell", "am", "broadcast", "-a", "ADB_CLEAR_TEXT"])

    def list_imes(self) -> list[str]:
        result = self.command(["shell", "ime", "list", "-s"])
        return [line.strip() for line in result.stdout.splitlines() if line.strip()]

    def current_ime(self) -> str:
        return self.command(["shell", "settings", "get", "secure", "default_input_method"], check=False).stdout.strip()

    def set_ime(self, ime: str) -> None:
        self.command(["shell", "ime", "set", ime])

    def dump_xml(self) -> str:
        remote = "/sdcard/mobile-auto-doubao-window.xml"
        self.command(["shell", "uiautomator", "dump", remote])
        return self.command(["shell", "cat", remote]).stdout

    def screenshot(self, path: str | Path) -> bool:
        result = self.command(["exec-out", "screencap", "-p"], check=False, text=False)
        if result.returncode != 0:
            return False
        Path(path).write_bytes(result.stdout)
        return True

    def current_focus(self) -> str:
        result = self.command(["shell", "dumpsys", "window"], check=False)
        lines = [line.strip() for line in result.stdout.splitlines() if "mCurrentFocus" in line or "mFocusedApp" in line]
        return "\n".join(lines)

    def start_app(self, package: str) -> None:
        self.command(["shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"])
