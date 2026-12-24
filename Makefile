PREFIX ?= /usr/local
LIB := $(DESTDIR)$(PREFIX)/lib/partition-therapist
BIN := $(DESTDIR)$(PREFIX)/bin
MODULES := $(notdir $(wildcard partition_therapist/*.py))
UNITS := $(DESTDIR)$(PREFIX)/lib/systemd/system
UNIT_FILES := partition-therapist-watch.service partition-therapist-watch.timer
MAN := $(DESTDIR)$(PREFIX)/share/man
COMP := $(DESTDIR)$(PREFIX)/share/bash-completion/completions
ZSH := $(DESTDIR)$(PREFIX)/share/zsh/site-functions
APPS := $(DESTDIR)$(PREFIX)/share/applications
FISH := $(DESTDIR)$(PREFIX)/share/fish/vendor_completions.d
MANS := man8/partition-therapist.8.gz man8/therapist.8.gz tr/man8/partition-therapist.8.gz tr/man8/therapist.8.gz
# -B: sudo make install should not leave root-owned __pycache__ in your clone
GEN := python3 -B packaging/gen_docs.py

.PHONY: install uninstall test lint demo screens deb

# system-wide on purpose: sudo does not look in ~/.local/bin, and the therapist works as root.
install:
	install -d $(LIB)/partition_therapist $(BIN)
	install -m644 partition_therapist/*.py $(LIB)/partition_therapist/
	sed 's|@LIB@|$(PREFIX)/lib/partition-therapist|' packaging/launcher > $(BIN)/partition-therapist
	chmod 755 $(BIN)/partition-therapist
	ln -sf partition-therapist $(BIN)/therapist
	install -d $(UNITS) $(APPS)
	sed 's|@BIN@|$(PREFIX)/bin|' packaging/partition-therapist.desktop > $(APPS)/partition-therapist.desktop
	chmod 644 $(APPS)/partition-therapist.desktop
	for u in $(UNIT_FILES); do sed 's|@BIN@|$(PREFIX)/bin|' packaging/systemd/$$u > $(UNITS)/$$u; chmod 644 $(UNITS)/$$u; done
	@if [ -z "$(DESTDIR)" ] && [ -d /run/systemd/system ]; then systemctl daemon-reload || true; fi
	install -d $(MAN)/man8 $(MAN)/tr/man8 $(COMP)
	$(GEN) man en | gzip -9n > $(MAN)/man8/partition-therapist.8.gz
	$(GEN) man tr | gzip -9n > $(MAN)/tr/man8/partition-therapist.8.gz
	ln -sf partition-therapist.8.gz $(MAN)/man8/therapist.8.gz
	ln -sf partition-therapist.8.gz $(MAN)/tr/man8/therapist.8.gz
	chmod 644 $(MAN)/man8/partition-therapist.8.gz $(MAN)/tr/man8/partition-therapist.8.gz
	$(GEN) completion > $(COMP)/partition-therapist
	chmod 644 $(COMP)/partition-therapist
	ln -sf partition-therapist $(COMP)/therapist
	install -d $(ZSH) $(FISH)
	$(GEN) completion zsh > $(ZSH)/_partition-therapist
	$(GEN) completion fish > $(FISH)/partition-therapist.fish
	chmod 644 $(ZSH)/_partition-therapist $(FISH)/partition-therapist.fish
	ln -sf partition-therapist.fish $(FISH)/therapist.fish
# removes only the files it installed, one by one. no rm -rf on a variable.
uninstall:
	rm -f $(addprefix $(LIB)/partition_therapist/,$(MODULES))
	rm -rf $(LIB)/partition_therapist/__pycache__
	-rmdir $(LIB)/partition_therapist $(LIB)
	rm -f $(BIN)/partition-therapist $(BIN)/therapist
	@# an older install may have no timer at all; that's not an error
	@if [ -z "$(DESTDIR)" ] && [ -d /run/systemd/system ]; then systemctl disable --now partition-therapist-watch.timer >/dev/null 2>&1 || true; fi
	rm -f $(addprefix $(UNITS)/,$(UNIT_FILES))
	rm -f $(addprefix $(MAN)/,$(MANS)) $(COMP)/partition-therapist $(COMP)/therapist
	rm -f $(APPS)/partition-therapist.desktop
	rm -f $(ZSH)/_partition-therapist $(FISH)/partition-therapist.fish $(FISH)/therapist.fish
	@if [ -z "$(DESTDIR)" ] && [ -d /run/systemd/system ]; then systemctl daemon-reload || true; fi
test:
	python3 -m unittest discover -s tests -t . -v

lint:
	python3 -m pyflakes partition_therapist tests packaging docs/crop.py

# needs vhs (https://github.com/charmbracelet/vhs). the patient is fake, the gif is real.
demo:
	vhs docs/demo.tape

screens:
	vhs docs/screens.tape
	python3 docs/crop.py docs/status.png docs/clean.png docs/grow.png docs/reflect.png docs/watch.png

# a .deb for people who'd rather not clone anything. stdlib python, so "all" architectures.
# builds in a fresh temporary tree each time; nothing outside build/ and dist/ is touched.
VERSION := $(shell sed -n 's/^__version__ = "\(.*\)"/\1/p' partition_therapist/__init__.py)

deb:
	python3 packaging/build_deb.py $(VERSION)
