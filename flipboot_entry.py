#!/usr/bin/env python3
"""FlipBoot entry point for PyInstaller and direct execution."""
import os
import sys

# Add src to path if running from source
src_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "src")
if os.path.exists(src_dir) and src_dir not in sys.path:
    sys.path.insert(0, src_dir)

# Also handle PyInstaller bundle
if getattr(sys, "frozen", False):
    # Running as PyInstaller bundle
    bundle_dir = sys._MEIPASS
    if bundle_dir not in sys.path:
        sys.path.insert(0, bundle_dir)

from flipboot.main import main


def _pause_after_error():
    """Keep the console window open on errors when running as an executable."""
    if not getattr(sys, "frozen", False):
        return
    if not sys.stdin or not sys.stdin.isatty():
        return
    try:
        input("\nPress Enter to close...")
    except (EOFError, KeyboardInterrupt):
        pass


if __name__ == "__main__":
    try:
        main()
    except SystemExit as exc:
        if exc.code not in (0, None):
            _pause_after_error()
        raise
    except Exception:
        import traceback
        traceback.print_exc()
        _pause_after_error()
        raise
