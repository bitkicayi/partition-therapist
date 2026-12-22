# still pictures for the readme. run from the repo root: make screens
# --demo patient only; nothing real is read or touched.

Output docs/screens.gif

Set Shell "bash"
Set FontSize 15
Set Width 1240
Set Height 1120
Set Padding 18
Set Theme "Catppuccin Mocha"
Set TypingSpeed 0

Hide
Type "export PT_LANG=en PS1='$ ' && alias therapist='python3 -m partition_therapist' && clear"
Enter
Type "clear && therapist --demo status"
Enter
Sleep 1s
Show
Screenshot docs/status.png

Hide
Type "clear && therapist --demo clean -v"
Enter
Sleep 1s
Show
Screenshot docs/clean.png

Hide
Type "clear && therapist --demo grow"
Enter
Sleep 1s
Show
Screenshot docs/grow.png

Hide
Type "clear && therapist --demo reflect"
Enter
Sleep 1s
Show
Screenshot docs/reflect.png

# the tui, in turkish, on the health tab
Hide
Type "clear && therapist --demo --lang tr"
Enter
Sleep 1s
Type "3"
Sleep 1s
Show
Screenshot docs/tui-tr.png
Hide
Type "q"
Sleep 1s

Type "clear && therapist --demo watch"
Enter
Sleep 1s
Show
Screenshot docs/watch.png
Hide
