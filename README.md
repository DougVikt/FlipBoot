# FlipBoot - Cross-Platform, Cross-OS Boot Switcher

<div align="center">

![FlipBoot Banner](https://img.shields.io/badge/FlipBoot-v0.2.1--alpha-blue?style=for-the-badge)
![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20Linux%20%7C%20macOS-green?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.8%2B-yellow?style=for-the-badge)
![License](https://img.shields.io/badge/License-MIT-orange?style=for-the-badge)

**A practical, cross-platform tool that detects whether your PC uses UEFI or Legacy BIOS
and switches the next boot to a Windows or Linux installation.**

[Features](#features) • [Installation](#installation) • [Usage](#usage) • [Screenshots](#screenshots) • [Contributing](#contributing)

</div>

---

## Overview

FlipBoot is a powerful, user-friendly command-line tool designed to simplify the process of switching between operating systems on multi-boot configurations. Whether you're running Windows and Linux on the same machine, or multiple versions of Windows, FlipBoot handles the complexity of UEFI and Legacy BIOS boot management behind a beautiful, intuitive interface.

### Why FlipBoot?

- **No more BIOS menus**: Switch OS without restarting into BIOS
- **One-click operation**: Simple double-click to switch and reboot
- **Cross-platform**: Boot switching on Windows and Linux; detection and guidance on macOS
- **Smart detection**: Automatically detects UEFI vs Legacy BIOS
- **Beautiful UI**: Colorful terminal interface with a numbered OS menu
- **Safe and secure**: Built-in integrity checks and security features

---

## Features

### Core Features
- **Automatic Boot Mode Detection** - Detects UEFI vs Legacy BIOS automatically
- **Cross-OS and Same-OS Switching** - See the main scenarios below
- **Same or Separate HDDs** - Works regardless of disk layout
- **Numbered Menu** - Choose an OS by typing a single number
- **Practical Terminal UI** - Clear banners, status lines, and a numbered OS menu

### Main swap scenarios

```text
Linux   -> Windows
Windows -> Linux
macOS   -> Windows   (manual guidance)
macOS   -> Linux     (manual guidance)
```

On macOS, FlipBoot detects the firmware and guides you through the Startup
Manager; it does not change the boot order automatically. Same-OS swaps such as
Linux-to-Linux and Windows-to-Windows are also supported; the platform-specific
sections below explain how each one works.

### UEFI Support
- **Windows**: Uses `bcdedit` to change the `{fwbootmgr}` firmware boot order
- **Linux**: Uses `efibootmgr` for UEFI boot entry management
- **Linux entry identification**: Shows the `Boot####` ID, disk/partition, active state, and EFI loader path so duplicate labels can be distinguished
- **Exact entry selection**: Switches to the chosen `Boot####` instead of the first label match, and warns when labels are duplicated
- **Firmware safety**: Activates explicitly selected inactive entries, supports GPT and MBR paths, and verifies the resulting `BootOrder`
- **Windows-to-Windows**: Uses BCD store for switching between Windows versions
- **Auto-tool detection**: Checks and installs missing tools automatically

### Legacy BIOS Support
- **Linux**: Lists GRUB menu entries and uses `grub-set-default` (or `grub2-set-default`)
- **Windows**: Switches between BCD entries; provides guided setup with EasyBCD, rEFInd, or grub4dos
- **Manual fallback**: Clear instructions for BIOS boot order changes

### macOS Support
- **Detection**: Detects UEFI firmware and reports the platform status
- **Guidance**: Automatic boot switching is not supported; use the macOS Startup Manager (hold Option)

### Security Features
- **File Integrity Verification** - SHA256 checks of the core modules when running from source
- **Modification Detection** - Alerts if project files were changed
- **HTTPS Enforcement** - All downloads use secure HTTPS connections
- **Trusted URL Whitelist** - Downloads verified against known sources
- **Admin Privilege Verification** - Ensures proper permissions before operations
- **Security Status Report** - Comprehensive security overview
- **Auto-Install** - Installs missing tools from official distribution repositories

### Developer Features
- **Modular Architecture** - Clean separation of concerns
- **CLI Interface** - Full command-line support with argparse
- **Extensible** - Easy to add new strategies or platforms
- **No Dependencies** - Pure Python standard library
- **Cross-Platform** - Single codebase for Windows, Linux, and macOS

---

## Installation

### Prerequisites
- Python 3.8 or higher
- Administrator/root privileges (requested automatically)

### Quick Start

#### Windows
1. Download or clone the repository
2. Double-click `run.bat`
3. Follow the on-screen prompts

#### Linux
```bash
git clone https://github.com/DougVikt/FlipBoot.git
cd FlipBoot
chmod +x run.sh
./run.sh
```

#### macOS
```bash
git clone https://github.com/DougVikt/FlipBoot.git
cd FlipBoot
chmod +x run.sh
./run.sh
```

### Manual Installation
```bash
# Clone the repository
git clone https://github.com/DougVikt/FlipBoot.git
cd FlipBoot

# Run directly with Python
python src/flipboot/main.py --help
```

---

## Usage

### Basic Usage

#### Switch to an OS and reboot
```bash
# Switch to Kali Linux
python src/flipboot/main.py --target kali --reboot

# Switch to Ubuntu
python src/flipboot/main.py --target ubuntu -r

# Switch to Windows 11
python src/flipboot/main.py --target "Windows 11" --windows-to-windows --reboot
```

#### List available boot entries
```bash
python src/flipboot/main.py --list
```

#### Switch without rebooting
```bash
python src/flipboot/main.py --target kali
```

### Command Line Options

| Option | Short | Description |
|--------|-------|-------------|
| `--target` | `-t` | Text to match a boot entry, or an exact Linux ID (e.g., kali, ubuntu, "Windows 11", `Boot0003`) |
| `--reboot` | `-r` | Reboot immediately after switching |
| `--list` | `-l` | List all available boot entries and exit |
| `--windows-to-windows` | | Switch between Windows installations |
| `--strict` | | Abort if integrity check fails |

### Examples

#### Linux to Linux
```bash
# Switch from Ubuntu to Kali (same HDD)
python src/flipboot/main.py --target kali --reboot

# Switch from Kali to Fedora (different HDD)
python src/flipboot/main.py --target fedora --reboot

# Switch from Debian to Arch
python src/flipboot/main.py --target arch -r
```

#### Windows to Windows
```bash
# Switch from Windows 10 to Windows 11
python src/flipboot/main.py --target "Windows 11" --windows-to-windows --reboot

# Switch from Windows 11 to Windows 10
python src/flipboot/main.py --target "Windows 10" --windows-to-windows -r
```

#### Cross-OS Switching
```bash
# From Linux to Windows
python src/flipboot/main.py --target "Windows 11" --reboot

# From Windows to Linux
python src/flipboot/main.py --target kali --reboot
```

#### Utility Commands
```bash
# List all boot entries
python src/flipboot/main.py --list

# Strict mode (abort on integrity failure)
python src/flipboot/main.py --target kali --strict

# Security check
python src/flipboot/security.py --check

# Verify file integrity
python src/flipboot/security.py --verify
```

---

## Screenshots

### Main Interface
```
  +==============================================================+
  |                                                              |
  |            _____ _ _       ____              _               |
  |           |  ___| (_)_ __ | __ )  ___   ___ | |_             |
  |           | |_  | | | '_ \|  _ \ / _ \ / _ \| __|            |
  |           |  _| | | | |_) | |_) | (_) | (_) | |_             |
  |           |_|   |_|_| .__/|____/ \___/ \___/ \__|            |
  |                     |_|                                      |
  |                                                              |
  |        FlipBoot - Cross-OS Boot Switcher v0.2.1-alpha        |
  |           UEFI & Legacy BIOS | Windows/Linux/macOS           |
  +==============================================================+
```

### Boot Entries Menu
```
   1. kali                                [Boot0002]  /dev/sda2
      active | \EFI\KALI\GRUBX64.EFI
   2. Windows Boot Manager                [Boot0003]  /dev/sdb1
      active | \EFI\MICROSOFT\BOOT\BOOTMGFW.EFI
   3. Windows Boot Manager                [Boot0004]  /dev/sdb1
      inactive | \EFI\MICROSOFT\BOOT\BOOTMGFW.EFI
```

### Success Output
```
  ==============================================================
  SUCCESS: Boot switched to 'kali'!
  ==============================================================
```

---

## Architecture

```
FlipBoot/
├── src/flipboot/
│   ├── __init__.py          # Version and package metadata
│   ├── main.py              # Entry point with CLI and elevation
│   ├── ui.py                # Terminal UI module (colors, menus, etc.)
│   ├── detector.py          # UEFI/Legacy detection
│   ├── security.py          # Integrity checks and security
│   ├── tool_checker.py      # Tool detection and auto-install
│   ├── uefi_strategy.py     # UEFI boot switching (bcdedit/efibootmgr)
│   └── legacy_strategy.py   # Legacy BIOS boot switching (GRUB/BCD)
├── tests/                   # Regression tests
├── docs/                    # Build documentation
├── build.py                 # PyInstaller/Nuitka build script
├── flipboot_entry.py        # PyInstaller entry point
├── flipboot.spec            # Optional PyInstaller spec
├── version_info.txt         # Windows executable metadata
├── pyproject.toml           # Package configuration
├── setup.py                 # Legacy setuptools configuration
├── run.bat                  # Windows launcher
├── run.sh                   # Linux/macOS launcher
├── README.md                # Documentation
├── CHANGELOG.md             # Release history
├── LICENSE                  # MIT License
└── requirements.txt         # No external runtime dependencies
```

### Module Descriptions

| Module | Description |
|--------|-------------|
| `src/flipboot/main.py` | Entry point, CLI parsing, elevation, orchestration |
| `src/flipboot/ui.py` | Terminal UI with colors, banners, and numbered menus |
| `src/flipboot/detector.py` | Detects UEFI vs Legacy BIOS on all platforms |
| `src/flipboot/security.py` | File integrity, security status, safe downloads |
| `src/flipboot/tool_checker.py` | Detects missing tools, provides install guidance |
| `src/flipboot/uefi_strategy.py` | UEFI boot switching via bcdedit/efibootmgr |
| `src/flipboot/legacy_strategy.py` | Legacy BIOS boot switching via GRUB/BCD |

---

## Requirements

### System Requirements
- **OS**: Windows 10/11 and Linux for automatic switching; macOS for detection and guidance
- **Python**: 3.8 or higher
- **Privileges**: Administrator (Windows) / Root (Linux/macOS)

### Platform-Specific Requirements

#### Windows (UEFI)
- `bcdedit` (built-in, no installation needed)

#### Linux (UEFI)
- `efibootmgr` (auto-installed if missing)

#### Linux (Legacy BIOS)
- `grub-set-default` or `grub2-set-default` (auto-installed if missing)
- `GRUB_DEFAULT=saved` in `/etc/default/grub`
- Systems using the Boot Loader Specification (BLS) may not expose GRUB entries

#### Windows (Legacy BIOS)
- `bcdedit` (built-in) for switching between Windows BCD entries
- EasyBCD or rEFInd for booting Linux from a Windows Legacy boot manager

---

## Security

FlipBoot includes comprehensive security features:

### Integrity Verification
- SHA256 verification of the core modules when running from source
- Modification detection since the previous run
- A warning when files change; `--strict` aborts instead of continuing

### Safe Operations
- HTTPS enforcement for all downloads
- Trusted URL whitelist for external tools
- Admin privilege verification before operations
- Automatic installation of missing Linux tools, with the install command shown before execution

### Security Commands
```bash
# Run security check
python src/flipboot/security.py --check

# Verify file integrity
python src/flipboot/security.py --verify

# Show file hashes
python src/flipboot/security.py --hashes
```

---

## Troubleshooting

### Common Issues

#### "bcdedit not found"
- Ensure you're running on a UEFI system
- Run as Administrator
- Check if Windows is up to date

#### "No firmware entry matching target"
- Use `--list` to see available entries
- Try a different target name
- Ensure the OS is properly installed

#### Linux lists several identical "Windows Boot Manager" entries
- Firmware often keeps duplicate, stale, or inactive entries with the same label
- Each row shows its `Boot####` ID, the partition, and the EFI loader path
- Choose the **active** entry that points to the Windows EFI partition and to
  `\EFI\Microsoft\Boot\bootmgfw.efi`
- Entries shown as `Firmware object` with `no EFI loader path` are vendor
  objects (for example Windows BCD pointers), not bootable disk loaders
- To select an exact entry from the command line, use the ID shown in the list:
  `python src/flipboot/main.py --target Boot0003`

#### "Permission denied"
- Run with Administrator/root privileges
- On Windows, right-click and "Run as Administrator"
- On Linux, use `sudo`

#### "Tool not found"
- The tool checker will guide you through installation
- On Linux, tools are auto-installed
- On Windows, download from the provided links

### Getting Help
```bash
python src/flipboot/main.py --help
python src/flipboot/security.py --help
python src/flipboot/tool_checker.py --help
```

---

## Contributing

Contributions are welcome! Here's how you can help:

1. **Fork** the repository
2. **Create** a feature branch (`git checkout -b feature/amazing-feature`)
3. **Commit** your changes (`git commit -m 'Add amazing feature'`)
4. **Push** to the branch (`git push origin feature/amazing-feature`)
5. **Open** a Pull Request

### Development Setup
```bash
git clone https://github.com/DougVikt/FlipBoot.git
cd FlipBoot
python src/flipboot/main.py --help
```

### Code Style
- Follow PEP 8 guidelines
- Use meaningful variable names
- Add docstrings to functions
- Keep functions focused and small

---

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---

## Acknowledgments

- **bcdedit** - Windows Boot Configuration Data editor
- **efibootmgr** - Linux UEFI boot manager
- **grub** - GNU GRUB bootloader
- **EasyBCD** - Windows bootloader manager
- **rEFInd** - UEFI boot manager

---

## Support

If you find this project useful, please consider:
- Starring the repository on GitHub
- Reporting bugs and issues
- Contributing improvements
- Sharing with others

---

<div align="center">

**Made with ❤️ for the multi-boot community**

[⬆ Back to Top](#flipboot---cross-platform-cross-os-boot-switcher)

</div>