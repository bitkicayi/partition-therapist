# changelog

the patient's file. strictly confidential, except it's on github.

## unreleased

- the desktop notification names the culprit: "grew in the last 7 days: ~/.cache/BraveSoftware +2.1G". with `watch --notify` on, the hourly look also writes down, once a day, how big the large directories in your home are (`~/.local/state/partition-therapist/home.jsonl`, readable only by you). `therapist watch` without sudo uses the same notes. two pages a day apart, then it knows.
- click the notification and the therapist opens, in a terminal, on its tui. it's in the applications menu now too. (`.deb` and `make install`; on gnome the whole notification is the button.)
- `reflect` finds what hides: timeshift, btrfs, lvm and zfs snapshots that keep deleted files alive (it points, you decide), and the 5% ext4 keeps for root on data disks. `status` says how much of the free space is root's.
- `therapist history`: every cleanup so far, what the disk measured, and what came back since ("2.3G  app-cache:Spotify  14 days after you cleaned it, about 168M a day"). it reads the log that was always there, so it remembers from before it existed. cleaning from the tui is measured per item now too.

## 0.10.1

- security: `therapist` no longer runs python files from the directory you're standing in. the launcher of the `.deb` and of `make install` looked there before anywhere else, so a file named `json.py` in `/tmp` or an unpacked archive would run as you, or as root with `sudo therapist`. `PYTHONPATH` is ignored now too. every earlier version is affected; please update. `pipx` installs were not. if you turned on `watch --notify` with 0.10.0, run `therapist watch --notify on` once more to refresh its service.

## 0.10.0

- `watch --notify on`: a desktop notification when a disk gets worse, for the laptop on your lap. an hourly look from a systemd timer that runs as you (no sudo, no network, no root diary needed): almost full, full soon at this rate, out of inodes, or a raid array that lost a disk. it speaks when things get worse, weekly while they stay critical, and not every time a disk wobbles around 95%. `--notify test` sends one now, `--notify off` removes the timer. `clean`'s suggestions are one command away, in the notification itself.

## 0.9.0

- `watch` says what grew, not only how fast: "grew in the last 7 days: /var/lib/docker +6.2G". the daily `--record` now also notes the size of directories over 100 mb, three levels deep, in `dirs.jsonl` next to the diary, readable only by whoever wrote it (so `sudo therapist watch` to see them, with the timer). it needs two pages a day apart. the timer takes longer now: it walks your local disks, at idle priority.
- `status` (and the tui) finds files that were deleted but are still held open, the usual reason `df` and `du` disagree. it names the process, how much it holds and what to restart, and warns from 500 mb on one filesystem. without root it only sees your own processes.
- `reflect` knows the big new tenants: ollama models, the hugging face cache, and conda environments (their package list is saved before they go) with their downloaded archives.
- "don't ask me again": `reflect --ignore 3` (or `i` in the tui) keeps a note from coming back. `reflect --ignored` lists them, `--unignore` brings one back.
- `usage -i` / `--inodes` (or `i` in the tui's usage tab) counts files instead of bytes: for the disk that is out of inodes with plenty of space. the inode warning in `status` points at it.
- fixed: the python package metadata still said 0.4.0, so `pipx list` did too.

## 0.8.0

- the tui gets a seventh tab, `watch`: the diary as a picture. the last 30 days of the filesystem under the cursor, then where it's heading over the next 14, up to the day it's full. no diary yet? it says how to start one.
- the tui's usage tab shows what's inside the biggest directories, on the same scale, so you can see where it went before going in. `usage --json` carries it as `children`.
- the tui's grow tab draws the disk before and after, so you can see what you're agreeing to.
- in the tui, the total of what you picked in `clean` and `reflect` stays on the screen while you scroll. it used to wait at the bottom of the list, where the cursor couldn't reach. the last item's details are reachable now too.
- two new things `reflect` says about your downloads folder. files downloaded more than once ("report (1).pdf" and friends, judged by content, not by name), together once the copies pass 10 mb; the one without a number stays. and files nobody opened or changed for a year, together once they pass 50 mb, sent to the trash rather than deleted: a year is long, but not that long.
- reading files to find duplicates no longer updates their access time. the therapist looking at a file is not you opening it, and it used to make every same-sized download look freshly read.
- `reflect` works under `sudo` too. notes in your home used to refuse, which in a tui opened with `sudo` (the way `clean` wants it) left almost nothing to pick. they now run as you, not as root. and a long list of picked notes no longer pushes the question off the screen.

## 0.7.0

- `reflect` notes are numbered, and `reflect --apply 2 5` runs the ones you pick: each shows its commands and asks first, then says what the disk saw. no numbers: pick from the list. in the tui, `Space` and `a`, like clean. nothing runs by itself, a note whose app is open waits, root notes ask for sudo, home notes refuse to run under it, and nothing outside your home is ever deleted.
- six new things to say: platformio's download cache, a project's `.pio` build output nobody built for a month, build output of cargo, cmake, meson, flutter and gradle, editor extension folders left behind by updates (vs code, vs code server, cursor), old versions of tools that keep all of them (claude code), and android emulators nobody started for 90 days. vs code's c++ intellisense cache and the thumbnail cache join the app caches.
- spare kernels are purged by package name now, not by a glob apt has to interpret.

## 0.6.0

- `clean --apply` says how it went after each target: "✓ rotated old logs: done. estimated ~16.9M, the disk says 15.2M", with where the record is kept, or a red ✖ when a step fails. the second number is free space measured before and after; a total comes at the end, and the log keeps it too. it used to just hand the prompt back and let you wonder.
- `status` gets the tui's trend arrows as a column of its own, and `status --json` carries the whole forecast. without a diary the column stays away.
- `watch --prom FILE` writes metrics for node_exporter's textfile collector: filesystems, growth per day, days until full, raid state. written atomically, no port opened, opt-in through a two-line systemd drop-in (the readme has it). smart stays out, so sleeping disks stay asleep.
- tab completion for zsh and fish too, from the same parser as the bash one. fish shows what each command and option does.

## 0.5.0

- `therapist help`, and `help clean` for one command up close. the help has examples now, and a last word.
- `--lang tr` reaches argparse too: "kullanım:", "seçenekler:", and its error messages, on every python from 3.10 to 3.14.
- a man page, `man therapist`, in english and turkish, and bash completion for commands, options and `clean` targets. both come with the `.deb` and `make install`, generated from the argument parser so they can't drift from `--help`.
- the tui's status tab shows where each filesystem is heading, next to how full it is: `↗ 6 days`, `→`, `↘`. red within a week, yellow within a month.
- `reflect` dates docker images by when they arrived on this machine, not by when someone built them. a 2020 image pulled yesterday is not idle. the hint is now an explicit `docker image rm` with the names, because `docker image prune --filter until=` goes by a different date and quietly removed nothing. one image under two names counts once.
- `make install DESTDIR=…` no longer asks systemd to reload a tree it doesn't run.

## 0.4.0

- `watch`: a daily diary of how full each filesystem is, and the trend read out of it. "full in ~6 days (around 2026-12-12)". exits 1 when something fills up within `--days`, for whoever is watching the watcher. a cleanup starts a new trend instead of ruining the old one.
- a systemd timer for the diary (`partition-therapist-watch.timer`), shipped disabled, sandboxed, once a day. `status` and the tui warn when a filesystem is 30 days from full, and call it critical at 7.
- debian 12 joins too. ci runs it in a container; lint, tests, every command and a mounted `grow` also ran in a debian 12 vm. no snap there, so the snap targets just say so.
- `status` knows about software raid. a mirror in sync, one that is rebuilding, and one that has lost a disk (with the name of the disk) each look different, and a degraded or inactive array is critical: exit 1, for your cron jobs. read from `/proc/mdstat`, so no root needed.
- `health` reads more of what an nvme drive admits to: spare blocks running out is a failure, 80% of rated life is a warning, past 100% is a stronger one, and it says how much has been written to it.
- `reflect` has four new things to say: identical copies of big files (hard links excluded), steam games nobody played for half a year, single log files over 500 mb, and docker images no container has used in 90 days.
- installing got shorter: a `.deb` on every release (`sudo apt install ./partition-therapist_latest_all.deb`, purge leaves nothing behind), `make deb` to build it yourself, and `pipx install git+…` for the parts that need no root. a pushed tag now builds the package and the release page by itself, notes from this file.
- `health` no longer calls a vm's virtio or xen disk "unknown" with an error attached. it says "virtual": there is no smart in there, and the host's disks are the host's problem.

## 0.3.0

- `grow` writes down how things were before it changes them: `sfdisk --dump` of the disk and `vgcfgbackup` of the volume group, into a dated, root-only folder under `/var/lib/partition-therapist/backups/`. if the backup fails, nothing grows. the readme says how to put them back.
- ubuntu 24.04 joins the waiting room. ci runs on 22.04 and 24.04, and every `grow` path ran for real in a throwaway 24.04 vm.
- fixed: on 24.04, `grow` mistook an lvm pv for the ext4 filesystem inside it and proposed `resize2fs` instead of `pvresize`. newer `lsblk` lists a device's children first; it now asks with `-d`.

## 0.2.0

- `reflect`: session notes on what it won't decide for you. big venvs and `node_modules` (and whether they can be rebuilt), app caches (and whether the app is still open), old downloads, the trash, spare kernels, flatpak apps missing their nvidia driver, platformio platforms nothing uses. it shows the command and never runs it. also the sixth tab of the tui.
- four new `clean` targets: `snap-unused` (runtime snaps nothing plugs into, and their bases), `flatpak-unused`, `orphan-headers` (kernel headers outliving their kernel), `dev-caches` (pip, uv, npm, yarn, go, gradle, cargo).
- `dev-caches` lives in your home, so it can be cleaned without sudo. the rest still asks.
- all of this was first done by hand on the author's laptop, which went from 92% to 82% full. now it doesn't have to be.

## 0.1.0

- first session. `status`, `usage`, `health`, `clean`, `grow` and a curses tui that holds all of them.
- `clean` only shows what it would do until you say `--apply`, then asks again for every target.
- `grow` finds the half of the disk the ubuntu 22.04 installer kept from you (lvm) and the space left behind after a cloud resize. it asks you to type the device name (`vg/lv` for lvm) before it touches anything.
- tested for real as root in a throwaway ubuntu 22.04 vm: all three ways of growing, while mounted, checksums intact.
- speaks english and turkish. picks one from `$LANG`, `--lang`, or `L` in the tui.
- `--demo`: a made-up server with made-up problems, for screenshots and for trying it without consequences.
- no dependencies beyond python 3.10. the tests don't need any either.
