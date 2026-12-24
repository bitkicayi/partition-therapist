# partition-therapist

my server was 93% full and couldn't tell me why.

it had been holding on to things. old snap revisions it would never go back to. three kernels from a previous life. 3.6 gb of journal entries it kept rereading. and, the whole time, ubuntu had only ever given it half of its own disk.

so i wrote it a therapist. it listens (`status`, `usage`, `health`), helps it let go (`clean`), takes notes on what it isn't ready to let go of yet (`reflect`), and finds the part of itself it never knew it had (`grow`). it runs in a terminal, over ssh, on ubuntu 22.04 and 24.04, and on debian 12. no dependencies, no gui, no judgement.

![a terminal session: the demo server goes from 93% full to 76% after cleanup, then to 16% after growing into the unused half of its disk](docs/demo.gif)

made this for myself. use it if you want ([mit](LICENSE)). the therapist is not licensed. the code is.

## book a session (ubuntu 22.04, 24.04 or debian 12)

the short way, a `.deb` from the latest release:

```bash
cd /tmp && wget https://github.com/bitkicayi/partition-therapist/releases/latest/download/partition-therapist_latest_all.deb
sudo apt install ./partition-therapist_latest_all.deb
```

apt pulls in what it needs and recommends `smartmontools` and `cloud-guest-utils`. (`/tmp`, because apt's own user can't read your home and says so.) coming from `make install`? `sudo make uninstall` first, then `hash -r`, or your shell keeps calling the old address. a newer one installs over the old one the same way; `sudo apt purge partition-therapist` ends the relationship and leaves nothing behind.

the long way, from the repo:

```bash
git clone https://github.com/bitkicayi/partition-therapist.git
cd partition-therapist
sudo make install          # follow-up sessions: git pull && sudo make install
```

that one installs to `/usr/local` on purpose: the therapist does its real work as root, and `sudo` doesn't look in `~/.local/bin`. `sudo make uninstall` undoes it. `make deb` builds the package yourself.

just for you, no root at all (`reflect`, `usage`, your own `dev-caches`):

```bash
pipx install git+https://github.com/bitkicayi/partition-therapist.git
```

either way it's python (3.10 or newer) and the standard library, which all three already have. debian has no snap, so the snap targets politely sit this one out.
you get `partition-therapist` and its short name, `therapist`. follow-up sessions don't update themselves; `therapist --version` tells you which one you're seeing.
the `.deb` and `make install` also leave a man page (`man therapist`, in turkish too) and tab completion for commands, options and `clean` targets, in bash, zsh and fish (new shells only). both are written from the same argument parser as `--help`, so the three can't tell different stories.

two optional friends, only for the parts that need them:

```bash
sudo apt install smartmontools      # health: smart / nvme
sudo apt install cloud-guest-utils  # grow: growpart, for disks resized in the cloud
```

don't want to install anything yet? `python3 -m partition_therapist --demo` from the repo meets a made-up patient instead of yours.

## the couch

```bash
therapist
```

with no arguments in a terminal, you get the couch: seven tabs, one patient.

| key | does |
|---|---|
| `1`–`7`, `Tab`, `←` `→` | status · usage · health · clean · grow · reflect · watch |
| `↑` `↓` `PgUp` `PgDn` | move |
| `Enter` / `Backspace` | usage: go into a directory / back up |
| `/` | usage: type a path |
| `i` | usage: bytes ⇄ number of files. reflect: don't mention this note again |
| `Space` then `a` | clean: pick targets, then apply. reflect: pick notes, then run them |
| `Enter` or `a` | grow: apply the selected proposal |
| `r` | refresh this tab |
| `L` | switch english ⇄ turkish |
| `q` | end the session |

in clean and reflect, the total of what you picked stays at the bottom while you scroll. grow draws the disk before and after. usage shows what is inside the biggest directories before you go in, and watch draws the last 30 days and the next 14.

anything that changes the disk drops out of the tui, runs where you can see it, and waits for you to press enter. without root it can still clean your own developer caches; everything else asks for sudo, and says so.

## sessions, one at a time

```bash
# how is everyone feeling. exits 1 if something is critical, for your cron jobs.
# deleted files a process still holds open get their own section: df counts them, du can't see them
# (without sudo, only your own processes)
# software raid (mdadm) gets its own section: in sync, rebuilding, or missing a disk
therapist status

# where did it all go
therapist usage /var

# out of inodes with space to spare? count files instead of bytes
sudo therapist usage -i /srv/backup

# the hard conversations (needs root and smartmontools).
# nvme drives also confess their wear, their spare blocks and how much they've been written to
sudo therapist health

# what it could let go of. this only looks.
therapist clean -v

# letting go, with consent, one target at a time
sudo therapist clean --apply

# only these. scripts can skip the questions with -y
sudo therapist clean --apply journal snap -y

# the part of itself it didn't know it had
sudo therapist grow
sudo therapist grow --apply 1

# what it thinks you should think about. numbered; nothing runs unless you pick it
therapist reflect
therapist reflect --apply 2 5

# how fast things are getting worse, from a daily diary. exits 1 if something fills up within --days (14)
therapist watch

# what you let go of, when, and what quietly came back (and how fast)
therapist history

# lost? the help has examples. help clean (or any other) goes into detail
therapist help

# everything speaks json, for when a robot is the one asking
therapist status --json | jq '.warnings'
```

![status of the demo server: root at 93%, /srv/backup out of inodes](docs/status.png)

![clean: eleven targets, 16.7 gb the demo server was holding on to](docs/clean.png)

## letting go (`clean`)

| target | what goes | what stays |
|---|---|---|
| `apt-cache` | downloaded `.deb` files | installed packages |
| `autoremove` | orphaned dependencies, old kernels (`apt autoremove --purge`) | the kernel you are running |
| `journal` | journal entries beyond 200 mb | the most recent 200 mb |
| `snap` | disabled snap revisions | the active revision of every snap |
| `snap-unused` | gnome / mesa / theme runtime snaps no app is plugged into, and bases nothing is built on | any snap with an app in it, whoever uses it |
| `flatpak-unused` | runtimes and extensions no installed flatpak app needs | runtimes something still uses |
| `orphan-headers` | kernel header packages whose kernel is already gone | headers of the running kernel and of every installed one |
| `docker` | stopped containers, dangling images, build cache | volumes. always. |
| `crash` | `/var/crash/*.crash` | everything else in there |
| `oldlogs` | rotated logs in `/var/log` (`*.gz`, `*.1`, `*.old`) | the logs being written right now |
| `dev-caches` | pip, uv, npm, yarn, go, gradle and cargo download caches in your home. no sudo needed | the packages already installed from them |

every target shows its estimate and its exact commands before anything happens (`-v`).
`--apply` still asks, target by target. nothing is ever deleted because a screen said it was fine.

## things it won't decide for you (`reflect`)

some things take up a lot of space and still aren't the therapist's call. a venv you might need next week. a browser cache, while the browser is open. the iso you downloaded "just in case" a year ago.
`reflect` writes them down, numbered: what it is, how big, why it's on the list, and the command you would run.
when you've decided, `therapist reflect --apply 2 5` runs those two, showing each command and asking first, and says what the disk saw afterwards. `--apply` with no numbers lets you pick from the list; in the tui it's `Space` and `a`. a note whose app is still open waits until you close it, a root one (kernels, a log in `/var/log`) asks for `sudo`, and one in your home runs as you even under `sudo`, so your files don't end up owned by root. it only ever deletes inside your home.

something you're keeping on purpose? `therapist reflect --ignore 3` (or `i` in the tui) and it stops coming up. the list is in `~/.config/partition-therapist/ignore`; `reflect --ignored` shows it and `--unignore 1` brings one back.

| note | when |
|---|---|
| python venvs, `node_modules` | over 300 mb. says whether a lock file sits next to it, and if not, the hint saves the package list before deleting |
| app caches | brave, chrome, chromium, firefox, spotify, vs code (and its c++ intellisense), slack, discord, claude, thumbnails. over 200 mb. tells you to close the app first if it's running |
| downloads | files over 100 mb in your downloads folder (the real one, `İndirilenler` included), with their age |
| downloaded twice | `report.pdf`, `report (1).pdf`, `report(2).pdf`: the same content in your downloads folder more than once, whatever the names say. keeps the one without a number. over 10 mb of copies, all together |
| forgotten downloads | files nobody opened or changed for a year, together, over 50 mb. to the trash rather than `rm`: a year is long, but not that long |
| trash | over 100 mb. deleted, but not gone |
| spare kernels | two or more besides the running one. one spare is a good idea, more is nostalgia |
| flatpak gpu driver | flatpak apps without the gl extension for your nvidia driver, after a driver update |
| platformio | platforms no `platformio.ini` in your home uses, with their toolchains still installed. its download cache over 200 mb (`pio system prune`). a project's `.pio` over 100 mb, not built for 30 days |
| build output | cargo's `target/`, and a `build/` made by cmake, meson, flutter or gradle. over 100 mb, untouched for 30 days. the next build makes it again |
| old editor extensions | vs code, vs code server and cursor extension folders their own list no longer points at: updated or uninstalled, still on disk. over 100 mb |
| old versions | tools that keep every version they ever were (claude code, for now). the one in use stays. over 100 mb |
| android emulators | an emulator over 1 gb, not started for 90 days |
| duplicates | files over 50 mb that are byte for byte the same (size, then both ends, then a full hash). keeps the oldest. hard links don't count; deleting one frees nothing. reading them doesn't count as you opening them: access times stay as they were |
| steam games | over 1 gb, not played for 180 days, or never |
| big logs | one log over 500 mb, in `/var/log` or a `*.log` in your home. something is shouting; the hint reads its last lines before silencing it |
| ollama models | a model over 1 gb, one note each, counting only the layers no other tag uses. removed with `ollama rm` |
| hugging face cache | a model or dataset over 1 gb, downloaded more than 30 days ago |
| conda | environments over 300 mb (the package list is saved to `~/conda-<name>.yml` first, never over an existing file), and downloaded package archives over 200 mb |
| snapshots | timeshift, btrfs (snapper included), lvm and zfs: how many, since when, and how much they hold when that can be known. the usual answer to "i deleted it and nothing happened". only pointed at, never deleted for you. mostly needs `sudo` |
| ext4's share for root | 5% of every ext4 disk is kept for root. on a data disk that gives back over 1 gb, the note offers `tune2fs -m 1`. never on `/`, `/var` and friends, where it earns its keep; `status` just mentions it there |
| docker images | no container uses them, not even a stopped one, and they arrived over 90 days ago (pulled or tagged here, not built somewhere in 2020). the hint is a plain `docker image rm`: prune keeps a different calendar |

![reflect: a 4.6 gb venv without a lock file, a 5.7 gb iso from last year, three spare kernels](docs/reflect.png)

## keeping a diary (`watch`)

one visit says how full the disk is. it takes a few visits to say how fast.
`watch --record` writes one line a day to `/var/lib/partition-therapist/history.jsonl`: how much each filesystem uses. `watch` draws a straight line through the last 30 days and tells you when it hits the ceiling. `status` (and the tui) warn when that is within 30 days, and call it critical within 7. `status` and the tui also put an arrow next to each filesystem: `↗ 6 days`, `→`, or `↘` for the ones losing weight. no diary, no column.

```bash
sudo systemctl enable --now partition-therapist-watch.timer   # once. it ships disabled: the diary is your call
therapist watch
```

![watch: / gains 1.1 gb a day and is full in about six days; everything else sits still](docs/watch.png)

it also says what grew: the daily page notes how big the directories over 100 mb are (three levels deep, local disks only), and `watch` names the ones that gained the most in the last week. those names go into `dirs.jsonl` beside the diary, readable only by whoever wrote it, so with the timer that's `sudo therapist watch`.

it needs three pages over at least a day before it has an opinion. a sudden drop (you cleaned, you deleted a backup) starts a new trend; until that one has enough pages, the old rate is measured against today's free space, which is usually the question you're asking anyway.
the timer runs once a day at low priority, sandboxed: read-only everywhere except its own folder, no network. no systemd? `sudo therapist watch --record` from cron does the same. the diary keeps 400 days (directory sizes: 35) and stays when you uninstall; it's yours.

### a tap on the shoulder

on a laptop or a desktop, it can come to you instead:

```bash
therapist watch --notify on     # as yourself, no sudo. off removes it, test sends one now
```

> **The disk is almost full**
> / is 96% full, 3.2G left. Full in ~6 days at this rate.
> grew in the last 7 days: ~/.cache/BraveSoftware +2.1G
> What could go: therapist clean -v

click it and the tui opens in a terminal (gnome; elsewhere it depends on the desktop). an hourly systemd user timer looks at space, inodes and raid. you hear from it when something gets worse, once a week while it stays critical, and otherwise not at all. it doesn't need the diary; with one, it also warns before the disk is full. what grew comes from a daily note about your own home (`~/.local/state/partition-therapist/home.jsonl`, 35 days, readable only by you), so `therapist watch` can name names without sudo too. nothing leaves the machine. needs `notify-send` (`libnotify-bin`). turn it off before you uninstall, or the timer stays behind in `~/.config/systemd/user` doing nothing.

### telling prometheus

already running node_exporter? `watch --prom FILE` writes what the therapist knows for its textfile collector: size, used, free and inodes per filesystem, growth per day, days until full, and the state of every raid array. no port is opened; it writes a file, atomically, and node_exporter reads it. `--prom -` prints it instead.
to have the timer do it every day, give it one more line and the one folder it may write to:

```bash
sudo systemctl edit partition-therapist-watch.service
```

```ini
[Service]
ExecStart=
ExecStart=/usr/bin/partition-therapist --lang en watch --record --prom /var/lib/prometheus/node-exporter/partition-therapist.prom
ReadWritePaths=/var/lib/prometheus/node-exporter
```

then alert on `partition_therapist_days_until_full < 7`, or on `partition_therapist_raid_state{state="degraded"} == 1`. smart stays out of it: asking every day would wake disks that went to sleep, and `therapist health` is one command away.

## the other half (`grow`)

the ubuntu server installer (22.04 and 24.04 alike) puts `/` on lvm and gives it half the disk, at most 100 gb. the rest sits in the volume group, unused, forever, unless someone tells it.
`grow` tells it. it also finds space left at the end of a disk after you resized it in the cloud, and grows the last partition and its filesystem (ext4, xfs, btrfs, or an lvm pv underneath them).

![grow: 362 gb waiting in ubuntu-vg, 327 gb at the end of /dev/sda](docs/grow.png)

it only grows. it never shrinks, moves or deletes a partition.
before it touches anything you type the device name, not `y`: `sda1` for a partition, `ubuntu-vg/ubuntu-lv` for a logical volume (lv names repeat across volume groups; your consent shouldn't). the steps it runs are printed first, and they are the same ones you would type yourself (`growpart`, `pvresize`, `lvextend -r`, `resize2fs`).

and before the first of them, it writes down how things were. the partition table goes to `sda.sfdisk`, the lvm metadata to `ubuntu-vg.vg`, both in a dated folder under `/var/lib/partition-therapist/backups/`, readable by root only. if the backup fails, nothing grows. you will probably never need them. if you do:

```bash
sfdisk /dev/sda < /var/lib/partition-therapist/backups/<date>/sda.sfdisk         # the partition table
vgcfgrestore -f /var/lib/partition-therapist/backups/<date>/ubuntu-vg.vg ubuntu-vg  # the lvm metadata
```

these put the map back, not the filesystem. a filesystem that has already grown into the new space has to be restored from your real backups. the therapist keeps notes; it is not your backup.

## boundaries

- read-only by default. root only when you ask for a change.
- every change is shown before it runs and confirmed before it starts.
- every command it runs goes into `/var/log/partition-therapist.log`, with its exit code.
- one failed step stops the rest.
- `grow` saves the partition table and lvm metadata before it starts.
- it never touches docker volumes, never shrinks or deletes a partition, and never brings up your ex.

## it speaks turkish

```bash
therapist --lang tr status
```

it reads `$LANG`, so a turkish system gets turkish without asking. `PT_LANG=en` or `--lang en` overrides it; `L` switches in the tui.
command names, target ids and json keys stay english in both, so scripts don't have to be bilingual.

![the tui in turkish, health tab](docs/tui-tr.png)

## when therapy fails

**`health` says "unknown".** it needs root and `smartmontools`. some usb enclosures refuse to forward smart at all; that's between them and their firmware.

**`health` says "virtual".** you're in a vm (virtio or xen disks). there is no smart in there; the disks belong to the host, and so do their problems.

**`grow` found nothing, but i know there's space.** run it with `sudo`: lvm can't be read without root. gaps under 1 gib are ignored on purpose.

**`grow` says `growpart` is missing.** `sudo apt install cloud-guest-utils`. it's the one tool that grows a partition while it's mounted.

**a command from this readme doesn't exist.** you're seeing an older therapist. `therapist --version`, then the latest `.deb` over it, or `git pull && sudo make install`.

**`usage` says some entries could not be read.** permission denied. `sudo therapist usage /` sees everything.

**the docker estimate was wrong.** docker's reclaimable numbers are estimates, and so is ours. it's labeled as one.

**`clean` freed less than it said.** estimates count files, the disk counts blocks, and snapd sometimes keeps a revision until it's done updating. it tells you both numbers after each target now, the guess and what `df` saw, so at least the disappointment is itemized. try again after snapd is done.

this is still a weekend project, not a replacement for backups. back up first. the therapist would.

## the patient is fake

```bash
therapist --demo
```

`--demo` swaps your machine for a made-up home server with every problem in this readme: a 93% full root, 362 gb nobody's using in the volume group, an hdd with pending sectors, a backup disk out of inodes, and a directory called `backups-final-FINAL-v3`.
"applying" anything in demo mode prints the commands and changes only the fake server, so you can watch the whole story without consequences. the screenshots and the gif above are this patient.

## poking the machine

```bash
make test      # 209 tests, no dependencies, including the tui driven through a fake terminal
make lint      # pyflakes
make demo      # rerecords docs/demo.gif (needs vhs)
make screens   # retakes the screenshots (needs vhs)
```

ci does `lint`, `test` and a real install/uninstall on ubuntu 22.04, 24.04 and debian 12 (in a container).
before 0.1.0, every `--apply` path also ran for real, as root, in a throwaway 22.04 vm: a cloud-resized ext4 partition, a half-used volume group, and a partition-backed pv. all grown while mounted, checksums intact.
before 0.3.0 the same again on 24.04, plus the backups: written, root-only, readable by `sfdisk` and `vgcfgrestore`, and a failed backup stopped the grow before it started. 24.04's newer `lsblk` also caught a bug the tests had missed, which is what vms are for.
before 0.4.0, debian 12 got its own vm: every command, a mounted `grow` with its backup, an emulated nvme drive, and a raid1 that lost a disk on purpose and rebuilt itself.
history lives in [CHANGELOG.md](CHANGELOG.md).
