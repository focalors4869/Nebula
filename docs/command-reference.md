# Nebula Command Reference

This document lists the currently implemented commands and resolution behavior.
Nebula uses original operating-system commands as its primary native command
surface; legacy category wrapper commands (`network`, `system`, `file`,
`process`, `security`, `dev`, `developer`, `custom`, `config`) were removed.

## CLI options

### `nebula --version` / `nebula -V`

Prints the Nebula version and exits with code 0.

```
$ nebula --version
Nebula 0.2.0
```

### `nebula --help` / `nebula -h`

Prints usage information and exits with code 0.

### `nebula [command [arguments...]]`

Resolves a framework command or native OS command. Native execution always uses
an argument list (`shell=False`), preserves argument values, and propagates
output and exit code.

## Command resolution

### Framework commands (registry)

Framework commands are resolved with exact-match priority followed by strict
case-insensitive unique-prefix matching. If multiple candidates match, nothing
is executed and all candidates are listed:

```
NEBULA> sh
Ambiguous command:
  show
  shutdown
  shell

Please specify the command.
```

Example framework abbreviations:

```text
mkd workspace  → mkdir workspace
up             → update
```

### Native command abbreviation (Cisco-style)

Original OS commands are resolved through the platform native command catalog.
Every token is resolved in context:

1. The first token matches native command names (exact priority, then unique
   case-insensitive prefix).
2. Later tokens match known options/subcommands of the resolved command in
   context; values and unknown options are preserved unchanged.
3. Ambiguous command or option prefixes are never executed and list all
   candidates with `Please specify the command.`

Examples (Windows catalog):

```text
ipconfig /all   → ip /a
ipconfig /all   → IP /A
ping 8.8.8.8    → pi 8.8.8.8
ping 8.8.8.8    → pin 8.8.8.8
mkdir test      → mkd test
route print     → route pr
```

`/a` resolves to `/all` only because the preceding token resolved to
`ipconfig`. `ping /a` leaves `/a` unchanged because `/a` is not a known
`ping` keyword. Values such as `8.8.8.8`, paths, and filenames are never
abbreviated.

When an abbreviated command is executed in the interactive shell, the
canonical line is shown in green before output:

```text
NEBULA> pi 1.1.1.1
NEBULA> ping 1.1.1.1
...
```

If the input is already canonical (for example `ping 1.1.1.1`), the extra
resolved line is not shown. There is no `Executing...` output. Pressing Tab
fills a word when exactly one candidate matches (for example `pi` + Tab →
`ping`); ambiguous prefixes are not auto-filled.

Ambiguous option example:

```text
NEBULA> ip /re
Ambiguous command:
  ipconfig /registerdns
  ipconfig /release
  ipconfig /release6
  ipconfig /renew
  ipconfig /renew6

Please specify the command.
```

### Windows native catalog

The Windows catalog defines these 160 executables and contextual keywords.
At runtime, Nebula filters the catalog to executables found on PATH, so `?`,
completion, and help only show commands available on the current machine:

| Command | Known keywords/options (abbreviatable) |
|---|---|
| `7z` | `a`, `x`, `e`, `l`, `t`, `d`, `i`, `-p`, `-o`, `-y`, `-aoa`, `-bb0` |
| `adb` | `devices`, `start-server`, `kill-server`, `shell`, `install`, `uninstall`, `push`, `pull`, `logcat`, `reboot`, `version`, `--version` |
| `aircrack-ng` | `-w`, `-b`, `-e`, `-c`, `-f`, `-h`, `--help`, `--version` |
| `ansible` | `all`, `ping`, `playbook`, `galaxy`, `inventory`, `config`, `doc`, `role`, `-m`, `-a`, `-i`, `-u`, `--limit`, `--tags`, `--check`, `--diff`, `-v`, `--version`, `--help` |
| `arp` | `-a`, `-d`, `-g`, `-N`, `-s`, `-v`, `/?` |
| `attrib` | `+r`, `-r`, `+h`, `-h`, `+s`, `-s`, `+a`, `-a`, `/s`, `/d`, `/?` |
| `aws` | `configure`, `s3`, `ec2`, `iam`, `lambda`, `cloudformation`, `sts`, `eks`, `ecr`, `logs`, `--profile`, `--region`, `--output`, `--version`, `--help` |
| `az` | `login`, `logout`, `account`, `group`, `vm`, `storage`, `network`, `aks`, `webapp`, `functionapp`, `keyvault`, `version`, `--output`, `--subscription`, `--version`, `--help` |
| `bcdedit` | `/enum`, `/create`, `/delete`, `/set`, `/copy`, `/export`, `/import`, `/bootsequence`, `/default`, `/?` |
| `bitsadmin` | `/transfer`, `/create`, `/addfile`, `/complete`, `/suspend`, `/resume`, `/cancel`, `/list`, `/info`, `/reset`, `/?` |
| `bun` | `install`, `add`, `remove`, `update`, `run`, `test`, `build`, `x`, `exec`, `init`, `create`, `pm`, `--version`, `--help` |
| `burpsuite` | `--version`, `--help` |
| `cargo` | `new`, `init`, `build`, `run`, `test`, `check`, `clean`, `update`, `add`, `remove`, `doc`, `publish`, `install`, `fmt`, `clippy`, `--version`, `--help` |
| `certutil` | `-hashfile`, `-dump`, `-decode`, `-encode`, `-urlcache`, `-verify`, `-store`, `-view`, `-ping`, `-?` |
| `chcp` | `/`, `?` |
| `chkdsk` | `/f`, `/r`, `/v`, `/x`, `/i`, `/c`, `/l`, `/scan`, `/spotfix`, `/offlinescanandfix`, `/?` |
| `choco` | `search`, `list`, `info`, `install`, `upgrade`, `uninstall`, `outdated`, `sources`, `config`, `--version`, `--help` |
| `cipher` | `/c`, `/d`, `/e`, `/f`, `/h`, `/k`, `/q`, `/r`, `/s`, `/u`, `/w`, `/x`, `/?` |
| `cmake` | `-S`, `-B`, `--build`, `--install`, `--config`, `-G`, `-D`, `-A`, `-T`, `--version`, `--help` |
| `cmd` | `/c`, `/k`, `/q`, `/d`, `/a`, `/u`, `/?` |
| `code` | `--new-window`, `--reuse-window`, `--wait`, `--goto`, `--install-extension`, `--uninstall-extension`, `--list-extensions`, `--diff`, `--add`, `--version`, `--help` |
| `comp` | `/a`, `/b`, `/c`, `/n`, `/?` |
| `compact` | `/c`, `/u`, `/s`, `/q`, `/v`, `/i`, `/f`, `/compact`, `/uncompact`, `/?` |
| `curl` | `--data`, `--fail`, `--header`, `--head`, `--help`, `--include`, `--location`, `--output`, `--remote-name`, `--request`, `--silent`, `--show-error`, `--user`, `--version` |
| `dig` | `-4`, `-6`, `-q`, `-t`, `-c`, `-x`, `-b`, `-p`, `-f`, `-k`, `-y`, `+short`, `+noall`, `+answer`, `+trace`, `+dnssec`, `@`, `--version`, `--help` |
| `dism` | `/online`, `/image`, `/get-imageinfo`, `/get-features`, `/get-packages`, `/get-drivers`, `/get-wiminfo`, `/enable-feature`, `/disable-feature`, `/add-driver`, `/remove-driver`, `/cleanup-image`, `/scanhealth`, `/checkhealth`, `/restorehealth`, `/?` |
| `dmesg` | `-C`, `-c`, `-H`, `-h`, `-k`, `-L`, `-n`, `-r`, `-T`, `-t`, `-u`, `-w`, `-W`, `-x`, `--color`, `--human`, `--kernel`, `--level`, `--follow`, `--version`, `--help` |
| `docker` | `ps`, `images`, `pull`, `push`, `run`, `exec`, `start`, `stop`, `restart`, `rm`, `rmi`, `logs`, `inspect`, `build`, `compose`, `network`, `volume`, `login`, `logout`, `tag`, `version`, `info`, `--version`, `--help` |
| `dotnet` | `new`, `build`, `run`, `test`, `restore`, `publish`, `clean`, `add`, `remove`, `list`, `--version`, `--info`, `--help` |
| `driverquery` | `/v`, `/fo`, `/nh`, `/si`, `/s`, `/u`, `/p`, `/?` |
| `expand` | `-f`, `-a`, `-r`, `-d`, `-l` |
| `explorer` | `/root`, `/select`, `/separate`, `/e`, `/n` |
| `extrac32` | `/e`, `/l`, `/y`, `/a`, `/?` |
| `fc` | `/a`, `/b`, `/c`, `/i`, `/l`, `/n`, `/off`, `/t`, `/?` |
| `ffmpeg` | `-version`, `-i`, `-c`, `-c:v`, `-c:a`, `-vf`, `-af`, `-ss`, `-to`, `-t`, `-f`, `-y`, `-n`, `-codec`, `-input`, `-output`, `-filter`, `--help` |
| `ffuf` | `-u`, `-w`, `-X`, `-H`, `-d`, `-t`, `-o`, `-of`, `-fc`, `-fs`, `-fw`, `-fl`, `-mc`, `-mr`, `--version`, `--help` |
| `findstr` | `/b`, `/e`, `/l`, `/r`, `/s`, `/i`, `/x`, `/v`, `/n`, `/m`, `/o`, `/p`, `/c:`, `/g:`, `/f:`, `/d:`, `/a:`, `/?` |
| `flyctl` | `auth`, `apps`, `launch`, `deploy`, `status`, `logs`, `secrets`, `volumes`, `machines`, `ssh`, `version`, `--version`, `--help` |
| `format` | `/fs`, `/q`, `/v`, `/y`, `/p`, `/s`, `/?` |
| `fsutil` | `behavior`, `dirty`, `file`, `fsinfo`, `hardlink`, `objectid`, `quota`, `reparsepoint`, `resource`, `sparse`, `usn`, `volume`, `wim`, `?` |
| `ftp` | `-a`, `-d`, `-g`, `-i`, `-n`, `-s`, `-v`, `/?` |
| `gcloud` | `auth`, `config`, `compute`, `storage`, `container`, `iam`, `logging`, `projects`, `version`, `components`, `--project`, `--region`, `--format`, `--version`, `--help` |
| `getmac` | `/fo`, `/nh`, `/s`, `/u`, `/p`, `/v`, `/?` |
| `gh` | `auth`, `repo`, `pr`, `issue`, `run`, `workflow`, `release`, `gist`, `status`, `browse`, `api`, `list`, `view`, `checks`, `--version`, `--help` |
| `git` | `init`, `clone`, `status`, `add`, `commit`, `push`, `pull`, `fetch`, `branch`, `checkout`, `switch`, `merge`, `rebase`, `reset`, `clean`, `restore`, `rm`, `mv`, `log`, `diff`, `show`, `tag`, `remote`, `config`, `rev-parse`, `describe`, `ls-files`, `blame`, `grep`, `--version`, `--help` |
| `go` | `version`, `env`, `run`, `build`, `test`, `mod`, `get`, `install`, `fmt`, `vet`, `list`, `clean`, `doc`, `help` |
| `gobuster` | `dir`, `dns`, `vhost`, `fuzz`, `version`, `-u`, `-w`, `-t`, `-x`, `-o`, `-q`, `--help` |
| `gpg` | `--version`, `--help`, `--list-keys`, `--list-secret-keys`, `--encrypt`, `--decrypt`, `--sign`, `--verify`, `--export`, `--import`, `--gen-key`, `--armor`, `--output`, `--recipient`, `--quiet` |
| `gpresult` | `/r`, `/v`, `/z`, `/scope`, `/user`, `/computer`, `/s`, `/u`, `/p`, `/?` |
| `gpupdate` | `/force`, `/target`, `/wait`, `/logoff`, `/boot`, `/?` |
| `gradle` | `build`, `test`, `run`, `clean`, `assemble`, `check`, `publish`, `tasks`, `dependencies`, `wrapper`, `projects`, `--version`, `--help` |
| `hashcat` | `-m`, `-a`, `-o`, `--potfile-path`, `--show`, `--left`, `--username`, `--force`, `--version`, `--help` |
| `helm` | `install`, `upgrade`, `uninstall`, `list`, `status`, `search`, `repo`, `template`, `lint`, `package`, `show`, `pull`, `version`, `--version`, `--help` |
| `hostname` | none |
| `htop` | `-u`, `-p`, `-d`, `-s`, `-F`, `-C`, `-h`, `-v`, `--version`, `--help` |
| `hydra` | `-l`, `-L`, `-p`, `-P`, `-t`, `-f`, `-V`, `-s`, `-S`, `-o`, `--version`, `--help` |
| `icacls` | `/grant`, `/deny`, `/remove`, `/reset`, `/setowner`, `/save`, `/restore`, `/inheritance:e`, `/t`, `/c`, `/q`, `/?` |
| `inxi` | `-F`, `-b`, `-S`, `-M`, `-m`, `-D`, `-p`, `-i`, `-n`, `-G`, `-A`, `-V`, `--version`, `--help` |
| `ipconfig` | `/all`, `/displaydns`, `/flushdns`, `/registerdns`, `/release`, `/release6`, `/renew`, `/renew6`, `/showclassid`, `/setclassid`, `/?` |
| `iperf3` | `-s`, `-c`, `-p`, `-t`, `-i`, `-u`, `-b`, `-P`, `-R`, `-J`, `-V`, `--version`, `--help` |
| `java` | `-version`, `--version`, `-jar`, `-cp`, `-classpath`, `--help`, `-X` |
| `javac` | `-version`, `--version`, `-d`, `-cp`, `-classpath`, `-source`, `-target`, `--release`, `-Xlint`, `--help` |
| `john` | `--wordlist=`, `--format=`, `--show`, `--test`, `--restore`, `--session=`, `--version`, `--help` |
| `jq` | `-r`, `-c`, `-e`, `-n`, `-s`, `-R`, `-j`, `--raw-output`, `--compact-output`, `--exit-status`, `--null-input`, `--slurp`, `--raw-input`, `--version`, `--help` |
| `kubectl` | `version`, `get`, `describe`, `logs`, `apply`, `create`, `delete`, `edit`, `exec`, `port-forward`, `rollout`, `scale`, `config`, `cluster-info`, `top`, `explain`, `api-resources`, `api-versions`, `--help` |
| `logoff` | `/`, `?` |
| `lsof` | `-i`, `-p`, `-u`, `-c`, `-n`, `-P`, `-a`, `-U`, `-l`, `-t`, `-F`, `--version`, `--help` |
| `ltrace` | `-e`, `-f`, `-p`, `-o`, `-s`, `-S`, `-c`, `-C`, `-l`, `-v`, `-V`, `--version`, `--help` |
| `make` | `all`, `clean`, `install`, `test`, `build`, `run`, `help`, `--version`, `--directory`, `--dry-run`, `--file`, `--jobs` |
| `mongosh` | `--host`, `--port`, `--username`, `--password`, `--authenticationDatabase`, `--eval`, `--file`, `--quiet`, `--version`, `--help` |
| `mountvol` | `/l`, `/d`, `/r`, `/n`, `/e`, `/s`, `/?` |
| `msiexec` | `/i`, `/x`, `/u`, `/f`, `/l`, `/q`, `/qn`, `/qb`, `/quiet`, `/passive`, `/?` |
| `mstsc` | `/v`, `/f`, `/w`, `/h`, `/admin`, `/multimon`, `/?` |
| `mtr` | `-4`, `-6`, `-n`, `-r`, `-w`, `-c`, `-i`, `-s`, `-P`, `-u`, `-T`, `-t`, `--report`, `--report-wide`, `--json`, `--csv`, `--version`, `--help` |
| `mvn` | `clean`, `compile`, `test`, `package`, `install`, `deploy`, `verify`, `validate`, `site`, `dependency`, `spring-boot`, `wrapper`, `--version`, `--help` |
| `mysql` | `--host`, `--user`, `--port`, `--password`, `--database`, `--execute`, `--version`, `--help` |
| `mysqldump` | `-h`, `-u`, `-p`, `-P`, `-D`, `--all-databases`, `--databases`, `--tables`, `--routines`, `--triggers`, `--single-transaction`, `--no-data`, `--where`, `--result-file`, `--version`, `--help` |
| `nbtstat` | `-c`, `-n`, `/?` |
| `nc` | `-l`, `-p`, `-s`, `-w`, `-v`, `-z`, `-u`, `-k`, `-n`, `-c`, `-e`, `-q`, `-i`, `-4`, `-6`, `--listen`, `--verbose`, `--zero`, `--help` |
| `net` | `user`, `users`, `share`, `localgroup`, `group`, `use`, `view`, `start`, `stop`, `pause`, `continue`, `stats`, `session`, `sessions`, `time`, `config`, `accounts`, `computer`, `print`, `help`, `/?` |
| `netsh` | `interface`, `ip`, `ipv4`, `ipv6`, `wlan`, `advfirewall`, `firewall`, `portproxy`, `http`, `trace`, `winsock`, `winhttp`, `show`, `set`, `add`, `delete`, `dump`, `?` |
| `netstat` | `-a`, `-b`, `-e`, `-f`, `-n`, `-o`, `-p`, `-r`, `-s`, `-t`, `-v`, `-x` |
| `nikto` | `-h`, `-host`, `-p`, `-ssl`, `-Tuning`, `-o`, `-Format`, `-update`, `--version` |
| `nmap` | `-sS`, `-sT`, `-sU`, `-sV`, `-sC`, `-A`, `-O`, `-Pn`, `-n`, `-v`, `-p`, `-F`, `-r`, `-6`, `-4`, `-oN`, `-oX`, `--version`, `--help` |
| `node` | `-e`, `--eval`, `-p`, `--print`, `-c`, `--check`, `--inspect`, `--version`, `--help` |
| `notepad` | `/a`, `/?` |
| `npm` | `install`, `i`, `ci`, `uninstall`, `un`, `update`, `up`, `run`, `run-script`, `test`, `start`, `build`, `publish`, `pack`, `init`, `create`, `list`, `ls`, `outdated`, `view`, `show`, `audit`, `config`, `cache`, `--version`, `--help` |
| `npx` | `--yes`, `-y`, `--package`, `-p`, `--version`, `--help` |
| `nslookup` | `-type=`, `-query=`, `-timeout=`, `-retry=`, `-port=`, `-vc`, `-d`, `-debug`, `-?` |
| `openfiles` | `/query`, `/local`, `/disconnect`, `/close`, `/list`, `/files`, `/?` |
| `openssl` | `version`, `help`, `enc`, `dec`, `genrsa`, `rsa`, `req`, `x509`, `verify`, `s_client`, `s_server`, `dgst`, `rand`, `passwd`, `pkcs12`, `--version`, `--help` |
| `pathping` | `-4`, `-6`, `-g`, `-h`, `-n`, `-p`, `-q`, `-R`, `-S`, `-w`, `/?` |
| `pg_dump` | `-h`, `-p`, `-U`, `-d`, `-F`, `-f`, `-t`, `-n`, `-a`, `-s`, `--clean`, `--if-exists`, `--format`, `--file`, `--table`, `--schema`, `--data-only`, `--schema-only`, `--version`, `--help` |
| `ping` | `-4`, `-6`, `-a`, `-f`, `-i`, `-l`, `-n`, `-r`, `-s`, `-t`, `-v`, `-w`, `/?` |
| `pip` | `install`, `uninstall`, `download`, `freeze`, `list`, `show`, `search`, `check`, `wheel`, `hash`, `config`, `cache`, `index`, `--version`, `--help` |
| `pip3` | `install`, `uninstall`, `download`, `freeze`, `list`, `show`, `search`, `check`, `wheel`, `hash`, `config`, `cache`, `index`, `--version`, `--help` |
| `pnpm` | `install`, `i`, `add`, `remove`, `update`, `run`, `test`, `build`, `start`, `publish`, `exec`, `dlx`, `list`, `ls`, `outdated`, `why`, `--version`, `--help` |
| `podman` | `run`, `ps`, `images`, `pull`, `push`, `build`, `exec`, `start`, `stop`, `rm`, `rmi`, `logs`, `inspect`, `compose`, `network`, `volume`, `login`, `logout`, `tag`, `version`, `info`, `--version`, `--help` |
| `powercfg` | `/list`, `/query`, `/batteryreport`, `/energy`, `/sleepstudy`, `/change`, `/setactive`, `/hibernate`, `/devicequery`, `/?` |
| `powershell` | `-NoProfile`, `-NoLogo`, `-ExecutionPolicy`, `-Command`, `-File`, `-EncodedCommand`, `-Version`, `-Help`, `-NonInteractive`, `-WindowStyle` |
| `psql` | `-h`, `-U`, `-d`, `-p`, `-c`, `-f`, `-l`, `--version`, `--help` |
| `pulumi` | `new`, `up`, `preview`, `destroy`, `stack`, `config`, `login`, `logout`, `refresh`, `import`, `output`, `version`, `--version`, `--help` |
| `pwsh` | `-NoProfile`, `-NoLogo`, `-ExecutionPolicy`, `-Command`, `-File`, `-EncodedCommand`, `-Version`, `-Help`, `-NonInteractive`, `-WindowStyle` |
| `py` | `-m`, `-c`, `--version`, `--help` |
| `python` | `-m`, `-c`, `--version`, `--help`, `-i`, `-u`, `-X`, `-W` |
| `python3` | `-m`, `-c`, `--version`, `--help`, `-i`, `-u`, `-X`, `-W` |
| `qwinsta` | `/server`, `/mode`, `/query`, `/?` |
| `redis-cli` | `-h`, `-p`, `-a`, `-n`, `-u`, `-c`, `-x`, `-r`, `-i`, `--scan`, `--latency`, `--stat`, `--info`, `--version`, `--help` |
| `reg` | `query`, `add`, `delete`, `copy`, `export`, `import`, `save`, `restore`, `load`, `unload`, `compare`, `flush`, `/v`, `/ve`, `/s`, `/f`, `/?` |
| `robocopy` | `/e`, `/mir`, `/purge`, `/move`, `/copy`, `/dcopy`, `/sec`, `/xo`, `/xc`, `/xn`, `/np`, `/njh`, `/njs`, `/log`, `/xf`, `/xd`, `/l`, `/z`, `/mt`, `/?` |
| `route` | `print`, `add`, `delete`, `change`, `/?` |
| `rustc` | `--crate-type`, `--emit`, `-g`, `--version`, `--help` |
| `sc` | `query`, `queryex`, `start`, `stop`, `pause`, `continue`, `config`, `description`, `delete`, `create`, `failure`, `failureflag`, `getdisplayname`, `getkeyname`, `sdshow`, `sdset`, `qc`, `qdescription`, `qfailure`, `qfailureflag`, `qsidtype`, `qtriggerinfo`, `querylock`, `/?` |
| `schtasks` | `/query`, `/create`, `/delete`, `/change`, `/run`, `/end`, `/show`, `/tn`, `/tr`, `/sc`, `/st`, `/sd`, `/ru`, `/rp`, `/fo`, `/v`, `/?` |
| `scoop` | `search`, `install`, `update`, `uninstall`, `list`, `info`, `status`, `outdated`, `bucket`, `cache`, `cleanup`, `--version`, `--help` |
| `scp` | `-r`, `-i`, `-q`, `-4`, `-6`, `--help` |
| `sensors` | `-A`, `-u`, `-j`, `-s`, `-f`, `--version`, `--help` |
| `setx` | `/m`, `/s`, `/u`, `/p`, `/?` |
| `sfc` | `/scannow`, `/verifyonly`, `/scanonce`, `/purgecache`, `/?` |
| `sftp` | `-i`, `-b`, `-q`, `--help` |
| `shutdown` | `/s`, `/r`, `/g`, `/h`, `/l`, `/a`, `/t`, `/c`, `/f`, `/i`, `/?` |
| `smartctl` | `-a`, `-i`, `-H`, `-l`, `-t`, `-s`, `-o`, `-S`, `-x`, `-d`, `-T`, `-j`, `--version`, `--help` |
| `socat` | `-d`, `-v`, `-u`, `-U`, `-T`, `-t`, `--help`, `--version` |
| `sqlite3` | `-version`, `-help`, `-header`, `-column`, `-csv`, `-json`, `.help`, `.tables`, `.schema`, `.databases`, `.quit` |
| `sqlmap` | `-u`, `-r`, `-d`, `-D`, `-T`, `-C`, `--dump`, `--dbs`, `--tables`, `--columns`, `--batch`, `--level`, `--risk`, `--os-shell`, `--version`, `--help` |
| `ss` | `-a`, `-l`, `-n`, `-p`, `-t`, `-u`, `-w`, `-x`, `-r`, `-s`, `-i`, `-e`, `-o`, `-m`, `-K`, `-4`, `-6`, `--listening`, `--all`, `--numeric`, `--processes`, `--tcp`, `--udp`, `--summary`, `--info`, `--help` |
| `ssh` | `-p`, `-i`, `-J`, `-o`, `-q`, `-4`, `-6`, `--help` |
| `strace` | `-e`, `-f`, `-p`, `-o`, `-s`, `-t`, `-tt`, `-T`, `-r`, `-c`, `-C`, `-v`, `-x`, `-y`, `-yy`, `-V`, `--version`, `--help` |
| `systeminfo` | `/fo`, `/nh`, `/s`, `/u`, `/p`, `/?` |
| `takeown` | `/f`, `/a`, `/r`, `/d`, `/?` |
| `tar` | `--create`, `--extract`, `--list`, `--gzip`, `--bzip2`, `--file`, `--verbose`, `--directory`, `--version`, `--help` |
| `taskkill` | `/pid`, `/im`, `/f`, `/t`, `/?` |
| `tasklist` | `/fi`, `/fo`, `/nh`, `/s`, `/svc`, `/u`, `/p`, `/v`, `/?` |
| `tcpdump` | `-i`, `-n`, `-nn`, `-v`, `-c`, `-w`, `-r`, `-s`, `-A`, `-X`, `-l`, `-q`, `-e`, `-D`, `--version`, `--help` |
| `telnet` | `-l`, `-f`, `-a`, `-e`, `/?` |
| `terraform` | `init`, `plan`, `apply`, `destroy`, `validate`, `fmt`, `show`, `output`, `state`, `import`, `providers`, `version`, `--version`, `--help` |
| `traceroute` | `-4`, `-6`, `-n`, `-m`, `-p`, `-q`, `-w`, `-f`, `-g`, `-i`, `-I`, `-T`, `-U`, `-s`, `-t`, `-v`, `--help` |
| `tracert` | `-4`, `-6`, `-d`, `-h`, `-j`, `-w`, `-R`, `-S`, `/?` |
| `tree` | `/a`, `/f`, `/?` |
| `tshark` | `-i`, `-r`, `-w`, `-Y`, `-f`, `-c`, `-V`, `-T`, `-e`, `--version`, `--help` |
| `unzip` | `-l`, `-o`, `-q`, `-d`, `-n`, `-p`, `-t`, `-v`, `-j`, `-a`, `--help` |
| `uv` | `init`, `add`, `remove`, `sync`, `run`, `venv`, `pip`, `tool`, `python`, `lock`, `build`, `publish`, `--version`, `--help` |
| `vagrant` | `up`, `halt`, `reload`, `destroy`, `status`, `ssh`, `provision`, `suspend`, `resume`, `snapshot`, `box`, `init`, `validate`, `--version`, `--help` |
| `vercel` | `login`, `logout`, `deploy`, `dev`, `env`, `projects`, `logs`, `domains`, `teams`, `link`, `init`, `--version`, `--help` |
| `virsh` | `list`, `start`, `shutdown`, `reboot`, `destroy`, `create`, `undefine`, `define`, `console`, `dominfo`, `domstate`, `suspend`, `resume`, `autostart`, `vol-list`, `pool-list`, `net-list`, `version`, `--help` |
| `vssadmin` | `list`, `create`, `delete`, `resize`, `shadowstorage`, `/all`, `/quiet`, `/for`, `/?` |
| `watch` | `-n`, `-d`, `-t`, `-c`, `-x`, `-e`, `-g`, `-p`, `--interval`, `--differences`, `--no-title`, `--errexit`, `--version`, `--help` |
| `wevtutil` | `qe`, `ql`, `qi`, `el`, `en`, `ep`, `im`, `cl`, `sl`, `gli`, `gl`, `sli`, `um`, `/?` |
| `wget` | `-c`, `-q`, `-v`, `-O`, `-o`, `-P`, `-t`, `-T`, `-w`, `-r`, `-np`, `-nc`, `-N`, `-S`, `--continue`, `--quiet`, `--verbose`, `--output-document`, `--directory-prefix`, `--tries`, `--timeout`, `--recursive`, `--no-parent`, `--no-clobber`, `--server-response`, `--version`, `--help` |
| `where` | `/r`, `/f`, `/t`, `/?` |
| `whoami` | `/all`, `/groups`, `/priv`, `/fo`, `/nh`, `/user`, `/?` |
| `winget` | `search`, `install`, `upgrade`, `list`, `show`, `uninstall`, `source`, `export`, `import`, `--version`, `--help` |
| `winsat` | `disk`, `cpu`, `mem`, `graphics`, `formal`, `cpuformal`, `memformal`, `diskformal`, `/?` |
| `wireshark` | `-i`, `-k`, `-r`, `-w`, `-Y`, `-f`, `-c`, `-V`, `--version`, `--help` |
| `wmic` | `process`, `service`, `os`, `computersystem`, `logicaldisk`, `memorychip`, `nicconfig`, `useraccount`, `qfe`, `get`, `list`, `where`, `call`, `/format`, `/?` |
| `wrangler` | `login`, `logout`, `dev`, `deploy`, `publish`, `init`, `whoami`, `secret`, `secret:put`, `secret:list`, `secret:delete`, `kv`, `r2`, `version`, `--version`, `--help` |
| `xcopy` | `/e`, `/i`, `/s`, `/y`, `/h`, `/k`, `/r`, `/d`, `/t`, `/c`, `/?` |
| `yarn` | `install`, `add`, `remove`, `upgrade`, `run`, `test`, `build`, `start`, `publish`, `init`, `list`, `info`, `why`, `--version`, `--help` |
| `yq` | `-r`, `-i`, `-y`, `-j`, `-o`, `-e`, `--version`, `--help` |
| `zip` | `-r`, `-q`, `-9`, `-1`, `-d`, `-u`, `-f`, `-m`, `-j`, `-x`, `-i`, `--help` |

### Linux native catalog

The Linux catalog defines these 181 executables and contextual keywords.
At runtime, Nebula filters the catalog to executables found on PATH, so `?`,
completion, and help only show commands available on the current machine:

| Command | Known keywords/options (abbreviatable) |
|---|---|
| `7z` | `a`, `x`, `e`, `l`, `t`, `d`, `i`, `-p`, `-o`, `-y`, `-aoa`, `-bb0` |
| `adb` | `devices`, `start-server`, `kill-server`, `shell`, `install`, `uninstall`, `push`, `pull`, `logcat`, `reboot`, `version`, `--version` |
| `aircrack-ng` | `-w`, `-b`, `-e`, `-c`, `-f`, `-h`, `--help`, `--version` |
| `ansible` | `all`, `ping`, `playbook`, `galaxy`, `inventory`, `config`, `doc`, `role`, `-m`, `-a`, `-i`, `-u`, `--limit`, `--tags`, `--check`, `--diff`, `-v`, `--version`, `--help` |
| `apt` | `update`, `upgrade`, `full-upgrade`, `install`, `remove`, `purge`, `autoremove`, `search`, `show`, `list`, `policy`, `edit-sources`, `clean`, `--version`, `--help` |
| `apt-get` | `update`, `upgrade`, `dist-upgrade`, `install`, `remove`, `purge`, `autoremove`, `autoclean`, `clean`, `source`, `build-dep`, `download`, `check`, `--version`, `--help` |
| `arp` | `-a`, `-n`, `-v`, `-e`, `-d`, `-s`, `-f`, `-i`, `-D`, `--verbose`, `--numeric`, `--help` |
| `awk` | `-F`, `-v`, `-f`, `--field-separator`, `--assign`, `--file`, `--version`, `--help` |
| `aws` | `configure`, `s3`, `ec2`, `iam`, `lambda`, `cloudformation`, `sts`, `eks`, `ecr`, `logs`, `--profile`, `--region`, `--output`, `--version`, `--help` |
| `az` | `login`, `logout`, `account`, `group`, `vm`, `storage`, `network`, `aks`, `webapp`, `functionapp`, `keyvault`, `version`, `--output`, `--subscription`, `--version`, `--help` |
| `bun` | `install`, `add`, `remove`, `update`, `run`, `test`, `build`, `x`, `exec`, `init`, `create`, `pm`, `--version`, `--help` |
| `burpsuite` | `--version`, `--help` |
| `cargo` | `new`, `init`, `build`, `run`, `test`, `check`, `clean`, `update`, `add`, `remove`, `doc`, `publish`, `install`, `fmt`, `clippy`, `--version`, `--help` |
| `cat` | `-A`, `-b`, `-e`, `-E`, `-n`, `-s`, `-T`, `-u`, `-v`, `--number`, `--show-all`, `--version`, `--help` |
| `chgrp` | `-R`, `-v`, `-c`, `-f`, `--recursive`, `--verbose`, `--changes`, `--silent`, `--help` |
| `chmod` | `-R`, `-v`, `-c`, `-f`, `--recursive`, `--verbose`, `--changes`, `--silent`, `--reference`, `--help` |
| `chown` | `-R`, `-v`, `-c`, `-f`, `--recursive`, `--verbose`, `--changes`, `--silent`, `--reference`, `--from`, `--help` |
| `clang` | `--version`, `--help`, `-o`, `-c`, `-S`, `-E`, `-I`, `-L`, `-l`, `-g`, `-O`, `-Wall`, `-Wextra`, `-std` |
| `cmake` | `-S`, `-B`, `--build`, `--install`, `--config`, `-G`, `-D`, `-A`, `-T`, `--version`, `--help` |
| `cmp` | `-i`, `-l`, `-n`, `-s`, `--ignore-initial`, `--print-bytes`, `--verbose`, `--silent`, `--help` |
| `code` | `--new-window`, `--reuse-window`, `--wait`, `--goto`, `--install-extension`, `--uninstall-extension`, `--list-extensions`, `--diff`, `--add`, `--version`, `--help` |
| `cp` | `-a`, `-d`, `-f`, `-i`, `-l`, `-n`, `-p`, `-r`, `-R`, `-s`, `-u`, `-v`, `--archive`, `--force`, `--interactive`, `--recursive`, `--verbose`, `--help` |
| `crontab` | `-l`, `-e`, `-r`, `-u`, `-i`, `--list`, `--edit`, `--remove`, `--user`, `--help` |
| `curl` | `--data`, `--fail`, `--header`, `--head`, `--help`, `--include`, `--location`, `--output`, `--remote-name`, `--request`, `--silent`, `--show-error`, `--user`, `--version` |
| `date` | `-u`, `-R`, `-I`, `-d`, `-s`, `--utc`, `--rfc-3339`, `--iso-8601`, `--date`, `--set`, `--version`, `--help` |
| `df` | `-a`, `-h`, `-H`, `-i`, `-k`, `-m`, `-T`, `-t`, `-x`, `--human-readable`, `--inodes`, `--print-type`, `--type`, `--exclude-type`, `--version`, `--help` |
| `diff` | `-a`, `-b`, `-B`, `-c`, `-i`, `-q`, `-r`, `-s`, `-u`, `-w`, `--brief`, `--ignore-space-change`, `--recursive`, `--unified`, `--version`, `--help` |
| `dig` | `-4`, `-6`, `-q`, `-t`, `-c`, `-x`, `-b`, `-p`, `-f`, `-k`, `-y`, `+short`, `+noall`, `+answer`, `+trace`, `+dnssec`, `@`, `--version`, `--help` |
| `dmesg` | `-C`, `-c`, `-H`, `-h`, `-k`, `-L`, `-n`, `-r`, `-T`, `-t`, `-u`, `-w`, `-W`, `-x`, `--color`, `--human`, `--kernel`, `--level`, `--follow`, `--version`, `--help` |
| `dnf` | `install`, `remove`, `upgrade`, `update`, `search`, `info`, `list`, `repolist`, `clean`, `autoremove`, `provides`, `history`, `check-update`, `--version`, `--help` |
| `docker` | `ps`, `images`, `pull`, `push`, `run`, `exec`, `start`, `stop`, `restart`, `rm`, `rmi`, `logs`, `inspect`, `build`, `compose`, `network`, `volume`, `login`, `logout`, `tag`, `version`, `info`, `--version`, `--help` |
| `dotnet` | `new`, `build`, `run`, `test`, `restore`, `publish`, `clean`, `add`, `remove`, `list`, `--version`, `--info`, `--help` |
| `dpkg` | `-i`, `-r`, `-P`, `-l`, `-L`, `-s`, `-S`, `-c`, `-I`, `-x`, `--configure`, `--get-selections`, `--version`, `--help` |
| `du` | `-a`, `-h`, `-H`, `-s`, `-c`, `-d`, `-k`, `-m`, `-L`, `-x`, `--human-readable`, `--summarize`, `--total`, `--max-depth`, `--apparent-size`, `--version`, `--help` |
| `ethtool` | `-i`, `-k`, `-S`, `-g`, `-G`, `-s`, `-a`, `-A`, `-c`, `-C`, `-l`, `-L`, `-m`, `-p`, `-r`, `-t`, `-d`, `-e`, `-P`, `--version`, `--help` |
| `ffmpeg` | `-version`, `-i`, `-c`, `-c:v`, `-c:a`, `-vf`, `-af`, `-ss`, `-to`, `-t`, `-f`, `-y`, `-n`, `-codec`, `-input`, `-output`, `-filter`, `--help` |
| `ffuf` | `-u`, `-w`, `-X`, `-H`, `-d`, `-t`, `-o`, `-of`, `-fc`, `-fs`, `-fw`, `-fl`, `-mc`, `-mr`, `--version`, `--help` |
| `file` | `-b`, `-f`, `-i`, `-L`, `-N`, `-s`, `-v`, `--brief`, `--mime`, `--version`, `--help` |
| `find` | `-name`, `-iname`, `-type`, `-size`, `-mtime`, `-mmin`, `-path`, `-ipath`, `-maxdepth`, `-mindepth`, `-print`, `-print0`, `-delete`, `-exec`, `-execdir`, `-ok`, `-user`, `-group`, `-perm`, `--version`, `--help` |
| `flyctl` | `auth`, `apps`, `launch`, `deploy`, `status`, `logs`, `secrets`, `volumes`, `machines`, `ssh`, `version`, `--version`, `--help` |
| `free` | `-b`, `-k`, `-m`, `-g`, `-h`, `-s`, `-c`, `-w`, `--bytes`, `--kibi`, `--mebi`, `--gibi`, `--human`, `--seconds`, `--count`, `--wide`, `--version`, `--help` |
| `g++` | `--version`, `--help`, `-o`, `-c`, `-S`, `-E`, `-I`, `-L`, `-l`, `-g`, `-O`, `-Wall`, `-Wextra`, `-std` |
| `gcc` | `--version`, `--help`, `-o`, `-c`, `-S`, `-E`, `-I`, `-L`, `-l`, `-g`, `-O`, `-Wall`, `-Wextra`, `-std` |
| `gcloud` | `auth`, `config`, `compute`, `storage`, `container`, `iam`, `logging`, `projects`, `version`, `components`, `--project`, `--region`, `--format`, `--version`, `--help` |
| `gem` | `install`, `uninstall`, `update`, `list`, `search`, `info`, `build`, `push`, `env`, `--version`, `--help` |
| `gh` | `auth`, `repo`, `pr`, `issue`, `run`, `workflow`, `release`, `gist`, `status`, `browse`, `api`, `list`, `view`, `checks`, `--version`, `--help` |
| `git` | `init`, `clone`, `status`, `add`, `commit`, `push`, `pull`, `fetch`, `branch`, `checkout`, `switch`, `merge`, `rebase`, `reset`, `clean`, `restore`, `rm`, `mv`, `log`, `diff`, `show`, `tag`, `remote`, `config`, `rev-parse`, `describe`, `ls-files`, `blame`, `grep`, `--version`, `--help` |
| `go` | `version`, `env`, `run`, `build`, `test`, `mod`, `get`, `install`, `fmt`, `vet`, `list`, `clean`, `doc`, `help` |
| `gobuster` | `dir`, `dns`, `vhost`, `fuzz`, `version`, `-u`, `-w`, `-t`, `-x`, `-o`, `-q`, `--help` |
| `gpg` | `--version`, `--help`, `--list-keys`, `--list-secret-keys`, `--encrypt`, `--decrypt`, `--sign`, `--verify`, `--export`, `--import`, `--gen-key`, `--armor`, `--output`, `--recipient`, `--quiet` |
| `gradle` | `build`, `test`, `run`, `clean`, `assemble`, `check`, `publish`, `tasks`, `dependencies`, `wrapper`, `projects`, `--version`, `--help` |
| `grep` | `-E`, `-F`, `-G`, `-P`, `-i`, `-v`, `-n`, `-H`, `-h`, `-l`, `-L`, `-c`, `-q`, `-r`, `-R`, `-s`, `-w`, `-x`, `-e`, `-f`, `--extended-regexp`, `--fixed-strings`, `--ignore-case`, `--invert-match`, `--line-number`, `--recursive`, `--count`, `--quiet`, `--color`, `--version`, `--help` |
| `gunzip` | `-c`, `-f`, `-k`, `-l`, `-n`, `-q`, `-r`, `-t`, `-v`, `--force`, `--keep`, `--list`, `--recursive`, `--test`, `--version`, `--help` |
| `gzip` | `-c`, `-d`, `-f`, `-k`, `-l`, `-n`, `-q`, `-r`, `-t`, `-v`, `-1`, `-9`, `--decompress`, `--force`, `--keep`, `--list`, `--recursive`, `--test`, `--version`, `--help` |
| `hashcat` | `-m`, `-a`, `-o`, `--potfile-path`, `--show`, `--left`, `--username`, `--force`, `--version`, `--help` |
| `head` | `-c`, `-n`, `-q`, `-v`, `-z`, `--bytes`, `--lines`, `--quiet`, `--verbose`, `--zero-terminated`, `--version`, `--help` |
| `helm` | `install`, `upgrade`, `uninstall`, `list`, `status`, `search`, `repo`, `template`, `lint`, `package`, `show`, `pull`, `version`, `--version`, `--help` |
| `host` | `-a`, `-A`, `-d`, `-l`, `-t`, `-v`, `-w`, `-W`, `-4`, `-6`, `-r`, `-R`, `-T`, `--version`, `--help` |
| `hostname` | `-f`, `-d`, `-s`, `-i`, `-I`, `-A`, `--fqdn`, `--domain`, `--short`, `--ip-address`, `--all-ip-addresses`, `--version`, `--help` |
| `hostnamectl` | `status`, `set-hostname`, `set-icon-name`, `set-chassis`, `set-deployment`, `set-location`, `--static`, `--transient`, `--pretty`, `--help` |
| `htop` | `-u`, `-p`, `-d`, `-s`, `-F`, `-C`, `-h`, `-v`, `--version`, `--help` |
| `hydra` | `-l`, `-L`, `-p`, `-P`, `-t`, `-f`, `-V`, `-s`, `-S`, `-o`, `--version`, `--help` |
| `id` | `-a`, `-g`, `-G`, `-n`, `-r`, `-u`, `-Z`, `--user`, `--group`, `--groups`, `--name`, `--real`, `--context`, `--help` |
| `ifconfig` | `-a`, `-s`, `-v`, `-S`, `--help` |
| `inxi` | `-F`, `-b`, `-S`, `-M`, `-m`, `-D`, `-p`, `-i`, `-n`, `-G`, `-A`, `-V`, `--version`, `--help` |
| `ip` | `addr`, `route`, `link`, `neigh`, `rule`, `maddr`, `tunnel`, `netns`, `show`, `list`, `get`, `-4`, `-6`, `-s`, `-d`, `-j`, `-p`, `-br`, `--json`, `--pretty`, `--brief`, `--version`, `--help` |
| `iperf3` | `-s`, `-c`, `-p`, `-t`, `-i`, `-u`, `-b`, `-P`, `-R`, `-J`, `-V`, `--version`, `--help` |
| `java` | `-version`, `--version`, `-jar`, `-cp`, `-classpath`, `--help`, `-X` |
| `javac` | `-version`, `--version`, `-d`, `-cp`, `-classpath`, `-source`, `-target`, `--release`, `-Xlint`, `--help` |
| `john` | `--wordlist=`, `--format=`, `--show`, `--test`, `--restore`, `--session=`, `--version`, `--help` |
| `journalctl` | `-b`, `-e`, `-f`, `-n`, `-p`, `-r`, `-u`, `-k`, `-x`, `-o`, `--lines`, `--follow`, `--unit`, `--priority`, `--since`, `--until`, `--boot`, `--reverse`, `--output`, `--vacuum-size`, `--vacuum-time`, `--version`, `--help` |
| `jq` | `-r`, `-c`, `-e`, `-n`, `-s`, `-R`, `-j`, `--raw-output`, `--compact-output`, `--exit-status`, `--null-input`, `--slurp`, `--raw-input`, `--version`, `--help` |
| `kill` | `-l`, `-s`, `-9`, `-15`, `-SIGTERM`, `-SIGKILL`, `-HUP`, `-INT`, `-STOP`, `-CONT`, `-USR1`, `-USR2`, `--list`, `--signal`, `--help` |
| `killall` | `-9`, `-e`, `-i`, `-q`, `-r`, `-u`, `-v`, `-w`, `-s`, `--exact`, `--ignore-case`, `--interactive`, `--quiet`, `--regexp`, `--user`, `--verbose`, `--wait`, `--signal`, `--help` |
| `kubectl` | `version`, `get`, `describe`, `logs`, `apply`, `create`, `delete`, `edit`, `exec`, `port-forward`, `rollout`, `scale`, `config`, `cluster-info`, `top`, `explain`, `api-resources`, `api-versions`, `--help` |
| `less` | `-F`, `-i`, `-N`, `-R`, `-S`, `-X`, `-M`, `+/`, `--quit-if-one-screen`, `--ignore-case`, `--LINE-NUMBERS`, `--RAW-CONTROL-CHARS`, `--chop-long-lines`, `--version`, `--help` |
| `ln` | `-s`, `-f`, `-i`, `-n`, `-v`, `-T`, `--symbolic`, `--force`, `--interactive`, `--no-dereference`, `--verbose`, `--help` |
| `ls` | `-1`, `-a`, `-A`, `-d`, `-F`, `-h`, `-i`, `-l`, `-n`, `-r`, `-R`, `-s`, `-S`, `-t`, `-u`, `-X`, `--all`, `--almost-all`, `--directory`, `--human-readable`, `--long`, `--recursive`, `--reverse`, `--sort`, `--version`, `--help` |
| `lsblk` | `-a`, `-b`, `-d`, `-e`, `-f`, `-J`, `-l`, `-m`, `-n`, `-o`, `-p`, `-P`, `-r`, `-S`, `-s`, `-t`, `-u`, `--all`, `--bytes`, `--fs`, `--json`, `--list`, `--outputs`, `--tree`, `--help` |
| `lsof` | `-i`, `-p`, `-u`, `-c`, `-n`, `-P`, `-a`, `-U`, `-l`, `-t`, `-F`, `--version`, `--help` |
| `ltrace` | `-e`, `-f`, `-p`, `-o`, `-s`, `-S`, `-c`, `-C`, `-l`, `-v`, `-V`, `--version`, `--help` |
| `make` | `all`, `clean`, `install`, `test`, `build`, `run`, `help`, `--version`, `--directory`, `--dry-run`, `--file`, `--jobs` |
| `mkfs` | `-t`, `-V`, `-n`, `-v`, `-c`, `-L`, `-O`, `--type`, `--label`, `--help` |
| `mongosh` | `--host`, `--port`, `--username`, `--password`, `--authenticationDatabase`, `--eval`, `--file`, `--quiet`, `--version`, `--help` |
| `mount` | `-a`, `-f`, `-i`, `-l`, `-n`, `-r`, `-v`, `-w`, `-t`, `-o`, `--all`, `--fake`, `--lazy`, `--read-only`, `--rw`, `--types`, `--options`, `--show-labels`, `--version`, `--help` |
| `mtr` | `-4`, `-6`, `-n`, `-r`, `-w`, `-c`, `-i`, `-s`, `-P`, `-u`, `-T`, `-t`, `--report`, `--report-wide`, `--json`, `--csv`, `--version`, `--help` |
| `mv` | `-f`, `-i`, `-n`, `-u`, `-v`, `-T`, `-t`, `--force`, `--interactive`, `--no-clobber`, `--update`, `--verbose`, `--target-directory`, `--help` |
| `mvn` | `clean`, `compile`, `test`, `package`, `install`, `deploy`, `verify`, `validate`, `site`, `dependency`, `spring-boot`, `wrapper`, `--version`, `--help` |
| `mysql` | `--host`, `--user`, `--port`, `--password`, `--database`, `--execute`, `--version`, `--help` |
| `mysqldump` | `-h`, `-u`, `-p`, `-P`, `-D`, `--all-databases`, `--databases`, `--tables`, `--routines`, `--triggers`, `--single-transaction`, `--no-data`, `--where`, `--result-file`, `--version`, `--help` |
| `nano` | `-B`, `-c`, `-i`, `-l`, `-m`, `-N`, `-w`, `--backup`, `--constantshow`, `--autoindent`, `--linenumbers`, `--mouse`, `--nowrap`, `--version`, `--help` |
| `nc` | `-l`, `-p`, `-s`, `-w`, `-v`, `-z`, `-u`, `-k`, `-n`, `-c`, `-e`, `-q`, `-i`, `-4`, `-6`, `--listen`, `--verbose`, `--zero`, `--help` |
| `netstat` | `-a`, `-l`, `-n`, `-p`, `-t`, `-u`, `-w`, `-x`, `-r`, `-s`, `-i`, `-c`, `-e`, `-o`, `-v`, `-W`, `--numeric`, `--listening`, `--program`, `--tcp`, `--udp`, `--route`, `--statistics`, `--version`, `--help` |
| `nikto` | `-h`, `-host`, `-p`, `-ssl`, `-Tuning`, `-o`, `-Format`, `-update`, `--version` |
| `nmap` | `-sS`, `-sT`, `-sU`, `-sV`, `-sC`, `-A`, `-O`, `-Pn`, `-n`, `-v`, `-p`, `-F`, `-r`, `-6`, `-4`, `-oN`, `-oX`, `--version`, `--help` |
| `nmcli` | `general`, `device`, `connection`, `networking`, `radio`, `monitor`, `status`, `show`, `up`, `down`, `connect`, `disconnect`, `modify`, `add`, `delete`, `--version`, `--help` |
| `node` | `-e`, `--eval`, `-p`, `--print`, `-c`, `--check`, `--inspect`, `--version`, `--help` |
| `npm` | `install`, `i`, `ci`, `uninstall`, `un`, `update`, `up`, `run`, `run-script`, `test`, `start`, `build`, `publish`, `pack`, `init`, `create`, `list`, `ls`, `outdated`, `view`, `show`, `audit`, `config`, `cache`, `--version`, `--help` |
| `npx` | `--yes`, `-y`, `--package`, `-p`, `--version`, `--help` |
| `nslookup` | `-type=`, `-query=`, `-timeout=`, `-retry=`, `-port=`, `-vc`, `-d`, `-debug`, `-?`, `-version`, `-help` |
| `openssl` | `version`, `help`, `enc`, `dec`, `genrsa`, `rsa`, `req`, `x509`, `verify`, `s_client`, `s_server`, `dgst`, `rand`, `passwd`, `pkcs12`, `--version`, `--help` |
| `pacman` | `-S`, `-Sy`, `-Syu`, `-R`, `-Rns`, `-Q`, `-Qe`, `-Qi`, `-Ql`, `-Qs`, `-Ss`, `--version`, `--help` |
| `passwd` | `-a`, `-d`, `-e`, `-l`, `-n`, `-S`, `-u`, `-w`, `-x`, `--status`, `--delete`, `--lock`, `--unlock`, `--expire`, `--help` |
| `pg_dump` | `-h`, `-p`, `-U`, `-d`, `-F`, `-f`, `-t`, `-n`, `-a`, `-s`, `--clean`, `--if-exists`, `--format`, `--file`, `--table`, `--schema`, `--data-only`, `--schema-only`, `--version`, `--help` |
| `pgrep` | `-a`, `-c`, `-f`, `-g`, `-G`, `-l`, `-n`, `-o`, `-P`, `-s`, `-t`, `-u`, `-U`, `-x`, `--full`, `--count`, `--list-name`, `--newest`, `--oldest`, `--parent`, `--user`, `--exact`, `--help` |
| `ping` | `-c`, `-i`, `-I`, `-w`, `-W`, `-s`, `-t`, `-T`, `-q`, `-v`, `-n`, `-4`, `-6`, `-A`, `-D`, `-f`, `-l`, `-M`, `-N`, `-O`, `-Q`, `-S`, `--help`, `--version` |
| `pip` | `install`, `uninstall`, `download`, `freeze`, `list`, `show`, `search`, `check`, `wheel`, `hash`, `config`, `cache`, `index`, `--version`, `--help` |
| `pip3` | `install`, `uninstall`, `download`, `freeze`, `list`, `show`, `search`, `check`, `wheel`, `hash`, `config`, `cache`, `index`, `--version`, `--help` |
| `pkill` | `-c`, `-f`, `-g`, `-G`, `-n`, `-o`, `-P`, `-s`, `-t`, `-u`, `-U`, `-x`, `-9`, `-15`, `--full`, `--count`, `--newest`, `--oldest`, `--parent`, `--user`, `--exact`, `--signal`, `--help` |
| `pnpm` | `install`, `i`, `add`, `remove`, `update`, `run`, `test`, `build`, `start`, `publish`, `exec`, `dlx`, `list`, `ls`, `outdated`, `why`, `--version`, `--help` |
| `podman` | `run`, `ps`, `images`, `pull`, `push`, `build`, `exec`, `start`, `stop`, `rm`, `rmi`, `logs`, `inspect`, `version`, `info`, `--version`, `--help` |
| `ps` | `-a`, `-A`, `-c`, `-C`, `-e`, `-f`, `-F`, `-g`, `-G`, `-H`, `-j`, `-l`, `-M`, `-N`, `-o`, `-p`, `-P`, `-r`, `-s`, `-S`, `-t`, `-T`, `-u`, `-U`, `-w`, `-x`, `--forest`, `--sort`, `--format`, `--user`, `--pid`, `--version`, `--help` |
| `psql` | `-h`, `-U`, `-d`, `-p`, `-c`, `-f`, `-l`, `--version`, `--help` |
| `pulumi` | `new`, `up`, `preview`, `destroy`, `stack`, `config`, `login`, `logout`, `refresh`, `import`, `output`, `version`, `--version`, `--help` |
| `pwd` | `-L`, `-P`, `--logical`, `--physical`, `--version`, `--help` |
| `python` | `-m`, `-c`, `--version`, `--help`, `-i`, `-u`, `-X`, `-W` |
| `python3` | `-m`, `-c`, `--version`, `--help`, `-i`, `-u`, `-X`, `-W` |
| `redis-cli` | `-h`, `-p`, `-a`, `-n`, `-u`, `-c`, `-x`, `-r`, `-i`, `--scan`, `--latency`, `--stat`, `--info`, `--version`, `--help` |
| `rm` | `-f`, `-i`, `-I`, `-r`, `-R`, `-d`, `-v`, `--force`, `--interactive`, `--recursive`, `--dir`, `--verbose`, `--help` |
| `rmdir` | `-p`, `-v`, `--ignore-fail-on-non-empty`, `--parents`, `--verbose`, `--help` |
| `route` | `-n`, `-v`, `-e`, `-ee`, `-C`, `-F`, `-V`, `--numeric`, `--verbose`, `--help` |
| `rpm` | `-i`, `-U`, `-e`, `-q`, `-qa`, `-qi`, `-ql`, `-qf`, `-qc`, `-qd`, `--version`, `--help` |
| `rsync` | `-a`, `-v`, `-h`, `-z`, `-r`, `-l`, `-p`, `-t`, `-g`, `-o`, `-D`, `-P`, `-n`, `-u`, `-d`, `-e`, `--delete`, `--exclude`, `--include`, `--dry-run`, `--progress`, `--archive`, `--verbose`, `--compress`, `--recursive`, `--links`, `--perms`, `--times`, `--group`, `--owner`, `--devices`, `--specials`, `--partial`, `--rsh`, `--version`, `--help` |
| `ruby` | `-v`, `--version`, `-e`, `-c`, `-w`, `-I`, `-r`, `--help` |
| `rustc` | `--crate-type`, `--emit`, `-g`, `--version`, `--help` |
| `scp` | `-r`, `-i`, `-q`, `-4`, `-6`, `--help` |
| `sed` | `-n`, `-e`, `-f`, `-i`, `-E`, `-r`, `-s`, `--quiet`, `--expression`, `--file`, `--in-place`, `--regexp-extended`, `--separate`, `--version`, `--help` |
| `sensors` | `-A`, `-u`, `-j`, `-s`, `-f`, `--version`, `--help` |
| `service` | `start`, `stop`, `restart`, `reload`, `status`, `--status-all`, `--help` |
| `sftp` | `-i`, `-b`, `-q`, `--help` |
| `shutdown` | `-h`, `-r`, `-P`, `-c`, `-k`, `-t`, `+0`, `now`, `--help` |
| `smartctl` | `-a`, `-i`, `-H`, `-l`, `-t`, `-s`, `-o`, `-S`, `-x`, `-d`, `-T`, `-j`, `--version`, `--help` |
| `snap` | `install`, `remove`, `refresh`, `list`, `find`, `info`, `services`, `version`, `--version`, `--help` |
| `socat` | `-d`, `-v`, `-u`, `-U`, `-T`, `-t`, `--help`, `--version` |
| `sort` | `-b`, `-c`, `-d`, `-f`, `-g`, `-h`, `-i`, `-k`, `-m`, `-n`, `-r`, `-R`, `-s`, `-t`, `-u`, `-V`, `-z`, `--check`, `--ignore-case`, `--key`, `--numeric-sort`, `--reverse`, `--unique`, `--version-number`, `--version`, `--help` |
| `sqlite3` | `-version`, `-help`, `-header`, `-column`, `-csv`, `-json`, `.help`, `.tables`, `.schema`, `.databases`, `.quit` |
| `sqlmap` | `-u`, `-r`, `-d`, `-D`, `-T`, `-C`, `--dump`, `--dbs`, `--tables`, `--columns`, `--batch`, `--level`, `--risk`, `--os-shell`, `--version`, `--help` |
| `ss` | `-a`, `-l`, `-n`, `-p`, `-t`, `-u`, `-w`, `-x`, `-r`, `-s`, `-i`, `-e`, `-o`, `-m`, `-K`, `-4`, `-6`, `--listening`, `--all`, `--numeric`, `--processes`, `--tcp`, `--udp`, `--summary`, `--info`, `--help` |
| `ssh` | `-p`, `-i`, `-J`, `-o`, `-q`, `-4`, `-6`, `--help` |
| `stat` | `-c`, `-f`, `-L`, `-t`, `--format`, `--file-system`, `--dereference`, `--terse`, `--version`, `--help` |
| `strace` | `-e`, `-f`, `-p`, `-o`, `-s`, `-t`, `-tt`, `-T`, `-r`, `-c`, `-C`, `-v`, `-x`, `-y`, `-yy`, `-V`, `--version`, `--help` |
| `su` | `-`, `-l`, `-c`, `-s`, `-m`, `-p`, `--login`, `--command`, `--shell`, `--preserve-environment`, `--help` |
| `sudo` | `-u`, `-i`, `-s`, `-E`, `-H`, `-k`, `-l`, `-v`, `-V`, `--user`, `--login`, `--shell`, `--preserve-env`, `--list`, `--validate`, `--version`, `--help` |
| `systemctl` | `status`, `start`, `stop`, `restart`, `reload`, `enable`, `disable`, `is-active`, `is-enabled`, `is-failed`, `list-units`, `list-unit-files`, `list-sockets`, `list-timers`, `show`, `cat`, `daemon-reload`, `--failed`, `--all`, `--user`, `--system`, `--now`, `--type`, `--state`, `--version`, `--help` |
| `tail` | `-c`, `-f`, `-F`, `-n`, `-q`, `-v`, `-z`, `--bytes`, `--follow`, `--lines`, `--quiet`, `--verbose`, `--zero-terminated`, `--version`, `--help` |
| `tar` | `--create`, `--extract`, `--list`, `--gzip`, `--bzip2`, `--file`, `--verbose`, `--directory`, `--version`, `--help` |
| `tcpdump` | `-i`, `-n`, `-nn`, `-v`, `-c`, `-w`, `-r`, `-s`, `-A`, `-X`, `-l`, `-q`, `-e`, `-D`, `--version`, `--help` |
| `terraform` | `init`, `plan`, `apply`, `destroy`, `validate`, `fmt`, `show`, `output`, `state`, `import`, `providers`, `version`, `--version`, `--help` |
| `timedatectl` | `status`, `show`, `list-timezones`, `set-time`, `set-timezone`, `set-ntp`, `--no-pager`, `--version`, `--help` |
| `top` | `-b`, `-c`, `-d`, `-H`, `-i`, `-n`, `-o`, `-p`, `-u`, `-U`, `-w`, `--batch`, `--delay`, `--iterations`, `--pid`, `--user`, `--version`, `--help` |
| `touch` | `-a`, `-c`, `-d`, `-h`, `-m`, `-r`, `-t`, `--no-create`, `--date`, `--reference`, `--time`, `--version`, `--help` |
| `tracepath` | `-4`, `-6`, `-n`, `-b`, `-l`, `-m`, `-p`, `--help` |
| `traceroute` | `-4`, `-6`, `-n`, `-m`, `-p`, `-q`, `-w`, `-f`, `-g`, `-i`, `-I`, `-T`, `-U`, `-s`, `-t`, `-v`, `--help` |
| `tree` | `-a`, `-d`, `-f`, `-h`, `-i`, `-L`, `-l`, `-p`, `-s`, `-D`, `-C`, `--version`, `--help` |
| `truncate` | `-c`, `-o`, `-r`, `-s`, `--no-create`, `--io-blocks`, `--reference`, `--size`, `--version`, `--help` |
| `tshark` | `-i`, `-r`, `-w`, `-Y`, `-f`, `-c`, `-V`, `-T`, `-e`, `--version`, `--help` |
| `umount` | `-a`, `-f`, `-l`, `-n`, `-r`, `-t`, `-v`, `-R`, `--all`, `--force`, `--lazy`, `--recursive`, `--types`, `--verbose`, `--version`, `--help` |
| `uname` | `-a`, `-s`, `-n`, `-r`, `-v`, `-m`, `-p`, `-i`, `-o`, `--all`, `--kernel-name`, `--nodename`, `--kernel-release`, `--kernel-version`, `--machine`, `--operating-system`, `--version`, `--help` |
| `uniq` | `-c`, `-d`, `-D`, `-f`, `-i`, `-s`, `-u`, `-w`, `-z`, `--count`, `--repeated`, `--ignore-case`, `--skip-fields`, `--skip-chars`, `--unique`, `--zero-terminated`, `--help` |
| `unzip` | `-l`, `-o`, `-q`, `-d`, `-n`, `-p`, `-t`, `-v`, `-j`, `-a`, `--help` |
| `uptime` | `-p`, `-s`, `-h`, `--pretty`, `--since`, `--help` |
| `uv` | `init`, `add`, `remove`, `sync`, `run`, `venv`, `pip`, `tool`, `python`, `lock`, `build`, `publish`, `--version`, `--help` |
| `vagrant` | `up`, `halt`, `reload`, `destroy`, `status`, `ssh`, `provision`, `suspend`, `resume`, `snapshot`, `box`, `init`, `validate`, `--version`, `--help` |
| `vercel` | `login`, `logout`, `deploy`, `dev`, `env`, `projects`, `logs`, `domains`, `teams`, `link`, `init`, `--version`, `--help` |
| `vim` | `-R`, `-u`, `-N`, `-n`, `-o`, `-O`, `-p`, `-d`, `-c`, `-S`, `--version`, `--help` |
| `virsh` | `list`, `start`, `shutdown`, `reboot`, `destroy`, `create`, `undefine`, `define`, `console`, `dominfo`, `domstate`, `suspend`, `resume`, `autostart`, `vol-list`, `pool-list`, `net-list`, `version`, `--help` |
| `w` | `-h`, `-s`, `-f`, `-i`, `-u`, `--no-header`, `--short`, `--from`, `--help` |
| `watch` | `-n`, `-d`, `-t`, `-c`, `-x`, `-e`, `-g`, `-p`, `--interval`, `--differences`, `--no-title`, `--errexit`, `--version`, `--help` |
| `wc` | `-c`, `-l`, `-L`, `-m`, `-w`, `--bytes`, `--lines`, `--max-line-length`, `--chars`, `--words`, `--version`, `--help` |
| `wevtutil` | `qe`, `ql`, `qi`, `el`, `en`, `ep`, `im`, `cl`, `sl`, `gli`, `gl`, `sli`, `um`, `/?` |
| `wget` | `-c`, `-q`, `-v`, `-O`, `-o`, `-P`, `-t`, `-T`, `-w`, `-r`, `-np`, `-nc`, `-N`, `-S`, `--continue`, `--quiet`, `--verbose`, `--output-document`, `--directory-prefix`, `--tries`, `--timeout`, `--recursive`, `--no-parent`, `--no-clobber`, `--server-response`, `--version`, `--help` |
| `who` | `-a`, `-b`, `-d`, `-H`, `-l`, `-m`, `-q`, `-r`, `-s`, `-T`, `-u`, `--all`, `--boot`, `--heading`, `--login`, `--message`, `--users`, `--help` |
| `whoami` | `--help`, `--version` |
| `whois` | `-h`, `-p`, `-H`, `-i`, `-I`, `-m`, `-r`, `-R`, `-T`, `--help` |
| `wireshark` | `-i`, `-k`, `-r`, `-w`, `-Y`, `-f`, `-c`, `-V`, `--version`, `--help` |
| `wrangler` | `login`, `logout`, `dev`, `deploy`, `publish`, `init`, `whoami`, `secret`, `secret:put`, `secret:list`, `secret:delete`, `kv`, `r2`, `version`, `--version`, `--help` |
| `xargs` | `-0`, `-a`, `-d`, `-E`, `-I`, `-n`, `-P`, `-r`, `-t`, `--null`, `--arg-file`, `--delimiter`, `--replace`, `--max-args`, `--max-procs`, `--version`, `--help` |
| `yarn` | `install`, `add`, `remove`, `upgrade`, `run`, `test`, `build`, `start`, `publish`, `init`, `list`, `info`, `why`, `--version`, `--help` |
| `yq` | `-r`, `-i`, `-y`, `-j`, `-o`, `-e`, `--version`, `--help` |
| `yum` | `install`, `remove`, `upgrade`, `update`, `search`, `info`, `list`, `repolist`, `clean`, `autoremove`, `provides`, `history`, `check-update`, `--version`, `--help` |
| `zip` | `-r`, `-q`, `-9`, `-1`, `-d`, `-u`, `-f`, `-m`, `-j`, `-x`, `-i`, `--help` |

Existing OS executables outside the Windows/Linux catalogs and unknown
option/value tokens continue through exact native pass-through. A token that
matches neither a framework command nor the native catalog and is not an
existing OS executable is rejected as an unknown command:

```text
NEBULA> pign 1.1.1.1
Unknown command: pign
Please check the spelling and type the command again.
```

The message is displayed in white, exits with code 127, and does not prompt for
confirmation or execute anything. The macOS native catalog is not populated
yet; macOS native commands remain exact pass-through until its catalog is
added.

### Native pass-through safety and risk

- Native stdout/stderr is streamed live to the interface while the command is
  running (for example, `ping` shows each reply as it arrives). Timeout and
  cancellation still terminate the direct child process and keep partial
  output already displayed.
- Existing OS executables outside the catalog whose behavior is not understood
  require confirmation by default (`Continue? [y/N]: `, default No).
- Read-only catalog commands such as `ping`, `systeminfo`, `tasklist`,
  `netstat`, `hostname`, `whoami`, `where`, `findstr`, `nslookup`, `tracert`,
  and safe `ipconfig`/`arp`/`route`/`sc` query forms are classified `SAFE`.
- Dangerous/unknown native operations follow the existing confirmation policy.
- Shell operators (`|`, `>`, `&&`, `;`, `<`, `&`) in line input are rejected.
- A token that matches neither the framework/catalog nor an existing OS
  executable reports `Unknown command: <name>` in white with a spelling hint
  and exit code 127, without confirmation or execution. If a catalog-resolved
  command cannot be found at launch time, Nebula reports
  `Error: Executable not found: <name>` and exit code 127. Programs are never
  installed automatically.
- Process timeout defaults to 30 seconds (`settings.timeout`); timeouts exit
  124. Only the direct child process is terminated (process-tree termination is
  not implemented).

## Framework commands

### `mkdir <path>`

Create a directory (MODERATE risk; negation supported). Prefix form `mkd` works.

```
NEBULA> mkdir workspace
NEBULA> mkd workspace
```

Negation `no mkdir <path>` removes an empty directory (DANGEROUS inverse risk,
requires confirmation). It refuses symlinks, filesystem roots, the current
working directory or its parents, and non-empty directories.

### `cd <path>`

Change the current process working directory (SAFE). Changes are local to the
Nebula process/session and do not modify the parent shell's directory.

### `export NAME=VALUE` / `set NAME=VALUE`

Set an environment variable for the current process and inherited subprocesses
(MODERATE). Values are not echoed in output; sensitive assignments are masked
in previews and history.

### Shell Session — `nebula enable` / `no nebula enable`

`nebula enable` enters the interactive shell in the current process (SAFE,
negation supported). Native CLI prefix `nebula en` enters the session; `nebula
e` is ambiguous between `export` and `enable` and exits 2 without execution.
Inside an active session, recursive `nebula enable` is rejected; `no nebula
enable` / `no nebula en` exits.

### `update`

Check for and apply a stable Nebula update (MODERATE, negation: no). Prefix
forms `u`, `up`, `upd`, `upda`, `update` resolve normally. See the Update
System section below.

### Shell help commands

- `help` — list framework and native commands.
- `help <command...>` — show registry command metadata.
- `?` — general help.
- `<prefix>?` — context help. Registered commands show metadata or available
  subcommands. Native commands resolve through the native catalog and show the
  canonical command line plus remaining known tokens, for example:
  `ip ?` → `ipconfig` + options; `ip /a ?` → `ipconfig /all` + remaining
  options. After Enter, the original prefix without `?` is prefilled on the
  next prompt so typing can continue.
- `alias`, `alias <name>`, `alias <name> = <expansion>`, `no alias <name>` —
  manage runtime aliases.
- `exit` — exit the interactive shell.

## Update System — `update`

`update` checks the latest stable GitHub Release and displays current/latest
versions and status (`Up to date`, `Update available`, `Installed version is
newer`, `Unable to check for updates`, `No stable release found`). Network,
API, metadata, or checksum errors are never reported as up to date.

When an automatic update is available and supported, Nebula shows the target
version and prompts `Do you want to update Nebula? [y/N] ` (default No; Enter,
`n`, `no`, EOF, and Ctrl+C cancel without changes).

### Automatic update eligibility

- **Supported:** pip-managed virtual environments on Windows and Linux that
  have passed integration tests, after strict environment verification
  (`INSTALLER == pip`, non-editable, prefix-contained, writable, pip available).
- **Manual only:** macOS pip-managed environments until real-hardware testing;
  standalone executables; editable/local source; system Python;
  externally-managed, conda, pipx, and unknown environments.
- macOS pip and all standalone executables remain manual-only; no standalone
  self-replacement helper or hidden maintenance mode exists.

### Integrity and execution

- Fixed repository `focalors4869/Nebula` over HTTPS with TLS validation,
  timeout, bounded responses, URL/redirect allowlists, and strict schema checks.
- Stable releases only (`draft=false`, `prerelease=false`, strict
  `vMAJOR.MINOR.PATCH`); downgrades/pre-releases rejected.
- Required SHA-256 checksum from `SHA256SUMS`/asset digest; missing/conflicting
  checksums abort. Wheel validation rejects traversal, symlinks, duplicate or
  oversized entries, metadata/version mismatches, `Requires-Python`
  incompatibility, dependency changes (`Requires-Dist`), and entry-point
  changes.
- pip runs as an argument list (`shell=False`) via the target environment's
  `sys.executable -m pip --isolated install --no-input --no-index
  --disable-pip-version-check --no-cache-dir --no-deps --upgrade <wheel>` with
  sanitized environment, disabled stdin, and timeout.
- Backup/rollback covers package files, metadata, and console scripts; failed
  or interrupted updates attempt restore and version verification; failed
  rollback preserves recovery journal/backup.
- Update lock/journal live in `.nebula-update` inside the installation prefix;
  state is cleaned after success.
- HTTPS + SHA-256 is integrity checking, not cryptographic publisher
  authentication; a compromised GitHub repository/release is not prevented.
  Independent signing (Sigstore/minisign) is not implemented yet.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | Success, up to date, declined/cancelled, manual-only guidance, installed version newer |
| 1 | Validation/handler/update failure, interrupted apply |
| 2 | Usage/parse error, ambiguous or incomplete command |
| 124 | Native command timeout |
| 127 | Unknown command / executable not found |
| 130 | Execution cancelled |

### Release source contract

Automatic update requires a stable GitHub Release with:

- tag `v<version>` matching package version metadata
- `nebula-<version>-py3-none-any.whl`
- `nebula-<version>.tar.gz`
- `SHA256SUMS` with `<64-hex>  <filename>` entries covering artifacts

## Removed legacy wrapper commands

The following previously registered category wrapper commands were removed from
the project in favor of original native commands and the Cisco-style native
command catalog:

- `network ...`, `system ...`, `file ...`, `process ...`, `security ...`
- `dev ...`, `developer ...`, `custom ...`, `config ...`
- nested `file mkdir` (root `mkdir` remains as a framework command)
