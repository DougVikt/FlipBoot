"""Boot mode detector - identifies UEFI vs Legacy BIOS."""
import os
import platform
import subprocess


def detect_boot_mode() -> str:
    """Return 'uefi' or 'legacy' based on the current system."""
    system = platform.system().lower()

    if system == "windows":
        return _detect_windows()
    elif system == "linux":
        return _detect_linux()
    elif system == "darwin":
        return _detect_macos()
    else:
        raise RuntimeError(f"Unsupported OS: {system}")


def _detect_windows() -> str:
    """Detect boot mode on Windows."""
    # Method 1: GetFirmwareType (Windows 8+). 1 = BIOS, 2 = UEFI.
    try:
        import ctypes

        firmware_type = ctypes.c_int()
        if ctypes.windll.kernel32.GetFirmwareType(ctypes.byref(firmware_type)):
            return "uefi" if firmware_type.value == 2 else "legacy"
    except Exception:
        pass

    # Method 2: bcdedit /enum firmware only works on UEFI systems.
    try:
        result = subprocess.run(
            ["bcdedit", "/enum", "firmware"],
            capture_output=True, text=True, timeout=15,
        )
        output = (result.stdout or "").lower()
        if "fwbootmgr" in output or "firmware boot manager" in output:
            return "uefi"
    except Exception:
        pass

    # Method 3: Check for an EFI system partition.
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "Get-Partition | Where-Object { $_.Type -eq 'System' } | Select-Object -First 1"],
            capture_output=True, text=True, timeout=15,
        )
        if result.returncode == 0 and result.stdout.strip():
            return "uefi"
    except Exception:
        pass

    # Method 4: Inspect the winload path of the current BCD entry.
    try:
        result = subprocess.run(
            ["bcdedit", "/enum", "{current}"],
            capture_output=True, text=True, timeout=15,
        )
        output = (result.stdout or "").lower()
        if "winload.efi" in output:
            return "uefi"
        if "winload.exe" in output:
            return "legacy"
    except Exception:
        pass

    return "legacy"


def _detect_linux() -> str:
    """Detect boot mode on Linux."""
    if os.path.isdir("/sys/firmware/efi"):
        return "uefi"
    try:
        result = subprocess.run(
            ["efibootmgr"],
            capture_output=True, text=True, timeout=10,
        )
        if result.returncode == 0:
            return "uefi"
    except FileNotFoundError:
        pass
    return "legacy"


def _detect_macos() -> str:
    """Detect boot mode on macOS."""
    try:
        result = subprocess.run(
            ["ioreg", "-l", "-p", "IODeviceTree"],
            capture_output=True, text=True, timeout=10,
        )
        if "firmware-abi" in result.stdout.lower() or "efi" in result.stdout.lower():
            return "uefi"
    except FileNotFoundError:
        pass
    return "uefi"


def is_uefi() -> bool:
    return detect_boot_mode() == "uefi"


def list_boot_entries(mode: str) -> list:
    """List boot entries for the given mode."""
    if mode == "uefi":
        try:
            from .uefi_strategy import list_boot_entries_uefi
        except ImportError:
            from uefi_strategy import list_boot_entries_uefi
        return list_boot_entries_uefi()

    try:
        from .legacy_strategy import list_boot_entries_legacy
    except ImportError:
        from legacy_strategy import list_boot_entries_legacy
    return list_boot_entries_legacy()