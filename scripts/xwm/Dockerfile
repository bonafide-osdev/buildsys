# SPDX-FileCopyrightText: 2026 Scott Parlane
# SPDX-License-Identifier: GPL-3.0-only
#
# For trying the graphics engine with real sessions (scripts/windows.py): the build container, with xw-multiplexer's
# server and a program that has a window (window.c). build.sh --xwm makes it
ARG BASE
FROM ${BASE}

USER root
RUN apt-get update && apt-get install -y --no-install-recommends \
	pkgconf libwayland-dev libwayland-bin wayland-protocols \
	libxkbcommon-dev xkb-data libpixman-1-dev zlib1g-dev libzstd-dev \
	&& rm -rf /var/lib/apt/lists/*

# (the graphics engine's xwm.h is from the same commit)
RUN git clone -q https://github.com/sparlane/xw-multiplexer.git /xwm \
	&& git -C /xwm checkout -q b9607646a0119b9bb022c937b21dfacd8d27525b \
	&& make -C /xwm xw-server && ln -s /xwm/xw-server /usr/local/bin/

COPY window.c /window/
RUN set -e; cd /window; p=/usr/share/wayland-protocols; \
	for x in $p/stable/xdg-shell/xdg-shell.xml $p/unstable/xdg-decoration/xdg-decoration-unstable-v1.xml; do \
		n=$(basename "$x" .xml); \
		wayland-scanner client-header "$x" "$n.h"; wayland-scanner private-code "$x" "$n.c"; \
	done; \
	gcc -std=gnu11 -O2 -Wall -Wextra -Werror -o /usr/local/bin/xwm-window *.c $(pkg-config --cflags --libs wayland-client)
