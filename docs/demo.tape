# the therapy session gif. run from the repo root: make demo
# the patient is --demo: a made-up server, nothing on your machine is read or touched.

Output docs/demo.gif

Set Shell "bash"
Set FontSize 15
Set Width 1240
Set Height 720
Set Padding 18
Set Theme "Catppuccin Mocha"
Set TypingSpeed 55ms

Hide
Type "export PT_LANG=en PS1='$ ' && alias therapist='python3 -m partition_therapist' && clear"
Enter
Show

Type "therapist --demo"
Sleep 400ms
Enter
Sleep 3s

# usage: open /var, then /var/lib, then back up
Type "2"
Sleep 1.5s
Down
Enter
Sleep 1.2s
Down
Enter
Sleep 2s
Backspace
Sleep 1s
Backspace
Sleep 800ms

# health: the hdd is holding on to 8 pending sectors
Type "3"
Sleep 2.5s

# clean: select everything, apply, consent
Type "4"
Sleep 1.5s
Space
Sleep 200ms
Space
Sleep 200ms
Space
Sleep 200ms
Space
Sleep 200ms
Space
Sleep 200ms
Space
Sleep 200ms
Space
Sleep 200ms
Space
Sleep 200ms
Space
Sleep 200ms
Space
Sleep 200ms
Space
Sleep 1.2s
Type "a"
Sleep 2s
Type "y"
Sleep 4s
Enter
Sleep 800ms

# status: 93% -> 76%
Type "1"
Sleep 2.5s

# reflect: what it would rather you decided
Type "6"
Sleep 3.5s

# watch: the month behind it, and the cleanup
Type "7"
Sleep 3.5s

# grow: the other half of the disk
Type "5"
Sleep 2.5s
Enter
Sleep 1.5s
Type "ubuntu-vg/ubuntu-lv"
Sleep 600ms
Enter
Sleep 2.5s
Enter
Sleep 800ms
Type "1"
Sleep 4s

# leave quietly, so the gif ends on the couch and not on a shell prompt
Hide
Type "q"
