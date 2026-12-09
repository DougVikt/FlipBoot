"""UEFI boot strategy - change boot order using platform-specific tools."""
import os
import platform
import re
import subprocess
import time


# Entries to skip (not actual OS boot entries)
_SKIP_NAMES = [
    "gerenciador de inicialização de firmware",
    "gerenciador de inicializacao de firmware",
    "firmware boot manager",
    "fwbootmgr",
    "uefi os",
    "aplicativo de firmware",
    "firmware application",
    "cd/dvd",
    "removable device",
    "network device",
    "efi shell",
    "unknown",
]

# Windows may list "Windows Boot Manager" several times in the firmware
# namespace.  Those are duplicates of the BCD entry and are hidden on Windows,
# but on Linux "Windows Boot Manager" is the only way to boot Windows and must
# be kept visible.
_IDENTIFIER_RE = re.compile(r"(?:identifier|identificador)\s+(\{[a-zA-Z0-9-]+\})", re.IGNORECASE)

# efibootmgr output.  Recent versions include the device path after a tab and
# older versions only print the label; both forms are accepted.
_EFI_BOOT_ENTRY_RE = re.compile(r"^Boot([0-9A-Fa-f]+)(\*?)\s+(.+)$")
_EFI_BOOT_ORDER_RE = re.compile(r"^BootOrder:\s*([0-9A-Fa-f,]+)", re.IGNORECASE | re.MULTILINE)
_EFI_PARTITION_RE = re.compile(r"HD\(\d+,(GPT|MBR),([0-9A-Fa-fxX-]+)", re.IGNORECASE)
_EFI_FILE_RE = re.compile(r"/File\(([^)]*)\)", re.IGNORECASE)
_EFI_LOADER_RE = re.compile(r"/((?:\\[^\\]+)+?\.efi)", re.IGNORECASE)


def _normalize_boot_id(value: str):
    """Return a canonical Boot#### ID, or None if value is not one."""
    if not value:
        return None
    match = re.fullmatch(r"(?:Boot)?([0-9A-Fa-f]{4})", value.strip(), re.IGNORECASE)
    if not match:
        return None
    return f"Boot{match.group(1).upper()}"


def _resolve_partition_device(partition_guid: str) -> str:
    """Resolve a GPT partition GUID to its Linux device node when possible."""
    if not partition_guid:
        return ""
    link = os.path.join("/dev/disk/by-partuuid", partition_guid.lower())
    try:
        if os.path.exists(link):
            return os.path.realpath(link)
    except OSError:
        pass
    return ""


def _extract_efi_loader(device_path: str) -> str:
    """Extract the EFI application path from an efibootmgr device path."""
    if not device_path:
        return ""
    match = _EFI_FILE_RE.search(device_path)
    if match:
        return match.group(1).replace("/", "\\")
    match = _EFI_LOADER_RE.search(device_path)
    if match:
        return match.group(1)
    return ""


def _describe_efi_path(device_path: str):
    """Return (disk, loader) for a device path shown by efibootmgr."""
    device_path = (device_path or "").strip()
    loader = _extract_efi_loader(device_path)

    partition = _EFI_PARTITION_RE.search(device_path)
    if partition:
        scheme = partition.group(1).upper()
        guid = partition.group(2).lower()
        disk = _resolve_partition_device(guid) or f"{scheme}:{guid[:8]}"
        return disk, loader

    if device_path.upper().startswith("HD("):
        # Unusual disk path (for example a vendor-specific signature) that is
        # still a disk partition even when it cannot be resolved to /dev.
        return "Disk partition", loader

    if loader:
        return "EFI", loader

    if device_path:
        # VenHw entries hold vendor data (for example a Windows BCD object)
        # instead of pointing at an EFI application on a disk.
        return "Firmware object", loader

    return "EFI", loader


def _parse_efibootmgr_entries(output: str) -> list:
    """Parse every Boot#### record, including inactive and generic entries."""
    entries = []
    for line in output.splitlines():
        match = _EFI_BOOT_ENTRY_RE.match(line.strip())
        if not match:
            continue

        boot_num = match.group(1).upper().zfill(4)
        active = match.group(2) == "*"
        payload = match.group(3)
        label, _, device_path = payload.partition("\t")
        name = _clean_os_name(label)
        if not name:
            continue

        disk, loader = _describe_efi_path(device_path)
        entries.append({
            "name": name,
            "guid": f"Boot{boot_num}",
            "disk": disk,
            "loader": loader,
            "active": active,
            "raw": line,
            "type": "efi",
        })
    return entries


def _parse_efibootmgr_output(output: str) -> list:
    """Parse efibootmgr output, keeping only real OS entries."""
    entries = []
    for entry in _parse_efibootmgr_entries(output):
        if not _is_real_os_entry(entry["name"], entry["guid"], entry["raw"]):
            continue
        entries.append(entry)
    return entries


def _parse_bcd_blocks(output: str) -> list:
    """Parse bcdedit output into blocks with guid, description, lines and text."""
    blocks = re.split(r"\r?\n\s*\r?\n", output)
    parsed = []
    for block in blocks:
        lines = [line.strip() for line in block.splitlines() if line.strip()]
        if len(lines) < 2:
            continue
        match = _IDENTIFIER_RE.search(block)
        if not match:
            continue

        description = ""
        for line in lines:
            if line.lower().startswith(("description", "descrição", "descricao")):
                parts = line.split(None, 1)
                if len(parts) > 1:
                    description = parts[1].strip()
                break

        parsed.append({
            "guid": match.group(1),
            "description": description,
            "lines": lines,
            "block": block,
        })
    return parsed


def _parse_displayorder(output: str) -> list:
    """Extract the GUID list from the first displayorder field in bcdedit output."""
    order = []
    collecting = False

    for line in output.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        lowered = stripped.lower()
        if lowered.startswith(("displayorder", "ordem de exibição", "ordem de exibicao")):
            collecting = True
            parts = stripped.split(None, 1)
            value = parts[1] if len(parts) > 1 else ""
            order.extend(re.findall(r"\{[^}]+\}", value))
            continue

        if collecting:
            if stripped.startswith("{"):
                order.extend(re.findall(r"\{[^}]+\}", stripped))
            else:
                collecting = False

    return order


def _remove_stale_windows_menu_entry(guid: str) -> None:
    """Remove a firmware GUID that older FlipBoot versions put in {bootmgr}."""
    try:
        result = subprocess.run(
            ["bcdedit", "/enum", "{bootmgr}"],
            capture_output=True, text=True, timeout=30,
        )
    except Exception:
        return

    if not result.stdout:
        return

    display_order = _parse_displayorder(result.stdout)
    if not any(entry.lower() == guid.lower() for entry in display_order):
        return

    try:
        result = subprocess.run(
            ["bcdedit", "/displayorder", guid, "/remove"],
            capture_output=True, text=True, timeout=30,
        )
    except Exception:
        return

    if result.returncode == 0:
        print("  [*] Removed an invalid firmware entry from the Windows boot menu.")


def _read_firmware_displayorder() -> list:
    """Return the current firmware boot order, or an empty list on failure."""
    try:
        result = subprocess.run(
            ["bcdedit", "/enum", "{fwbootmgr}"],
            capture_output=True, text=True, timeout=30,
        )
    except Exception:
        return []

    if not result.stdout:
        return []

    return _parse_displayorder(result.stdout)


def _firmware_order_starts_with(guid: str):
    """Return True/False for a readable order, or None if it cannot be read."""
    display_order = _read_firmware_displayorder()
    if not display_order:
        return None
    return display_order[0].lower() == guid.lower()


def _is_real_os_entry(name: str, guid: str, block: str, skip_manager_names: bool = False) -> bool:
    """Check if an entry represents an actual OS installation."""
    name_lower = name.lower().strip()

    # Skip firmware manager entries
    if guid in ("{fwbootmgr}", "{bootmgr}", "{default}", "{globalsettings}"):
        return False

    # Skip entries with generic/non-OS names
    for skip in _SKIP_NAMES:
        if skip in name_lower:
            return False

    # On Windows the firmware namespace repeats the Windows Boot Manager
    # entry.  Only hide those duplicates: other boot managers (for example
    # systemd-boot's "Linux Boot Manager") are real OS entries.
    if skip_manager_names and name_lower in (
        "windows boot manager",
        "gerenciador de inicialização do windows",
        "gerenciador de inicializacao do windows",
    ):
        return False

    # Skip entries that look like disk names (e.g., "ST500LM034-2GH17A 3202")
    os_keywords = ["windows", "linux", "ubuntu", "kali", "fedora", "debian", "arch",
                   "manjaro", "mint", "opensuse", "suse", "grub", "pop", "centos",
                   "redhat", "gentoo", "slackware", "zorin", "elementary", "deepin",
                   "nixos", "endeavouros", "garuda", "alpine", "void", "solus",
                   "rocky", "alma", "oracle", "amazon", "parrot", "kubuntu",
                   "xubuntu", "lubuntu", "neon", "tails", "qubes", "clear"]
    if not any(kw in name_lower for kw in os_keywords):
        # Check if it's a disk name pattern (has digits and spaces)
        if any(c.isdigit() for c in name) and " " in name:
            return False
        # If no OS keyword and no digits, might still be an OS (e.g., "kali" without digits)
        # But if it's very short or looks like a device, skip
        if len(name) < 3:
            return False

    return True


def _clean_os_name(name: str) -> str:
    """Clean up OS name for display."""
    # Replace non-breaking spaces and other special chars with regular space
    name = name.replace("\xa0", " ").replace("\u200b", "").replace("\ufeff", "")
    # Replace 0xFF (ÿ) and other non-ASCII separators with space
    name = "".join(c if ord(c) < 128 else " " for c in name)
    name = name.strip()
    if name.endswith(" (BCD)"):
        name = name[:-6].strip()
    # Remove any remaining non-printable characters
    name = "".join(c if c.isprintable() or c == " " else " " for c in name)
    name = " ".join(name.split())
    return name


def list_boot_entries_uefi() -> list:
    """List all UEFI boot entries. Returns list of dicts with name, guid, disk."""
    system = platform.system().lower()
    entries = []
    seen_guids = set()

    if system == "windows":
        # First, get Windows BCD entries (these have the actual OS names)
        try:
            result = subprocess.run(
                ["bcdedit", "/enum"],
                capture_output=True, text=True, timeout=30,
            )
            if result.stdout:
                for entry in _parse_bcd_blocks(result.stdout):
                    guid = entry["guid"]
                    block = entry["block"]
                    if guid in ("{bootmgr}", "{fwbootmgr}", "{default}", "{globalsettings}"):
                        continue
                    if guid in seen_guids:
                        continue

                    # Must contain winload (Windows boot entry)
                    if "winload" not in block.lower():
                        continue

                    desc = entry["description"] or "Windows"
                    if not _is_real_os_entry(desc, guid, block):
                        continue

                    seen_guids.add(guid)
                    entries.append({
                        "name": _clean_os_name(desc),
                        "guid": guid,
                        "disk": "BCD store",
                        "raw": block,
                        "type": "windows_bcd",
                    })
        except Exception:
            pass

        # Then, get firmware entries (Linux distros, etc.)
        try:
            result = subprocess.run(
                ["bcdedit", "/enum", "firmware"],
                capture_output=True, text=True, timeout=30,
            )
            if not result.stdout:
                return entries

            for entry in _parse_bcd_blocks(result.stdout):
                guid = entry["guid"]
                lines = entry["lines"]
                block = entry["block"]
                if guid == "{fwbootmgr}" or guid in seen_guids:
                    continue

                # Extract description (prefer description field over first line)
                desc = entry["description"]
                if not desc:
                    # Use first non-separator line as name
                    for line in lines:
                        lower = line.lower()
                        if line.startswith("-"):
                            continue
                        if lower.startswith((
                            "identificador", "identifier", "device", "path",
                            "description", "descrição", "descricao",
                        )):
                            continue
                        desc = line
                        break
                    if not desc:
                        desc = lines[0] if lines else "Unknown"

                if not _is_real_os_entry(desc, guid, block, skip_manager_names=True):
                    continue

                # Extract disk info
                disk = ""
                for line in lines:
                    if "partition=" in line.lower():
                        disk = line.strip()
                        break

                seen_guids.add(guid)
                entries.append({
                    "name": _clean_os_name(desc),
                    "guid": guid,
                    "disk": disk if disk else "Firmware",
                    "raw": block,
                    "type": "firmware",
                })
        except Exception:
            pass

    elif system == "linux":
        try:
            result = subprocess.run(
                ["efibootmgr", "-v"],
                capture_output=True, text=True, timeout=30,
            )
            if result.stdout:
                entries.extend(_parse_efibootmgr_output(result.stdout))
        except Exception:
            pass

    return entries


def switch_boot_uefi(target: str, reboot: bool = False, windows_to_windows: bool = False,
                     entry_id: str = None) -> bool:
    """Switch the next boot to target OS on a UEFI system.

    entry_id is the exact Linux firmware entry selected in the menu (Boot####).
    It disambiguates duplicate labels; other platforms ignore it.
    """
    system = platform.system().lower()

    if system == "windows":
        return _switch_windows_uefi(target, reboot, windows_to_windows)
    elif system == "linux":
        return _switch_linux_uefi(target, reboot, entry_id)
    elif system == "darwin":
        return _switch_macos_uefi(target, reboot)
    else:
        print(f"ERROR: Unsupported OS: {system}")
        return False


def _switch_windows_uefi(target: str, reboot: bool, windows_to_windows: bool) -> bool:
    """Switch boot on Windows UEFI."""

    if windows_to_windows:
        return _switch_windows_to_windows(target, reboot)

    # Standard: switch firmware boot entry
    print("  [*] Reading firmware boot entries...")

    try:
        result = subprocess.run(
            ["bcdedit", "/enum", "firmware"],
            capture_output=True, text=True, timeout=30,
        )
    except FileNotFoundError:
        print("  ERROR: bcdedit not found.")
        return False
    except Exception as e:
        print(f"  ERROR: {e}")
        return False

    if not result.stdout or ("fwbootmgr" not in result.stdout.lower() and "bootmgr" not in result.stdout.lower()):
        print("  ERROR: Failed to read firmware entries.")
        if result.stderr:
            print(f"  stderr: {result.stderr}")
        return False

    entries = _parse_bcd_blocks(result.stdout)
    guid = None
    matched_name = None

    target_normalized = " ".join(target.lower().split())

    for entry in entries:
        g = entry["guid"]
        if g in ("{bootmgr}", "{fwbootmgr}", "{default}", "{globalsettings}"):
            continue

        desc = _clean_os_name(entry["description"])
        block_normalized = " ".join(entry["block"].lower().split())

        if not _is_real_os_entry(desc, g, entry["block"], skip_manager_names=True):
            continue

        # Check the cleaned description first (bcdedit may contain control
        # characters) and fall back to the raw block.
        if target_normalized in desc.lower() or target_normalized in block_normalized:
            guid = g
            matched_name = desc or (
                entry["lines"][0] if entry["lines"] else target
            )
            break

    if not guid:
        print(f"  ERROR: No firmware entry matching '{target}' found.")
        print("  Available entries:")
        for entry in entries:
            if entry["guid"] != "{fwbootmgr}":
                desc = entry["description"] or (
                    entry["lines"][0] if entry["lines"] else "Unknown"
                )
                print(f"    - {entry['guid']} : {desc}")
        return False

    print(f"  Found entry: {matched_name or target} ({guid})")

    # The firmware boot order lives in {fwbootmgr}.  Calling /displayorder
    # without that target edits the Windows Boot Manager menu instead: the
    # firmware order stays unchanged and Windows tries to boot a firmware
    # application that is not a valid BCD entry.
    print("  [*] Setting as first firmware boot entry...")
    try:
        result = subprocess.run(
            ["bcdedit", "/set", "{fwbootmgr}", "displayorder", guid, "/addfirst"],
            capture_output=True, text=True, timeout=30,
        )
    except Exception as e:
        print(f"  ERROR: {e}")
        return False

    # Some firmware returns a benign "device does not exist" message with a
    # nonzero exit code even though the new order was written.  Verify the
    # resulting order instead of trusting the exit code alone.
    order_check = _firmware_order_starts_with(guid)
    if order_check is False or (order_check is None and result.returncode != 0):
        print(f"  ERROR: Failed to set firmware boot order: {result.stderr or result.stdout}")
        return False

    # Repair the invalid entry left by older FlipBoot versions.
    _remove_stale_windows_menu_entry(guid)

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


def _switch_windows_to_windows(target: str, reboot: bool) -> bool:
    """Switch between Windows installations using BCD store."""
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

    entries = _parse_bcd_blocks(result.stdout)
    guid = None
    matched_name = None

    target_normalized = " ".join(target.lower().split())
    target_words = target_normalized.split()

    for entry in entries:
        block = entry["block"]
        # Windows boot entries load winload.efi / winload.exe.
        if "winload" not in block.lower():
            continue
        g = entry["guid"]
        if g in ("{bootmgr}", "{fwbootmgr}", "{default}", "{globalsettings}"):
            continue

        # Check if block contains target (normalize spaces and special chars)
        block_normalized = " ".join(block.lower().split())

        full_match = target_normalized in block_normalized
        words_match = len(target_words) > 0 and all(w in block_normalized for w in target_words)

        if full_match or words_match:
            desc = " ".join(_clean_os_name(entry["description"]).lower().split())

            if desc:
                if target_normalized in desc or all(w in desc for w in target_words):
                    guid = g
                    matched_name = _clean_os_name(entry["description"])
                    break
            else:
                guid = g
                matched_name = target
                break

    if not guid:
        print(f"  ERROR: No Windows entry matching '{target}' found in BCD store.")
        print("  Available Windows entries:")
        for entry in entries:
            if "winload" not in entry["block"].lower():
                continue
            if entry["guid"] not in ("{current}", "{bootmgr}", "{fwbootmgr}", "{default}"):
                desc = entry["description"] or "Windows"
                print(f"    - {entry['guid']} : {desc}")
        return False

    print(f"  Found Windows entry: {matched_name} ({guid})")

    # Set as default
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

    # Selecting a BCD entry only changes what Windows Boot Manager loads.  The
    # firmware must boot the Windows Boot Manager first for that choice to take
    # effect, especially after a previous switch pointed the firmware at Linux.
    print("  [*] Setting Windows Boot Manager as first firmware entry...")
    try:
        result = subprocess.run(
            ["bcdedit", "/set", "{fwbootmgr}", "displayorder", "{bootmgr}", "/addfirst"],
            capture_output=True, text=True, timeout=30,
        )
    except Exception as e:
        print(f"  ERROR: {e}")
        return False

    order_check = _firmware_order_starts_with("{bootmgr}")
    if order_check is False or (order_check is None and result.returncode != 0):
        print(f"  ERROR: Failed to set firmware boot order: {result.stderr or result.stdout}")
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


def _matching_linux_uefi_entries(entries: list, target: str) -> list:
    """Return entries whose label matches target, ignoring case/spacing."""
    target_normalized = " ".join((target or "").lower().split())
    if not target_normalized:
        return []
    return [
        entry for entry in entries
        if target_normalized in entry["name"].lower()
    ]


def _select_linux_uefi_entry(entries: list, target: str, entry_id: str = None):
    """Pick the exact entry selected in the menu, or a safe name match.

    Duplicate labels are common in firmware (for example three identical
    "Windows Boot Manager" entries).  Matching by name alone selects the
    first one, which may be stale, so the menu passes the exact Boot#### ID.
    """
    exact = _normalize_boot_id(entry_id) or _normalize_boot_id(target)
    if exact:
        for entry in entries:
            if entry["guid"].upper() == exact.upper():
                return entry
        return None

    matches = _matching_linux_uefi_entries(entries, target)
    if len(matches) == 1:
        return matches[0]

    if len(matches) > 1:
        # Prefer the only active entry that points at a real EFI loader.
        preferred = [
            entry for entry in matches
            if entry.get("active") and entry.get("loader")
        ]
        if len(preferred) == 1:
            return preferred[0]

        # Otherwise prefer the only active entry.
        active = [entry for entry in matches if entry.get("active")]
        if len(active) == 1:
            return active[0]

    return None


def _format_linux_uefi_choice(entry: dict) -> str:
    """Format one efibootmgr entry with the details needed to identify it."""
    status = "active" if entry.get("active") else "inactive"
    details = "{0}, {1}".format(entry.get("disk") or "EFI", status)
    if entry.get("loader"):
        details += ", " + entry["loader"]
    elif entry.get("disk") == "Firmware object":
        details += ", no EFI loader path"
    return "{0} : {1} ({2})".format(entry["guid"], entry["name"], details)


def _is_root() -> bool:
    """Return True when the current user is root.

    ``os.geteuid`` only exists on Unix, so Windows (where the tests also run)
    must get a safe answer instead of an AttributeError.
    """
    geteuid = getattr(os, "geteuid", None)
    return bool(geteuid) and geteuid() == 0


def _run_efibootmgr_write(args: list):
    """Run a write operation through efibootmgr, elevating if needed."""
    cmd = ["efibootmgr"] + list(args)
    if not _is_root():
        cmd = ["sudo"] + cmd
    return subprocess.run(cmd, capture_output=True, text=True, timeout=30)


def _read_linux_boot_order():
    """Read the current BootOrder, or None if it cannot be read."""
    try:
        result = subprocess.run(
            ["efibootmgr"],
            capture_output=True, text=True, timeout=30,
        )
    except Exception:
        return None

    if result.returncode != 0 or not result.stdout:
        return None

    match = _EFI_BOOT_ORDER_RE.search(result.stdout)
    if not match:
        return None
    return [item.upper().zfill(4) for item in match.group(1).split(",") if item]


def _switch_linux_uefi(target: str, reboot: bool, entry_id: str = None) -> bool:
    """Use efibootmgr to change UEFI boot order on Linux."""
    print("  [*] Reading UEFI boot entries...")

    try:
        result = subprocess.run(
            ["efibootmgr", "-v"],
            capture_output=True, text=True, timeout=30,
        )
    except FileNotFoundError:
        print("  ERROR: efibootmgr not found. Install it with: sudo apt install efibootmgr")
        return False
    except Exception as e:
        print(f"  ERROR: {e}")
        return False

    if result.returncode != 0:
        print(f"  ERROR: efibootmgr failed: {result.stderr}")
        return False

    output = result.stdout
    entries = _parse_efibootmgr_entries(output)
    selected = _select_linux_uefi_entry(entries, target, entry_id)

    if not selected:
        matches = _matching_linux_uefi_entries(entries, target)
        if len(matches) > 1:
            print(f"  ERROR: {len(matches)} boot entries match '{target}'.")
            print("  They have the same label; select one by its Boot#### ID:")
            candidates = matches
        else:
            print(f"  ERROR: No boot entry matching '{target}' found.")
            print("  Available entries:")
            candidates = entries
        for entry in candidates:
            print(f"    - {_format_linux_uefi_choice(entry)}")
        return False

    boot_num = selected["guid"][4:]
    print(f"  Found entry: {selected['name']} ({selected['guid']})")
    print("    Disk: {0} ({1})".format(
        selected.get("disk") or "EFI",
        "active" if selected.get("active") else "inactive",
    ))
    if selected.get("loader"):
        print(f"    Loader: {selected['loader']}")
    elif selected.get("disk") == "Firmware object":
        print("    WARNING: This entry has no EFI loader path and may not boot.")

    if not selected.get("active"):
        # An inactive entry is skipped by the firmware even when it is first in
        # BootOrder, so activate the entry the user explicitly selected.
        print(f"  [*] Activating inactive entry {selected['guid']}...")
        try:
            activate = _run_efibootmgr_write(["-b", boot_num, "-a"])
        except Exception as e:
            print(f"  ERROR: Failed to activate {selected['guid']}: {e}")
            return False
        if activate.returncode != 0:
            print(f"  ERROR: Failed to activate {selected['guid']}: "
                  f"{activate.stderr or activate.stdout}")
            return False

    order_match = _EFI_BOOT_ORDER_RE.search(output)
    if not order_match:
        print("  ERROR: Could not parse BootOrder.")
        return False

    current_order = [item.upper().zfill(4) for item in order_match.group(1).split(",") if item]
    new_order = [boot_num]
    for item in current_order:
        if item != boot_num and item not in new_order:
            new_order.append(item)
    new_order_str = ",".join(new_order)

    print("  [*] Setting as first boot entry...")
    try:
        result = _run_efibootmgr_write(["-o", new_order_str])
    except Exception as e:
        print(f"  ERROR: {e}")
        return False

    if result.returncode != 0:
        print(f"  ERROR: Failed to set boot order: {result.stderr or result.stdout}")
        return False

    # Verify that the firmware really accepted the new order.  Some firmware
    # reports success but keeps the previous BootOrder.
    verified_order = _read_linux_boot_order()
    if verified_order and verified_order[0] != boot_num:
        print("  ERROR: The firmware did not apply the new boot order.")
        print(f"         Current first entry: Boot{verified_order[0]}")
        print("         The selected entry is Boot{0}. Use the UEFI setup to change it.".format(boot_num))
        return False

    print("  OK! Next boot will be the selected OS.")
    print()

    if reboot:
        print("  Rebooting in 5 seconds... (close window to cancel)")
        time.sleep(5)
        try:
            reboot_cmd = ["reboot"] if _is_root() else ["sudo", "reboot"]
            subprocess.run(reboot_cmd, check=False)
        except Exception as e:
            print(f"  ERROR: Failed to reboot: {e}")
            return False

    return True


def _switch_macos_uefi(target: str, reboot: bool) -> bool:
    """macOS boot switching."""
    print("  macOS boot switching requires manual configuration.")
    print("  For other OSes, use rEFInd or hold Option key during boot.")
    return False


# Alias for backward compatibility
def switch_to_linux_uefi(target="kali", reboot=False):
    return switch_boot_uefi(target, reboot)


def list_boot_entries(mode: str) -> list:
    """List boot entries for the given mode."""
    if mode == "uefi":
        return list_boot_entries_uefi()
    return []