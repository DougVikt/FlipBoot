"""Legacy BIOS boot strategy - change boot order using available tools."""
import os
import platform
import re
import shutil
import subprocess
import time

try:
    from .uefi_strategy import _clean_os_name, _is_real_os_entry, _parse_bcd_blocks
except ImportError:
    from uefi_strategy import _clean_os_name, _is_real_os_entry, _parse_bcd_blocks


_GRUB_CFG_PATHS = ("/boot/grub/grub.cfg", "/boot/grub2/grub.cfg")

# Submenus and diagnostic entries are not actual operating systems.
_GRUB_SKIP_NAMES = (
    "advanced options for",
    "memory test",
    "memtest",
    "uefi firmware settings",
    "system setup",
    "recovery mode",
)


def _find_grub_set_default():
    """Return the grub-set-default command available on this system."""
    for name in ("grub-set-default", "grub2-set-default"):
        if shutil.which(name):
            return name
    return None


def _read_grub_cfg():
    """Return (path, content) of the first GRUB configuration found."""
    for path in _GRUB_CFG_PATHS:
        if os.path.exists(path):
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    return path, f.read()
            except OSError:
                continue
    return None, ""


def _list_grub_entries():
    """Parse menuentry titles from the GRUB configuration."""
    path, content = _read_grub_cfg()
    if not content:
        return []

    entries = []
    seen = set()
    for line in content.splitlines():
        match = re.match(r"\s*menuentry\s+['\"]([^'\"]+)['\"]", line)
        if not match:
            continue

        name = match.group(1).strip()
        lower = name.lower()
        if any(skip in lower for skip in _GRUB_SKIP_NAMES):
            continue
        if name in seen:
            continue

        seen.add(name)
        entries.append({
            "name": name,
            "guid": f"grub:{name}",
            "disk": path or "GRUB",
            "raw": line.strip(),
            "type": "grub",
        })
    return entries


def _list_windows_legacy_entries():
    """Read BCD entries on a Legacy BIOS Windows installation."""
    try:
        result = subprocess.run(
            ["bcdedit", "/enum"],
            capture_output=True, text=True, timeout=30,
        )
    except Exception:
        return []

    if not result.stdout:
        return []

    entries = []
    seen = set()
    for entry in _parse_bcd_blocks(result.stdout):
        guid = entry["guid"]
        if guid in ("{bootmgr}", "{fwbootmgr}", "{default}", "{globalsettings}", "{memdiag}"):
            continue
        if guid in seen:
            continue

        desc = _clean_os_name(entry["description"] or "Unknown")
        if not _is_real_os_entry(desc, guid, entry["block"]):
            continue

        seen.add(guid)
        entries.append({
            "name": desc,
            "guid": guid,
            "disk": "BCD store",
            "raw": entry["block"],
            "type": "windows_bcd",
        })
    return entries


def list_boot_entries_legacy() -> list:
    """List boot entries available on a Legacy BIOS system."""
    system = platform.system().lower()
    if system == "linux":
        return _list_grub_entries()
    if system == "windows":
        return _list_windows_legacy_entries()
    return []


def switch_boot_legacy(target: str = "", reboot: bool = False, windows_to_windows: bool = False) -> bool:
    """Switch the next boot to target OS on a Legacy BIOS system."""
    system = platform.system().lower()

    if system == "windows":
        return _switch_windows_legacy(target, reboot, windows_to_windows)
    elif system == "linux":
        return _switch_linux_legacy(target, reboot)
    elif system == "darwin":
        return _switch_macos_legacy(target, reboot)
    else:
        print(f"ERROR: Unsupported OS: {system}")
        return False


def _print_windows_legacy_guide():
    """Explain the manual options for Legacy BIOS Windows systems."""
    print("  Legacy BIOS detected on Windows.")
    print()
    print("  Automatic boot switching on Legacy BIOS Windows is limited.")
    print("  Recommended methods:")
    print()
    print("  1. EasyBCD (Recommended):")
    print("     - Download: https://neosmart.net/EasyBCD/")
    print("     - Install and run as Administrator")
    print("     - Add New Entry -> Linux/BSD or Windows -> select your OS")
    print("     - Save settings and reboot")
    print()
    print("  2. rEFInd (Alternative boot manager):")
    print("     - Download: https://www.rodsbooks.com/refind/getting.html")
    print("     - Provides a graphical boot menu for Legacy and UEFI")
    print()
    print("  3. Manual BIOS change:")
    print("     - Restart PC and press F2/F12/Del during boot")
    print("     - Change boot order to put target OS first")
    print()
    print("  4. grub4dos (Advanced):")
    print("     - Download: https://sourceforge.net/projects/grub4dos/")
    print("     - Chainload any OS from Windows bootloader")
    print()


def _switch_windows_legacy(target: str, reboot: bool, windows_to_windows: bool) -> bool:
    """Switch between BCD entries on a Legacy BIOS Windows system."""
    print("  [*] Reading Windows boot entries (BCD store)...")

    try:
        result = subprocess.run(
            ["bcdedit", "/enum"],
            capture_output=True, text=True, timeout=30,
        )
    except FileNotFoundError:
        print("  ERROR: bcdedit not found.")
        return False
    except Exception as e:
        print(f"  ERROR: {e}")
        return False

    if not result.stdout:
        print("  ERROR: Failed to read BCD store.")
        return False

    target_normalized = " ".join(target.lower().split())
    target_words = target_normalized.split()
    guid = None
    matched_name = None

    for entry in _parse_bcd_blocks(result.stdout):
        g = entry["guid"]
        if g in ("{bootmgr}", "{fwbootmgr}", "{default}", "{globalsettings}", "{memdiag}"):
            continue

        desc = " ".join(_clean_os_name(entry["description"]).lower().split())
        if desc and (
            target_normalized in desc
            or (target_words and all(word in desc for word in target_words))
        ):
            guid = g
            matched_name = _clean_os_name(entry["description"])
            break

    if not guid:
        print(f"  ERROR: No BCD entry matching '{target}' found.")
        print()
        _print_windows_legacy_guide()
        return False

    print(f"  Found Windows entry: {matched_name} ({guid})")
    print("  [*] Setting as default boot entry...")
    try:
        result = subprocess.run(
            ["bcdedit", "/default", guid],
            capture_output=True, text=True, timeout=30,
        )
    except Exception as e:
        print(f"  ERROR: {e}")
        return False

    if result.returncode != 0:
        print(f"  ERROR: Failed to set default: {result.stderr or result.stdout}")
        return False

    print("  OK! Next boot will be the selected OS.")
    print()

    if reboot:
        print("  Rebooting in 5 seconds... (close window to cancel)")
        time.sleep(5)
        try:
            subprocess.run(["shutdown", "/r", "/t", "0"], check=False)
        except Exception as e:
            print(f"  ERROR: Failed to reboot: {e}")
            return False

    return True


def _grub_default_is_saved() -> bool:
    """Return True if GRUB_DEFAULT=saved is configured."""
    try:
        with open("/etc/default/grub", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.strip().startswith("GRUB_DEFAULT="):
                    return "saved" in line
    except OSError:
        pass
    return False


def _switch_linux_legacy(target: str, reboot: bool) -> bool:
    """On Linux Legacy BIOS, use grub-set-default to set the next entry."""
    print(f"  [*] Searching for grub entry matching '{target}'...")

    entries = _list_grub_entries()
    if not entries:
        print("  ERROR: No GRUB entries found.")
        print("  Check that /boot/grub/grub.cfg exists and is readable.")
        return False

    target_normalized = " ".join(target.lower().split())
    target_words = target_normalized.split()
    menuentry = None
    for entry in entries:
        name_normalized = " ".join(entry["name"].lower().split())
        if target_normalized in name_normalized or (
            target_words and all(word in name_normalized for word in target_words)
        ):
            menuentry = entry["name"]
            break

    if not menuentry:
        print(f"  ERROR: No grub entry matching '{target}' found.")
        print("  Available entries:")
        for entry in entries:
            print(f"    - {entry['name']}")
        return False

    print(f"  Found grub entry: {menuentry}")

    setter = _find_grub_set_default()
    if not setter:
        print("  ERROR: grub-set-default not found.")
        print("  Install grub-common (Debian/Ubuntu) or grub2-tools (Fedora).")
        return False

    if not _grub_default_is_saved():
        print("  WARNING: GRUB_DEFAULT=saved is not set in /etc/default/grub.")
        print("           grub-set-default may fail until it is configured.")

    print("  [*] Setting as default boot entry...")
    cmd = [setter, menuentry]
    if os.geteuid() != 0:
        cmd = ["sudo"] + cmd

    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
    except Exception as e:
        print(f"  ERROR: {e}")
        return False

    if result.returncode != 0:
        print(f"  ERROR: {setter} failed: {result.stderr or result.stdout}")
        print("  Set GRUB_DEFAULT=saved in /etc/default/grub and try again.")
        return False

    print("  OK! Next boot will be the selected OS.")
    print()

    if reboot:
        print("  Rebooting in 5 seconds... (close window to cancel)")
        time.sleep(5)
        try:
            reboot_cmd = ["reboot"] if os.geteuid() == 0 else ["sudo", "reboot"]
            subprocess.run(reboot_cmd, check=False)
        except Exception as e:
            print(f"  ERROR: Failed to reboot: {e}")
            return False

    return True


def _switch_macos_legacy(target: str, reboot: bool) -> bool:
    """macOS doesn't use Legacy BIOS in modern systems."""
    print("  macOS uses UEFI. Use the UEFI strategy.")
    return False


# Alias for backward compatibility
def switch_to_linux_legacy(target="kali", reboot=False):
    return switch_boot_legacy(target, reboot)
