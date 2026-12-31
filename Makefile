PREFIX  ?= /usr/local
DESTDIR ?=
CC      ?= cc
CFLAGS  ?= -O2 -ftree-vectorize
ALLCFLAGS = $(CFLAGS) -std=gnu11 -fPIC -fvisibility=hidden -fno-math-errno -Wall -Wextra

LIBDIR   = $(PREFIX)/lib/linhimic
SHAREDIR = $(PREFIX)/share/linhimic
UNITDIR ?= $(PREFIX)/lib/systemd/user

all: build/linhimic.so

build/linhimic.so: src/linhimic.c src/ladspa_abi.h
	@mkdir -p build
	$(CC) $(ALLCFLAGS) $(LDFLAGS) -shared -o $@ src/linhimic.c -lm

check: build/linhimic.so
	python3 tests/test_dsp.py
	python3 tests/test_app.py

install: all
	install -Dm644 build/linhimic.so $(DESTDIR)$(LIBDIR)/linhimic.so
	install -d $(DESTDIR)$(SHAREDIR)/linhimic
	install -m644 app/linhimic/*.py $(DESTDIR)$(SHAREDIR)/linhimic/
	cd app/linhimic && find ui -type f ! -path '*/__pycache__/*' -exec sh -c \
		'for f; do install -Dm644 "$$f" "$(abspath $(DESTDIR)$(SHAREDIR))/linhimic/$$f" || exit 1; done' sh {} +
	install -m644 data/profiles.json data/speakers.json $(DESTDIR)$(SHAREDIR)/
	install -d $(DESTDIR)$(PREFIX)/bin
	sed 's|@PREFIX@|$(PREFIX)|g' app/linhimic.in > $(DESTDIR)$(PREFIX)/bin/linhimic
	chmod 755 $(DESTDIR)$(PREFIX)/bin/linhimic
	install -d $(DESTDIR)$(UNITDIR)
	sed 's|@PREFIX@|$(PREFIX)|g' packaging/linhimic.service.in > $(DESTDIR)$(UNITDIR)/linhimic.service
	chmod 644 $(DESTDIR)$(UNITDIR)/linhimic.service
	install -Dm644 packaging/linhimic.desktop $(DESTDIR)$(PREFIX)/share/applications/linhimic.desktop
	install -Dm644 packaging/linhimic.svg $(DESTDIR)$(PREFIX)/share/icons/hicolor/scalable/apps/linhimic.svg

uninstall:
	rm -rf $(DESTDIR)$(LIBDIR) $(DESTDIR)$(SHAREDIR)
	rm -f $(DESTDIR)$(PREFIX)/bin/linhimic $(DESTDIR)$(UNITDIR)/linhimic.service
	rm -f $(DESTDIR)$(PREFIX)/share/applications/linhimic.desktop
	rm -f $(DESTDIR)$(PREFIX)/share/icons/hicolor/scalable/apps/linhimic.svg

deb:
	sh packaging/build-deb.sh

rpm:
	sh packaging/build-rpm.sh

clean:
	rm -rf build dist

.PHONY: all check install uninstall deb rpm clean
