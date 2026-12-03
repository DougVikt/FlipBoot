"""Regression tests for boot entry parsing and filtering."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from flipboot import legacy_strategy, uefi_strategy


BCD_STORE = """Gerenciador de Inicialização do Windows
---------------------------------------
identificador           {bootmgr}
description             Windows Boot Manager

Carregador de Inicialização do Windows
---------------------------------------
identificador           {current}
device                  partition=C:
path                    \\WINDOWS\\system32\\winload.efi
description             Windows\xff11
"""

BCD_STORE_STALE = """Gerenciador de Inicialização do Windows
---------------------------------------
identificador           {bootmgr}
description             Windows Boot Manager
displayorder            {kali-guid}
                        {current}

Carregador de Inicialização do Windows
--------------------------------------
identificador           {current}
device                  partition=C:
path                    \\WINDOWS\\system32\\winload.efi
description             Windows\xff11
"""

BCD_FIRMWARE = """Gerenciador de Inicialização de Firmware
----------------------------------------
identificador           {fwbootmgr}
displayorder            {kali-guid}

Aplicativo de Firmware (101fffff)
---------------------------------
identificador           {windows-manager-guid}
description             Windows Boot Manager

Aplicativo de Firmware (101fffff)
---------------------------------
identificador           {kali-guid}
description             kali

Aplicativo de Firmware (101fffff)
---------------------------------
identificador           {uefi-os-guid}
description             UEFI OS

Aplicativo de Firmware (101fffff)
---------------------------------
identificador           {cd-guid}
description             UEFI:CD/DVD Drive

Aplicativo de Firmware (101fffff)
---------------------------------
identificador           {removable-guid}
description             UEFI:Removable Device

Aplicativo de Firmware (101fffff)
---------------------------------
identificador           {network-guid}
description             UEFI:Network Device
"""

FWBOOTMGR_KALI_FIRST = """Gerenciador de Inicialização de Firmware
----------------------------------------
identificador           {fwbootmgr}
displayorder            {kali-guid}
                        {bootmgr}
timeout                 0
"""

FWBOOTMGR_WINDOWS_FIRST = """Gerenciador de Inicialização de Firmware
----------------------------------------
identificador           {fwbootmgr}
displayorder            {bootmgr}
                        {kali-guid}
timeout                 0
"""

EFI_OUTPUT = (
    "BootCurrent: 0001\n"
    "BootOrder: 0001,0000\n"
    "Boot0000* Windows Boot Manager\tHD(1,GPT,abc)/File(\\EFI\\Microsoft\\Boot\\bootmgfw.efi)\n"
    "Boot0001* ubuntu\tHD(1,GPT,def)/File(\\EFI\\ubuntu\\shimx64.efi)\n"
    "Boot0002* UEFI OS\tHD(1,GPT,ghi)/File(\\EFI\\BOOT\\BOOTX64.EFI)\n"
)

# Firmware with three entries sharing the same label.
EFI_DUPLICATES = (
    "BootCurrent: 0004\n"
    "BootOrder: 0004,0001,0006,0000\n"
    "Boot0000* Windows Boot Manager\n"
    "Boot0001* Windows Boot Manager\n"
    "Boot0004* kali\n"
    "Boot0006  Windows Boot Manager\n"
)

EFI_DUPLICATES_AFTER_BOOT0006 = EFI_DUPLICATES.replace(
    "BootOrder: 0004,0001,0006,0000",
    "BootOrder: 0006,0004,0001,0000",
).replace(
    "Boot0006  Windows Boot Manager",
    "Boot0006* Windows Boot Manager",
)

GRUB_CFG = """
menuentry 'Ubuntu' --class ubuntu {
    linux /boot/vmlinuz
}
submenu 'Advanced options for Ubuntu' {
    menuentry 'Ubuntu, with Linux 6.8 (recovery mode)' {
    }
}
menuentry 'Windows Boot Manager (on /dev/sda1)' {
    chainloader +1
}
"""


class _Result:
    def __init__(self, stdout, returncode=0, stderr=""):
        self.stdout = stdout
        self.stderr = stderr
        self.returncode = returncode


def test_parse_bcd_blocks_supports_english_and_portuguese():
    english = BCD_STORE.replace("identificador", "identifier")

    for text in (BCD_STORE, english):
        blocks = uefi_strategy._parse_bcd_blocks(text)
        assert [block["guid"] for block in blocks] == ["{bootmgr}", "{current}"]
        assert blocks[1]["description"] == "Windows\xff11"


def test_parse_displayorder():
    assert uefi_strategy._parse_displayorder(BCD_STORE_STALE) == [
        "{kali-guid}",
        "{current}",
    ]


def test_clean_os_name():
    assert uefi_strategy._clean_os_name("Windows\xff11") == "Windows 11"
    assert uefi_strategy._clean_os_name("  kali  ") == "kali"


def test_os_entry_filtering():
    assert uefi_strategy._is_real_os_entry("kali", "{guid}", "")
    assert uefi_strategy._is_real_os_entry("Windows 11", "{guid}", "")
    assert uefi_strategy._is_real_os_entry("NixOS 24.11", "{guid}", "")
    assert not uefi_strategy._is_real_os_entry("UEFI OS", "{guid}", "")
    assert not uefi_strategy._is_real_os_entry("UEFI:CD/DVD Drive", "{guid}", "")
    assert not uefi_strategy._is_real_os_entry("UEFI:Removable Device", "{guid}", "")
    assert not uefi_strategy._is_real_os_entry("UEFI:Network Device", "{guid}", "")
    assert not uefi_strategy._is_real_os_entry("Unknown", "{guid}", "")
    assert not uefi_strategy._is_real_os_entry("ST500LM034-2GH17A 3202", "{guid}", "")

    # On Linux the Windows manager entry is the real Windows boot entry.
    assert uefi_strategy._is_real_os_entry("Windows Boot Manager", "Boot0000", "")
    # On Windows it is a duplicate of the BCD entry and is hidden.
    assert not uefi_strategy._is_real_os_entry(
        "Windows Boot Manager", "{guid}", "", skip_manager_names=True
    )
    # Other boot managers are real OS loaders and must stay visible.
    assert uefi_strategy._is_real_os_entry(
        "Linux Boot Manager", "{guid}", "", skip_manager_names=True
    )


def test_parse_efibootmgr_output():
    entries = uefi_strategy._parse_efibootmgr_output(EFI_OUTPUT)

    assert [(entry["guid"], entry["name"]) for entry in entries] == [
        ("Boot0000", "Windows Boot Manager"),
        ("Boot0001", "ubuntu"),
    ]


def test_linux_uefi_selects_the_exact_duplicate_entry():
    entries = uefi_strategy._parse_efibootmgr_output(EFI_DUPLICATES)

    assert uefi_strategy._select_linux_uefi_entry(
        entries, "Windows Boot Manager", "Boot0001"
    )["guid"] == "Boot0001"
    assert uefi_strategy._select_linux_uefi_entry(
        entries, "Windows Boot Manager", "Boot0006"
    )["guid"] == "Boot0006"


def test_linux_uefi_switch_uses_selected_entry(monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        if cmd == ["efibootmgr"]:
            if calls.count(["efibootmgr"]) == 1:
                return _Result(EFI_DUPLICATES)
            return _Result(EFI_DUPLICATES_AFTER_BOOT0006)
        return _Result("")

    monkeypatch.setattr(uefi_strategy.subprocess, "run", fake_run)
    monkeypatch.setattr(uefi_strategy.os, "geteuid", lambda: 0)

    assert uefi_strategy._switch_linux_uefi(
        "Windows Boot Manager", reboot=False, entry_id="Boot0006"
    )
    assert ["efibootmgr", "-b", "0006", "-a"] in calls
    assert ["efibootmgr", "-o", "0006,0004,0001,0000"] in calls


def test_linux_uefi_switch_rejects_unapplied_order(monkeypatch):
    def fake_run(cmd, **kwargs):
        if cmd == ["efibootmgr"]:
            return _Result(EFI_DUPLICATES)
        return _Result("")

    monkeypatch.setattr(uefi_strategy.subprocess, "run", fake_run)
    monkeypatch.setattr(uefi_strategy.os, "geteuid", lambda: 0)

    assert not uefi_strategy._switch_linux_uefi(
        "Windows Boot Manager", reboot=False, entry_id="Boot0001"
    )


def test_list_windows_uefi_entries(monkeypatch):
    outputs = {
        ("bcdedit", "/enum"): BCD_STORE,
        ("bcdedit", "/enum", "firmware"): BCD_FIRMWARE,
    }

    def fake_run(cmd, **kwargs):
        return _Result(outputs[tuple(cmd)])

    monkeypatch.setattr(uefi_strategy.subprocess, "run", fake_run)
    monkeypatch.setattr(uefi_strategy.platform, "system", lambda: "Windows")

    entries = uefi_strategy.list_boot_entries_uefi()

    assert [(entry["name"], entry["guid"]) for entry in entries] == [
        ("Windows 11", "{current}"),
        ("kali", "{kali-guid}"),
    ]


def test_windows_to_windows_matches_cleaned_name(monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        command = tuple(cmd)
        if command == ("bcdedit", "/enum"):
            return _Result(BCD_STORE)
        if command == ("bcdedit", "/enum", "{fwbootmgr}"):
            return _Result(FWBOOTMGR_WINDOWS_FIRST)
        if command == (
            "bcdedit",
            "/set",
            "{fwbootmgr}",
            "displayorder",
            "{bootmgr}",
            "/addfirst",
        ):
            # Some firmware reports a benign warning with exit code 1 even
            # though the order was updated.
            return _Result("", returncode=1, stderr="device does not exist")
        return _Result("")

    monkeypatch.setattr(uefi_strategy.subprocess, "run", fake_run)

    assert uefi_strategy._switch_windows_to_windows("Windows 11", reboot=False)
    assert ["bcdedit", "/default", "{current}"] in calls
    assert [
        "bcdedit",
        "/set",
        "{fwbootmgr}",
        "displayorder",
        "{bootmgr}",
        "/addfirst",
    ] in calls


def test_windows_firmware_switch_targets_firmware_boot_manager(monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        command = tuple(cmd)
        if command == ("bcdedit", "/enum", "firmware"):
            return _Result(BCD_FIRMWARE)
        if command == ("bcdedit", "/enum", "{fwbootmgr}"):
            return _Result(FWBOOTMGR_KALI_FIRST)
        if command == ("bcdedit", "/enum", "{bootmgr}"):
            return _Result(BCD_STORE)
        if command == (
            "bcdedit",
            "/set",
            "{fwbootmgr}",
            "displayorder",
            "{kali-guid}",
            "/addfirst",
        ):
            return _Result("", returncode=1, stderr="device does not exist")
        return _Result("")

    monkeypatch.setattr(uefi_strategy.subprocess, "run", fake_run)

    assert uefi_strategy._switch_windows_uefi("kali", reboot=False, windows_to_windows=False)
    assert [
        "bcdedit",
        "/set",
        "{fwbootmgr}",
        "displayorder",
        "{kali-guid}",
        "/addfirst",
    ] in calls
    # Never put a firmware GUID in the Windows Boot Manager menu.
    assert ["bcdedit", "/displayorder", "{kali-guid}", "/addfirst"] not in calls


def test_windows_firmware_switch_rejects_unchanged_order(monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        command = tuple(cmd)
        if command == ("bcdedit", "/enum", "firmware"):
            return _Result(BCD_FIRMWARE)
        if command == ("bcdedit", "/enum", "{fwbootmgr}"):
            return _Result(FWBOOTMGR_WINDOWS_FIRST)
        if command == (
            "bcdedit",
            "/set",
            "{fwbootmgr}",
            "displayorder",
            "{kali-guid}",
            "/addfirst",
        ):
            return _Result("", returncode=1, stderr="device does not exist")
        return _Result("")

    monkeypatch.setattr(uefi_strategy.subprocess, "run", fake_run)

    assert not uefi_strategy._switch_windows_uefi(
        "kali", reboot=False, windows_to_windows=False
    )
    assert ["bcdedit", "/displayorder", "{kali-guid}", "/remove"] not in calls


def test_windows_firmware_switch_cleans_stale_menu_entry(monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        command = tuple(cmd)
        if command == ("bcdedit", "/enum", "firmware"):
            return _Result(BCD_FIRMWARE)
        if command == ("bcdedit", "/enum", "{fwbootmgr}"):
            return _Result(FWBOOTMGR_KALI_FIRST)
        if command == ("bcdedit", "/enum", "{bootmgr}"):
            return _Result(BCD_STORE_STALE)
        return _Result("")

    monkeypatch.setattr(uefi_strategy.subprocess, "run", fake_run)

    assert uefi_strategy._switch_windows_uefi("kali", reboot=False, windows_to_windows=False)
    assert ["bcdedit", "/displayorder", "{kali-guid}", "/remove"] in calls


def test_list_grub_entries(monkeypatch):
    monkeypatch.setattr(
        legacy_strategy,
        "_read_grub_cfg",
        lambda: ("/boot/grub/grub.cfg", GRUB_CFG),
    )

    entries = legacy_strategy._list_grub_entries()

    assert [entry["name"] for entry in entries] == [
        "Ubuntu",
        "Windows Boot Manager (on /dev/sda1)",
    ]
