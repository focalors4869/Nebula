# Nebula

**Cisco IOS-inspired CLI command interpreter and interactive shell for Windows, Linux, and macOS.**

**ตัวแปลคำสั่ง CLI และ Interactive Shell สไตล์ Cisco IOS สำหรับ Windows, Linux และ macOS**

[ไทย](#ภาษาไทย) · [English](#english) · [Install / การติดตั้ง](#installation--การติดตั้ง) · [Docs](#documentation--เอกสาร)

---

## Installation / การติดตั้ง

ใช้ Python 3.11 ขึ้นไป / Requires Python 3.11+.
**คัดลอกบล็อกเดียวแล้ววางใน Terminal ได้เลย / Copy one block and paste it into your terminal.**

### Windows — PowerShell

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
    'https://github.com/focalors4869/Nebula/archive/refs/heads/main.tar.gz'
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
  nebula --help > $null
  Write-Host 'Nebula installation completed successfully.'
  nebula enable
}
```

### Linux / macOS — Bash / Zsh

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

  local url="${NEBULA_URL:-https://github.com/focalors4869/Nebula/archive/refs/heads/main.tar.gz}"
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
    zsh) profile="$HOME/.zprofile" ;;
    bash)
      if [ "$(uname -s)" = "Darwin" ]; then profile="$HOME/.bash_profile"; else profile="$HOME/.bashrc"; fi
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

install_nebula
nebula enable
```

> ติดตั้งแบบ manual: สร้าง venv แล้ว `pip install` จาก source หรือ wheel ได้ตามปกติ /
> Manual setup: create a virtual environment and install from source or a wheel as usual.

---

## ภาษาไทย

Nebula ใช้คำสั่งต้นฉบับของระบบปฏิบัติการเป็นหลัก เช่น `ipconfig`, `ping`, `mkdir` พร้อมย่อคำสั่งแบบ Cisco IOS ทีละ token และมี framework commands สำหรับใช้งานใน shell

Windows native catalog มี **100 คำสั่ง** ครอบคลุม network, system administration, files, development และ DevOps

### เริ่มใช้งาน

```text
NEBULA> ?
NEBULA> mkdir work
NEBULA> cd work
NEBULA> ipconfig /all
NEBULA> ip /a
NEBULA> pi 127.0.0.1
NEBULA> update
```

### การย่อคำสั่ง

```text
ipconfig /all   → ip /a
ping 8.8.8.8    → pi 8.8.8.8
                → pin 8.8.8.8
mkdir test      → mkd test
```

- ตรงกับคำสั่งหรือ option เต็มก่อน แล้วจึงเทียบ prefix แบบไม่สนตัวพิมพ์เล็ก/ใหญ่
- option ถูกตีความตามคำสั่งก่อนหน้า: `ip /a` → `ipconfig /all`
- ค่า IP, path และชื่อไฟล์ถูกส่งต่อตามเดิม
- ถ้าพิมพ์คำสั่งย่อ จะแสดงบรรทัดคำสั่งเต็มสีเขียวก่อนผลลัพธ์ เช่น `NEBULA> ping 1.1.1.1`; ถ้าพิมพ์เต็มถูกต้องอยู่แล้วจะไม่แสดงบรรทัดนี้
- Native output แสดงแบบเรียลไทม์ เช่น `ping` แสดงแต่ละ reply ทันที
- ถ้ากำกวม ระบบไม่ execute และแสดงรายการ candidate ทั้งหมดพร้อม `Please specify the command.`
- ถ้าไม่ตรงกับ framework/catalog และไม่ใช่ executable ที่มีอยู่จริง จะแสดง `Unknown command: <name>` สีขาวพร้อมคำแนะนำให้ตรวจ spelling
- Tab completion เติมคำให้เมื่อเหลือ candidate เดียว และจะไม่เติมเมื่อกำกวม
- `?` แบบตามบริบท: `ip ?` แสดง `ipconfig` และ token ถัดไปที่ใช้ได้; `ip /a ?` แสดง `ipconfig /all` และตัวเลือกที่ตามได้ หลังกด Enter คำนำหน้าจะถูกเติมไว้ในบรรทัดถัดไป (ไม่มี `?`) เพื่อพิมพ์ต่อได้ทันที

ใช้ `nebula enable` เพื่อเข้า Shell Session, `no nebula enable` หรือ `exit` เพื่อออก, และ `update` เพื่อตรวจสอบ stable release ใหม่

### คำสั่งที่รองรับ

| กลุ่ม | คำสั่ง |
|---|---|
| Framework / Shell | `mkdir`, `cd`, `export`, `set`, `help`, `exit`, `alias` |
| Shell Session | `nebula enable`, `no nebula enable` |
| Update | `update` (`nebula update` จาก native CLI) |
| Network & remote | `arp`, `curl`, `ftp`, `getmac`, `hostname`, `ipconfig`, `nbtstat`, `net`, `netsh`, `netstat`, `nslookup`, `pathping`, `ping`, `route`, `scp`, `sftp`, `ssh`, `telnet`, `tracert` |
| Windows admin | `bcdedit`, `bitsadmin`, `certutil`, `chcp`, `chkdsk`, `choco`, `cipher`, `cmd`, `comp`, `compact`, `dism`, `driverquery`, `expand`, `extrac32`, `fc`, `findstr`, `format`, `fsutil`, `gpresult`, `gpupdate`, `icacls`, `logoff`, `mountvol`, `msiexec`, `mstsc`, `notepad`, `openfiles`, `powercfg`, `powershell`, `pwsh`, `qwinsta`, `reg`, `sc`, `schtasks`, `scoop`, `setx`, `sfc`, `shutdown`, `systeminfo`, `takeown`, `taskkill`, `tasklist`, `tree`, `vssadmin`, `where`, `whoami`, `winget`, `winsat`, `wmic` |
| Files & archives | `7z`, `attrib`, `explorer`, `robocopy`, `tar`, `xcopy` |
| Dev & DevOps | `adb`, `cargo`, `cmake`, `code`, `docker`, `dotnet`, `ffmpeg`, `gh`, `git`, `go`, `java`, `javac`, `kubectl`, `make`, `mysql`, `node`, `npm`, `npx`, `pnpm`, `psql`, `py`, `python`, `python3`, `rustc`, `sqlite3`, `yarn` |
| Native pass-through | executable อื่น ๆ ที่มีอยู่ในระบบนอก catalog เช่น `gcc` หรือเครื่องมือเฉพาะทางอื่น ๆ |

### ความปลอดภัย

- คำสั่งอันตรายและการยืนยันต้องตอบ `y`; ค่าเริ่มต้นคือ No
- Native commands รันด้วย argument list (`shell=False`) ไม่มี shell operator
- Plugin ต้องได้รับอนุมัติก่อนทำงาน
- `settings.preview: false` ปิดบรรทัด resolved ที่เป็นข้อมูลประกอบได้

---

## English

Nebula focuses on original operating-system commands such as `ipconfig`, `ping`, and `mkdir`, with Cisco-style token-by-token abbreviation and a small set of framework commands for the interactive shell.

The Windows native catalog includes **100 commands** covering networking, system administration, files, development, and DevOps.

### Quick start

```text
NEBULA> ?
NEBULA> mkdir work
NEBULA> cd work
NEBULA> ipconfig /all
NEBULA> ip /a
NEBULA> pi 127.0.0.1
NEBULA> update
```

### Command abbreviation

```text
ipconfig /all   → ip /a
ping 8.8.8.8    → pi 8.8.8.8
                → pin 8.8.8.8
mkdir test      → mkd test
```

- Exact command/option names win; otherwise unique case-insensitive prefixes resolve.
- Options are interpreted in context: `ip /a` → `ipconfig /all`.
- IP addresses, paths, filenames, and other values are preserved.
- Abbreviated input prints the canonical command line in green before output, e.g. `NEBULA> ping 1.1.1.1`; canonical input does not repeat it.
- Native output streams live, so commands such as `ping` show each response immediately.
- Ambiguous input is never executed; all candidates are listed with `Please specify the command.`
- Input that matches neither the framework/catalog nor an existing OS executable prints `Unknown command: <name>` in white with a spelling hint.
- Tab completion fills a word only when a single candidate matches; ambiguous matches are left unchanged.
- Context help: `ip ?` shows `ipconfig` and the next tokens that can follow; `ip /a ?` shows `ipconfig /all` and the remaining options. After Enter, the original prefix is prefilled on the next prompt without `?` so you can continue typing.

Use `nebula enable` to enter a Shell Session, `no nebula enable` or `exit` to leave, and `update` to check for a stable release.

### Supported commands

| Group | Commands |
|---|---|
| Framework / Shell | `mkdir`, `cd`, `export`, `set`, `help`, `exit`, `alias` |
| Shell Session | `nebula enable`, `no nebula enable` |
| Update | `update` (`nebula update` from the native CLI) |
| Network & remote | `arp`, `curl`, `ftp`, `getmac`, `hostname`, `ipconfig`, `nbtstat`, `net`, `netsh`, `netstat`, `nslookup`, `pathping`, `ping`, `route`, `scp`, `sftp`, `ssh`, `telnet`, `tracert` |
| Windows admin | `bcdedit`, `bitsadmin`, `certutil`, `chcp`, `chkdsk`, `choco`, `cipher`, `cmd`, `comp`, `compact`, `dism`, `driverquery`, `expand`, `extrac32`, `fc`, `findstr`, `format`, `fsutil`, `gpresult`, `gpupdate`, `icacls`, `logoff`, `mountvol`, `msiexec`, `mstsc`, `notepad`, `openfiles`, `powercfg`, `powershell`, `pwsh`, `qwinsta`, `reg`, `sc`, `schtasks`, `scoop`, `setx`, `sfc`, `shutdown`, `systeminfo`, `takeown`, `taskkill`, `tasklist`, `tree`, `vssadmin`, `where`, `whoami`, `winget`, `winsat`, `wmic` |
| Files & archives | `7z`, `attrib`, `explorer`, `robocopy`, `tar`, `xcopy` |
| Dev & DevOps | `adb`, `cargo`, `cmake`, `code`, `docker`, `dotnet`, `ffmpeg`, `gh`, `git`, `go`, `java`, `javac`, `kubectl`, `make`, `mysql`, `node`, `npm`, `npx`, `pnpm`, `psql`, `py`, `python`, `python3`, `rustc`, `sqlite3`, `yarn` |
| Native pass-through | other executables available on the system outside the catalog, such as `gcc` or specialized tools |

### Security

- Dangerous or confirmation-required commands ask first; the default answer is No.
- Native commands run with argument lists (`shell=False`); shell operators are rejected.
- Plugins require explicit approval before loading.
- `settings.preview: false` can hide the informational resolved command line.

---

## Documentation / เอกสาร

- [Command Reference](docs/command-reference.md)
- [Architecture](docs/architecture.md)
- [Plugin Development](docs/plugin-development.md)
- [Security Policy](docs/security-policy.md)
- [Release Checklist](docs/release-checklist.md)
- [Changelog](CHANGELOG.md)

## License

MIT License. See [LICENSE](LICENSE).
