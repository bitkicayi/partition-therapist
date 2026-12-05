# changelog

the patient's file. strictly confidential, except it's on github.

## 0.1.0 (unreleased)

- first session. `status`, `usage`, `health`, `clean`, `grow` and a curses tui that holds all of them.
- `clean` only shows what it would do until you say `--apply`, then asks again for every target.
- `grow` finds the half of the disk the ubuntu 22.04 installer kept from you (lvm) and the space left behind after a cloud resize. it asks you to type the device name (`vg/lv` for lvm) before it touches anything.
- tested for real as root in a throwaway ubuntu 22.04 vm: all three ways of growing, while mounted, checksums intact.
- speaks english and turkish. picks one from `$LANG`, `--lang`, or `L` in the tui.
- `--demo`: a made-up server with made-up problems, for screenshots and for trying it without consequences.
- no dependencies beyond python 3.10. the tests don't need any either.
