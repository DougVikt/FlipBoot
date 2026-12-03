#!/usr/bin/env python3
"""FlipBoot - Cross-platform boot switcher between any OS."""
import argparse
import os
import platform
import sys

# ---- Request elevation at the very beginning -----------------------------
def _relaunch_command():
    """Return (executable, arguments, working_dir) for an elevated relaunch."""
    if getattr(sys, "frozen", False):
        # PyInstaller executable: relaunch the executable itself.
        return sys.executable, list(sys.argv[1:]), os.path.dirname(sys.executable)

    script_path = os.path.abspath(sys.argv[0])
    if script_path.lower().endswith(".py"):
        # Running from source: python <script> [args...]
        return sys.executable, [script_path] + list(sys.argv[1:]), os.path.dirname(script_path)

    # Installed console script (pip entry point): python -m flipboot.main [args...]
    return sys.executable, ["-m", "flipboot.main"] + list(sys.argv[1:]), os.getcwd()


def _ensure_elevated():
    """Ensure the script runs with admin/root privileges. Re-launch if needed."""
    system = platform.system().lower()

    if system == "windows":
        try:
            import ctypes
            if ctypes.windll.shell32.IsUserAnAdmin():
                return True
        except Exception:
            pass

        print("  [*] Requesting administrator privileges...")
        try:
            import ctypes
            import subprocess

            executable, arguments, workdir = _relaunch_command()
            params = subprocess.list2cmdline(arguments)
            result = ctypes.windll.shell32.ShellExecuteW(
                None, "runas", executable, params, workdir, 1
            )
            if result <= 32:
                print("  [ERROR] Elevation was cancelled or failed.")
                print("  Please run this program as Administrator.")
                sys.exit(1)
            sys.exit(0)
        except Exception as e:
            print(f"  [ERROR] Failed to elevate: {e}")
            print("  Please run this script as Administrator.")
            sys.exit(1)

    elif system in ("linux", "darwin"):
        if os.geteuid() == 0:
            return True

        print("  [*] Requesting root privileges...")
        try:
            executable, arguments, _ = _relaunch_command()
            os.execvp("sudo", ["sudo", executable] + arguments)
        except Exception as e:
            print(f"  [ERROR] Failed to elevate: {e}")
            print("  Please run this script with sudo.")
            sys.exit(1)

    return True


_ensure_elevated()

try:
    from .detector import detect_boot_mode, list_boot_entries
    from .tool_checker import check_and_install
    from .security import verify_project_integrity, print_security_status
    from .uefi_strategy import switch_boot_uefi
    from .legacy_strategy import switch_boot_legacy
    from .ui import (print_banner, print_section, print_step, print_success, print_error,
                    print_warning, print_info, print_entry, print_footer, ask_yes_no)
except ImportError:
    from detector import detect_boot_mode, list_boot_entries
    from tool_checker import check_and_install
    from security import verify_project_integrity, print_security_status
    from uefi_strategy import switch_boot_uefi
    from legacy_strategy import switch_boot_legacy
    from ui import (print_banner, print_section, print_step, print_success, print_error,
                    print_warning, print_info, print_entry, print_footer, ask_yes_no)


def _entry_detail(entry: dict) -> str:
    """Describe the EFI entry enough to tell duplicate labels apart."""
    if entry.get("type") != "efi":
        return ""

    parts = ["active" if entry.get("active") else "inactive"]
    if entry.get("loader"):
        parts.append(entry["loader"])
    elif entry.get("disk") == "Firmware object":
        parts.append("no EFI loader path")
    return " | ".join(parts)


def main():
    parser = argparse.ArgumentParser(
        prog="FlipBoot",
        description="FlipBoot - Cross-OS Boot Switcher",
        epilog=(
            "Switches the next boot between Windows and Linux installations "
            "on UEFI and Legacy BIOS systems."
        ),
    )
    parser.add_argument(
        "-t", "--target",
        default="",
        help="Text to match boot entry (e.g.: kali, ubuntu, 'Windows 11', 'Windows 10')",
    )
    parser.add_argument(
        "-r", "--reboot",
        action="store_true",
        help="Reboot immediately after switching",
    )
    parser.add_argument(
        "-l", "--list",
        action="store_true",
        help="List all available boot entries and exit",
    )
    parser.add_argument(
        "--windows-to-windows",
        action="store_true",
        help="Switch between Windows installations (use with --target for Windows version)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Abort if integrity check fails",
    )
    args = parser.parse_args()

    print_banner()

    # Security check
    print_section("Security Check")
    print_step("Running security checks...", "info")
    integrity_ok = verify_project_integrity(verbose=False)
    if not integrity_ok:
        print_warning("Project files may have been modified!")
        if args.strict:
            print_error("Integrity check failed. Aborting (--strict mode).")
            sys.exit(1)
        print_info("Continuing anyway (use --strict to abort on integrity failure)")
    print_security_status(integrity_ok)
    print()

    # Detect boot mode
    print_section("Boot Mode Detection")
    print_step("Detecting boot mode...", "info")
    try:
        mode = detect_boot_mode()
    except RuntimeError as e:
        print_error(str(e))
        sys.exit(1)

    print_step(f"Boot mode: {mode.upper()}", "ok")
    print()

    if platform.system().lower() == "darwin":
        print_info("Automatic boot switching is not supported on macOS.")
        print_info("Restart and hold Option to choose a startup disk.")
        print_footer()
        sys.exit(0)

    # Check and install required tools before reading boot entries, so that a
    # missing efibootmgr/grub-set-default does not look like "no entries".
    print_section("Tool Check")
    print_step("Checking required tools...", "info")
    if not check_and_install(mode):
        print()
        print_error("Cannot proceed without required tools.")
        print_info("Please install them manually and try again.")
        print_footer()
        sys.exit(1)
    print_step("All required tools available", "ok")
    print()

    # Read boot entries
    print_section("Available Boot Entries")
    print_step("Reading boot entries...", "info")
    print()
    entries = list_boot_entries(mode)
    if not entries:
        print_warning("No boot entries found.")
        print_footer()
        sys.exit(1)

    # Display entries as numbered list
    for i, entry in enumerate(entries, 1):
        print_entry(
            i,
            entry["name"],
            entry["guid"],
            entry.get("disk", ""),
            _entry_detail(entry),
        )

    # Firmware frequently keeps several entries with the same label (for
    # example stale and inactive "Windows Boot Manager" copies).  Warn when
    # that happens so the user checks the Boot####/disk details.
    names = {}
    for entry in entries:
        names[entry["name"]] = names.get(entry["name"], 0) + 1
    duplicates = [name for name, count in names.items() if count > 1]
    if duplicates:
        print()
        print_warning(
            "Some entries share the same name: {0}. "
            "Use the ID in brackets and the disk/loader line to choose the right one.".format(
                ", ".join(repr(name) for name in duplicates)
            )
        )
    print()

    # --list only shows the entries and exits
    if args.list:
        print_footer()
        sys.exit(0)

    # Interactive menu (unless --target provided)
    entry_id = None
    if args.target:
        target = args.target
        windows_to_windows = args.windows_to_windows
        reboot = args.reboot

        # A Windows BCD entry is not a firmware entry.  When the target names
        # one, switch through the BCD store automatically.
        if not windows_to_windows:
            for entry in entries:
                if entry.get("type") == "windows_bcd" and entry["name"].lower() == target.lower():
                    windows_to_windows = True
                    break
    else:
        # Interactive mode: ask user to choose
        print_info("Enter the number of the OS you want to boot into:")
        print_info("Or type 'q' to quit")
        print()

        while True:
            choice = input("  Your choice: ").strip().lower()

            if choice == "q":
                print_info("Cancelled by user.")
                print_footer()
                sys.exit(0)

            try:
                idx = int(choice) - 1
                if 0 <= idx < len(entries):
                    selected = entries[idx]
                    target = selected["name"]
                    # Keep the exact firmware entry ID so duplicate labels
                    # (e.g. three "Windows Boot Manager" entries) are not
                    # resolved to the wrong firmware option.
                    entry_id = selected.get("guid")
                    # Auto-detect windows-to-windows
                    windows_to_windows = selected.get("type") == "windows_bcd"

                    # Ask if user wants to reboot
                    if not args.reboot:
                        reboot = ask_yes_no("Reboot after switching?", default=True)
                    else:
                        reboot = True
                    break
                else:
                    print_error(f"Invalid choice. Enter a number between 1 and {len(entries)}.")
            except ValueError:
                print_error("Please enter a valid number.")

    # Switch based on mode
    print_section("Boot Switch")
    if mode == "uefi":
        print_step(f"Switching to: {target}", "info")
        success = switch_boot_uefi(
            target=target,
            reboot=reboot,
            windows_to_windows=windows_to_windows,
            entry_id=entry_id,
        )
    else:
        print_step(f"Switching to: {target}", "info")
        success = switch_boot_legacy(
            target=target,
            reboot=reboot,
            windows_to_windows=windows_to_windows,
        )

    if not success:
        print()
        print_error("Could not switch boot automatically.")
        print()
        print_info("Tips:")
        print("  - Try a different entry number")
        print("  - Check if the target OS is installed")
        print("  - For Windows-to-Windows, the entry must be in BCD store")
        print_footer()
        sys.exit(1)

    print_success(f"Boot switched to '{target}'!")
    if reboot:
        print_info("Rebooting in 5 seconds... (close window to cancel)")
    print_footer()


if __name__ == "__main__":
    main()