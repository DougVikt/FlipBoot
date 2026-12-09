# Changelog

All notable changes to FlipBoot will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.2.1-alpha] - 2026-12-09

### Fixed
- Windows CI tests no longer fail on the Linux-only `os.geteuid` API; root detection in the Linux UEFI path is now cross-platform-safe

## [0.2.0-alpha] - 2026-12-03

### Added
- Linux boot entries now show their disk/partition, active status, and EFI loader path so duplicate labels can be told apart
- A warning is shown when multiple boot entries share the same label
- Linux UEFI parsing supports GPT and MBR partition paths plus older `efibootmgr` output without device paths
- `--target Boot####` selects an exact Linux firmware entry

## [0.1.7-alpha] - 2026-12-03

### Fixed
- Inactive Linux UEFI entries are activated when the user explicitly selects them
- Linux `BootOrder` changes are read back and verified after switching

## [0.1.6-alpha] - 2026-12-03

### Fixed
- Linux UEFI switching now honors the exact `Boot####` selected in the menu instead of selecting the first entry with a matching label

## [0.1.5-alpha] - 2026-12-03

### Fixed
- Windows UEFI switching now changes the firmware order in `{fwbootmgr}` instead of the Windows Boot Manager menu
- Windows-to-Windows switching now makes Windows Boot Manager first in the firmware order
- Stale firmware entries left in the Windows boot menu by older versions are removed automatically
- Generic firmware device entries (CD/DVD, removable, network) are hidden from the boot list
- Firmware boot-order changes are verified by reading the resulting order, so benign `bcdedit` warnings no longer abort the switch
- The executable now waits for Enter on errors so the message stays visible

### Notes
- This release consolidates four bug-fix increments since `0.1.1-alpha`; the `0.1.2-alpha` test builds were never published

### Known Issues
- Legacy BIOS on Windows with third-party Linux loaders may still require EasyBCD
- macOS boot switching requires manual configuration
- Some non-ASCII characters in boot entry names may display incorrectly
- Systems using the Boot Loader Specification (BLS) may not expose GRUB entries

### Planned for 0.2.0-alpha
- Improved filtering of boot entries
- Better error messages and recovery
- More unit tests for platform-specific parsing
- CI/CD pipeline improvements
- Signed release binaries

## [0.1.1-alpha] - 2026-12-01

### Added
- Regression tests for boot entry parsing and filtering

### Changed
- CLI help headings and the banner now use the FlipBoot project name
- The banner ASCII art now spells "FlipBoot" correctly

### Fixed
- `--target` no longer crashes because of an uninitialized reboot flag
- `--list` now lists entries and exits instead of opening the interactive menu
- Elevation works for frozen executables and pip console scripts
- English `bcdedit` output (`identifier`) is parsed as well as Portuguese (`identificador`)
- `efibootmgr` labels no longer include the device path
- Linux keeps the `Windows Boot Manager` entry visible so Windows can be selected
- Windows-to-Windows switching matches cleaned entry names
- Legacy BIOS systems now list GRUB/BCD entries instead of exiting with no entries
- Windows UEFI/Legacy detection uses `GetFirmwareType` and `winload` paths
- Integrity status is reported consistently after a modification warning
- Python 3.8/3.9 compatibility for type annotations
- `requirements.txt` no longer contains an invalid `python>=3.8` requirement
- CI release job has write permissions and unique per-platform asset names
- Unknown boot labels are hidden from the boot list

### Known Issues
- Legacy BIOS on Windows with third-party Linux loaders may still require EasyBCD
- macOS boot switching requires manual configuration
- Some non-ASCII characters in boot entry names may display incorrectly
- Systems using the Boot Loader Specification (BLS) may not expose GRUB entries

## [0.1.0-alpha] - 2026-11-21

### Added
- Executable build system with PyInstaller
- GitHub Actions workflow for multi-platform builds
- Build documentation (docs/BUILD.md)
- Windows version info file (version_info.txt)
- PyInstaller spec file (flipboot.spec)
- Entry point script (flipboot_entry.py)
- Initial alpha release of FlipBoot
- Cross-platform support (Windows, Linux, macOS)
- UEFI boot mode detection and switching
- Legacy BIOS boot mode detection and switching
- Terminal UI with colors, banners, tables, and progress bars
- Interactive menu for OS selection (numbered list)
- Automatic tool detection and installation
- File integrity verification (SHA256)
- Security status reporting
- Automatic elevation (admin/root) at startup
- Cross-OS switching (Linux-to-Linux, Windows-to-Windows, etc.)
- Windows-to-Windows switching via BCD store
- `--list` flag to display available boot entries
- `--reboot` flag for automatic reboot after switching
- `--strict` flag for strict integrity checking
- `--windows-to-windows` flag for Windows version switching
- `run.bat` and `run.sh` launchers
- Comprehensive README with documentation
- MIT License