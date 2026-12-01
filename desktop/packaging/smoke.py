"""Launch the built public executable and prove a real native window exists.

No internal smoke/preview flag is added to the product. QTest source interaction
tests run separately. This smoke does not connect to a router or enter secrets.
"""
import argparse
import ctypes
import os
from pathlib import Path
import subprocess
import time


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("executable")
    args = parser.parse_args()
    # Xvfb alone has no window manager to deliver _NET_CLOSE_WINDOW. Use a
    # real minimal WM so this proves normal Qt close, not SIGTERM/XKillClient.
    manager = None
    if os.name != "nt":
        manager = subprocess.Popen(["openbox", "--sm-disable"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.5)
    child = subprocess.Popen([str(Path(args.executable).resolve())], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    found = False
    try:
        for _ in range(100):
            if child.poll() is not None:
                raise RuntimeError("PACKAGED_GUI_EXITED")
            if os.name == "nt":
                user32 = ctypes.WinDLL("user32")
                user32.FindWindowW.argtypes = (ctypes.c_wchar_p, ctypes.c_wchar_p)
                user32.FindWindowW.restype = ctypes.c_void_p
                window = user32.FindWindowW(None, "RouterKit Installer")
                found = bool(window)
            else:
                result = subprocess.run(["xdotool", "search", "--name", "^RouterKit Installer$"], capture_output=True, timeout=3)
                found = result.returncode == 0 and bool(result.stdout.strip())
            if found:
                break
            time.sleep(0.1)
        if not found:
            raise RuntimeError("PACKAGED_GUI_WINDOW_MISSING")
        if os.name == "nt":
            # Send a benign resize then close through the actual native window.
            user32.PostMessageW.argtypes = (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_size_t, ctypes.c_ssize_t)
            user32.PostMessageW(window, 0x0010, 0, 0)
        else:
            subprocess.run(["xdotool", "windowclose", result.stdout.decode().split()[0]], check=True)
        child.wait(timeout=10)
        if child.returncode != 0:
            raise RuntimeError("PACKAGED_GUI_UNCLEAN_CLOSE")
        print("PACKAGED_NATIVE_WINDOW_OPENED_AND_CLOSED")
    finally:
        if child.poll() is None:
            child.kill()
            child.wait(timeout=5)
        if manager is not None:
            manager.terminate()
            manager.wait(timeout=5)


if __name__ == "__main__":
    main()
