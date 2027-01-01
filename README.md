
# Nebula

**A cross-platform, Cisco IOS-inspired CLI command interpreter and interactive shell.**

Nebula ช่วยจัดการคำสั่ง Network, System, Files และ Processes ผ่านรูปแบบคำสั่งที่เข้าใจง่าย พร้อมระบบควบคุมความปลอดภัยและรองรับคำสั่ง Native ของระบบปฏิบัติการ

[English](#english) · [วิธีใช้งาน](#วิธีใช้งาน) · [ติดตั้ง](#การติดตั้ง) · [คำสั่ง](#คำสั่งที่รองรับ) · [Documentation](#เอกสารเพิ่มเติม)

---

## วิธีใช้งาน

### เปิด Interactive Shell

```bash
nebula
```

เมื่อเข้าสู่ Shell จะพบ Prompt:

```text
NEBULA>
```

### ตัวอย่างคำสั่ง

```text
NEBULA> help
NEBULA> network route
NEBULA> network resolve localhost
NEBULA> network wifi
NEBULA> system services
NEBULA> system logs
NEBULA> file find "*.py" .
NEBULA> file hash README.md sha256
NEBULA> file tree src
NEBULA> config show
NEBULA> config validate
```

### ใช้งานจาก Native Shell

เรียกคำสั่งผ่าน Nebula ได้โดยไม่ต้องเข้า Interactive Shell:

```bash
nebula python --version
nebula git status
```

### เข้าและออก Shell Session

```bash
nebula enable
```

หรือใช้คำสั่งย่อ:

```bash
nebula en
```

ออกจาก Shell:

```text
NEBULA> no nebula enable
```

### คำสั่งช่วยเหลือ

```text
NEBULA> help
NEBULA> ?
NEBULA> network ?
```

---

## การติดตั้ง

รองรับ Windows, Linux และ macOS โดยต้องมี Python 3.11 ขึ้นไป

มี 2 วิธีให้เลือก

### วิธีที่ 1: ติดตั้งครั้งเดียวจบ (แนะนำ)

เลือกคำสั่งตามระบบปฏิบัติการ คัดลอกทั้งหมดแล้ววางใน Terminal ได้เลย

#### Windows — PowerShell

เปิด PowerShell แล้ววางคำสั่งนี้:

```powershell
& {
  $ErrorActionPreference = 'Stop'
  $python = $null

  foreach ($candidate in @(@('py', '-3'), @('python'), @('python3'))) {
    $exe = $candidate[0]
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }

    $prefix = @($candidate | Select-Object -Skip 1)
    & $exe @prefix -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" *> $null

    if ($LASTEXITCODE -eq 0) {
      $python = $candidate
      break
    }
  }

  if (-not $python) { throw 'Nebula requires Python 3.11 or newer.' }

  $dataRoot = if ($env:LOCALAPPDATA) {
    $env:LOCALAPPDATA
  } else {
    [Environment]::GetFolderPath('LocalApplicationData')
  }

  $venv = Join-Path $dataRoot 'Nebula\venv'
  New-Item -ItemType Directory -Force -Path (Split-Path $venv) | Out-Null

  $exe = $python[0]
  $prefix = @($python | Select-Object -Skip 1)

  & $exe @prefix -m venv $venv
  if ($LASTEXITCODE -ne 0) { throw 'Failed to create virtual environment.' }

  $venvPython = Join-Path $venv 'Scripts\python.exe'
  $url = if ($env:NEBULA_URL) {
    $env:NEBULA_URL
  } else {
    'https://github.com/focalors4869/Nebula/archive/refs/tags/v0.1.0.tar.gz'
  }

  & $venvPython -m pip install --upgrade --disable-pip-version-check $url
  if ($LASTEXITCODE -ne 0) { throw 'Nebula installation failed.' }

  $bin = Join-Path $venv 'Scripts'
  $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
  $entries = if ($userPath) { @($userPath -split ';' | Where-Object { $_ }) } else { @() }

  if (-not ($entries | Where-Object { $_.TrimEnd('\') -ieq $bin.TrimEnd('\') })) {
    $newPath = if ($userPath) { "$bin;$userPath" } else { $bin }
    [Environment]::SetEnvironmentVariable('Path', $newPath, 'User')
  }

  $processEntries = @($env:Path -split ';' | Where-Object { $_ })
  if (-not ($processEntries | Where-Object { $_.TrimEnd('\') -ieq $bin.TrimEnd('\') })) {
    $env:Path = "$bin;$env:Path"
  }

  nebula --version
  if ($LASTEXITCODE -ne 0) { throw 'Version verification failed.' }

  nebula --help > $null
  if ($LASTEXITCODE -ne 0) { throw 'Help verification failed.' }

  Write-Host 'Nebula installation completed successfully.'
  nebula enable
}
```

#### Linux / macOS — Bash / Zsh

เปิด Terminal แล้ววางคำสั่งนี้:

```bash
install_nebula() {
  local python="" candidate

  for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1 &&
      "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
      python="$candidate"
      break
    fi
  done

  if [ -z "$python" ]; then
    echo "Nebula requires Python 3.11 or newer." >&2
    return 1
  fi

  local nebula_home="${XDG_DATA_HOME:-$HOME/.local/share}/nebula"
  local venv="$nebula_home/venv"
  local bin="$venv/bin"

  mkdir -p "$nebula_home" || return 1

  "$python" -m venv "$venv" || {
    echo "Failed to create virtual environment." >&2
    return 1
  }

  local url="${NEBULA_URL:-https://github.com/focalors4869/Nebula/archive/refs/tags/v0.1.0.tar.gz}"

  "$venv/bin/python" -m pip install --upgrade --disable-pip-version-check "$url" || {
    echo "Nebula installation failed." >&2
    return 1
  }

  case ":$PATH:" in
    *":$bin:"*) ;;
    *) export PATH="$bin:$PATH" ;;
  esac

  local profile="$HOME/.profile"

  case "${SHELL##*/}" in
    zsh)
      profile="$HOME/.zprofile"
      ;;
    bash)
      if [ "$(uname -s)" = "Darwin" ]; then
        profile="$HOME/.bash_profile"
      else
        profile="$HOME/.bashrc"
      fi
      ;;
  esac

  if ! grep -Fq "# Nebula CLI" "$profile" 2>/dev/null; then
    printf '\n# Nebula CLI\nexport PATH="%s:$PATH"\n' "$bin" >> "$profile"
  fi

  hash -r 2>/dev/null || true

  nebula --version || return 1
  nebula --help >/dev/null || return 1

  echo "Nebula installation completed successfully."
}

NEBULA_URL='https://github.com/focalors4869/Nebula/archive/refs/tags/v0.1.0.tar.gz' install_nebula
nebula enable
```

### วิธีที่ 2: ติดตั้งด้วยตนเอง

เหมาะสำหรับผู้ที่ต้องการควบคุมแต่ละขั้นตอน

**1. ตรวจสอบ Python**

```bash
python --version
```

ต้องเป็น Python 3.11 ขึ้นไป

**2. สร้าง Virtual Environment**

Windows:

```powershell
python -m venv "$env:LOCALAPPDATA\Nebula\venv"
```

Linux / macOS:

```bash
mkdir -p ~/.local/share/nebula
python3 -m venv ~/.local/share/nebula/venv
```

**3. ติดตั้ง Nebula**

Windows:

```powershell
& "$env:LOCALAPPDATA\Nebula\venv\Scripts\python.exe" -m pip install "https://github.com/focalors4869/Nebula/archive/refs/tags/v0.1.0.tar.gz"
```

Linux / macOS:

```bash
~/.local/share/nebula/venv/bin/python -m pip install "https://github.com/focalors4869/Nebula/archive/refs/tags/v0.1.0.tar.gz"
```

**4. เพิ่ม PATH**

Windows — เพิ่มโฟลเดอร์นี้ใน User PATH:

```text
%LOCALAPPDATA%\Nebula\venv\Scripts
```

Linux / macOS — เพิ่มลงใน Shell Profile:

```bash
export PATH="$HOME/.local/share/nebula/venv/bin:$PATH"
```

**5. ตรวจสอบการติดตั้ง**

```bash
nebula --version
nebula --help
```

---

## คำสั่งที่รองรับ

| หมวดหมู่ | ตัวอย่าง |
|---|---|
| Network | `network route`, `network resolve` |
| System | `system services`, `system logs` |
| File | `file find`, `file hash`, `file tree` |
| Configuration | `config show`, `config validate` |
| Process | คำสั่งจัดการ Process |
| Security | คำสั่งตรวจสอบความปลอดภัย |
| Developer | เครื่องมือสำหรับนักพัฒนา |
| Custom | Alias และคำสั่งที่กำหนดเอง |

ดูรายการทั้งหมดได้ที่ [Command Reference](docs/command-reference.md)

---

## ความปลอดภัย

- คำสั่งอันตรายและไม่รู้จักต้องได้รับการยืนยันก่อนทำงาน
- ค่าเริ่มต้นของการยืนยันคือ No
- Native commands ใช้ argument-list execution ไม่ใช้ `shell=True`
- Shell operators เช่น `|`, `>`, `&&` และ `;` ไม่รองรับ
- Plugin ต้องได้รับอนุมัติก่อนใช้งาน

---

## ข้อกำหนดระบบ

| รายการ | รองรับ |
|---|---|
| Windows | Windows 11 — Python 3.11–3.14 tested |
| Linux | Ubuntu 24.04 WSL2 — Python 3.13 tested |
| macOS | Adapter implemented; real hardware not tested |
| Python | 3.11+ |

ต้องเชื่อมต่ออินเทอร์เน็ตขณะติดตั้ง เพื่อดาวน์โหลด Nebula และ Dependencies

---

## เอกสารเพิ่มเติม

- [Command Reference](docs/command-reference.md)
- [Architecture](docs/architecture.md)
- [Plugin Development](docs/plugin-development.md)
- [Security Policy](docs/security-policy.md)
- [Release Checklist](docs/release-checklist.md)
- [Changelog](CHANGELOG.md)

---

## License

Released under the [MIT License](LICENSE).

---

# English

Nebula is a cross-platform, Cisco IOS-inspired CLI command interpreter and interactive shell for Windows, Linux, and macOS.

It provides predictable command resolution, built-in system inspection tools, native OS command pass-through, and explicit security controls.

## Usage

Start the interactive shell:

```bash
nebula
```

Run native commands through Nebula:

```bash
nebula python --version
nebula git status
```

Enter a Shell Session:

```bash
nebula enable
```

Exit the session:

```text
NEBULA> no nebula enable
```

Explore commands:

```text
NEBULA> help
NEBULA> network route
NEBULA> system services
NEBULA> file tree src
NEBULA> config show
```

## Installation

Choose one of the installation methods above:

- **One-shot installation:** Copy and run the command for your operating system.
- **Manual installation:** Create a virtual environment, install the package, and configure PATH yourself.

Requirements: Python 3.11 or newer.

## Features

- Cisco IOS-inspired command resolution with strict prefix matching.
- Explicit command negation using `no`.
- Interactive shell with completion, history, and help.
- Shell Session support.
- Built-in network, system, file, process, security, developer, and configuration commands.
- Native OS command pass-through.
- YAML configuration and scoped aliases.
- Explicit plugin approval and security confirmations.

## Supported Platforms

- Windows 11 — Python 3.11–3.14 tested.
- Ubuntu 24.04 WSL2 — Python 3.13 tested.
- macOS — Adapter implemented and unit-tested with mocks; not verified on real hardware.

## Documentation

- [Command Reference](docs/command-reference.md)
- [Architecture](docs/architecture.md)
- [Plugin Development](docs/plugin-development.md)
- [Security Policy](docs/security-policy.md)
- [Changelog](CHANGELOG.md)

## License

MIT License. See [LICENSE](LICENSE).
