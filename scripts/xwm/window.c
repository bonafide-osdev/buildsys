// SPDX-FileCopyrightText: 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

// window.c NAME RED,GREEN,BLUE WIDTH HEIGHT [own]: a program with a window, for scripts/windows.py. (It's for Linux.) It
// says what happens to it, and its pixels say where they are: see colour_at. own: it draws its own edges, so it asks to be
// moved when its top 16 rows are pressed, and for another size when its bottom right corner is.
// Its keys are m (a menu), c (change some of it), k (keep it: it won't close the next time that it's asked to) and q

#define _GNU_SOURCE
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>
#include <wayland-client.h>

#include "xdg-decoration-unstable-v1.h"
#include "xdg-shell.h"

#define UNUSED __attribute__((unused))
#define KEY_Q 16
#define KEY_K 37
#define KEY_C 46
#define KEY_M 50
#define BUTTON_LEFT 0x110
#define MENU_WIDTH 80
#define MENU_HEIGHT 60

static struct wl_compositor *compositor;
static struct wl_shm *shm;
static struct wl_seat *seat;
static struct xdg_wm_base *base;
static struct zxdg_decoration_manager_v1 *decorations;

static const char *name;
static uint32_t colour;
static int width, height, new_width, new_height;
static bool own, changed, keep, running = true;
static struct wl_surface *surface, *menu, *in;
static struct xdg_surface *shell, *menu_shell;
static struct xdg_toplevel *window;
static struct xdg_popup *popup;
static int at_x, at_y;

// (scripts/windows.py works out the same)
static uint32_t colour_at(int x, int y)
{
	if (changed && x >= 40 && x < 72 && y >= 40 && y < 56)
		return 0xFFFFC000;
	return 0xFF000000 | (colour ^ (uint32_t)(((x & 15) << 16) | ((y & 15) << 8)));
}

static void buffer_done(void *data UNUSED, struct wl_buffer *b)
{
	wl_buffer_destroy(b);
}
static const struct wl_buffer_listener buffer_listener = { buffer_done };

static void draw(struct wl_surface *on, int w, int h, int x, int y, int part_width, int part_height)
{
	const size_t size = (size_t)w * h * 4;
	const int fd = memfd_create("window", MFD_CLOEXEC);
	uint32_t *pixels;
	if (fd < 0 || ftruncate(fd, size) < 0)
		exit(1);
	pixels = mmap(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
	if (pixels == MAP_FAILED)
		exit(1);
	for (int j = 0; j < h; j++)
		for (int i = 0; i < w; i++) // (half of a menu can be seen through)
			pixels[j * w + i] = (on == menu) ? ((i < w / 2) ? 0xFF102030 : 0x80402000) : colour_at(i, j);
	munmap(pixels, size);
	struct wl_shm_pool *pool = wl_shm_create_pool(shm, fd, size);
	struct wl_buffer *b = wl_shm_pool_create_buffer(pool, 0, w, h, w * 4, WL_SHM_FORMAT_ARGB8888);
	wl_buffer_add_listener(b, &buffer_listener, NULL);
	wl_shm_pool_destroy(pool);
	close(fd);
	wl_surface_attach(on, b, 0, 0);
	wl_surface_damage_buffer(on, x, y, part_width, part_height);
	wl_surface_commit(on);
}

static void popup_configure(void *data UNUSED, struct xdg_popup *p UNUSED, int32_t x, int32_t y, int32_t w UNUSED, int32_t h UNUSED)
{
	printf("%s: its menu is at %d, %d\n", name, x, y);
}
static void close_menu(void)
{
	if (menu != NULL) {
		xdg_popup_destroy(popup);
		xdg_surface_destroy(menu_shell);
		wl_surface_destroy(menu);
		if (in == menu)
			in = NULL;
		menu = NULL;
		printf("%s: its menu is closed\n", name);
	}
}
static void popup_done(void *data UNUSED, struct xdg_popup *p UNUSED)
{
	close_menu();
}
static void popup_moved(void *data UNUSED, struct xdg_popup *p UNUSED, uint32_t token UNUSED)
{
}
static const struct xdg_popup_listener popup_listener = { popup_configure, popup_done, popup_moved };

static void configure(void *data UNUSED, struct xdg_surface *s, uint32_t serial)
{
	xdg_surface_ack_configure(s, serial);
	if (s == menu_shell && menu != NULL) {
		draw(menu, MENU_WIDTH, MENU_HEIGHT, 0, 0, MENU_WIDTH, MENU_HEIGHT);
		return;
	}
	if (new_width > 0 && new_height > 0) {
		width = new_width;
		height = new_height;
	}
	draw(surface, width, height, 0, 0, width, height);
}
static const struct xdg_surface_listener shell_listener = { configure };

static void open_menu(uint32_t serial)
{
	struct xdg_positioner *where = xdg_wm_base_create_positioner(base);
	xdg_positioner_set_size(where, MENU_WIDTH, MENU_HEIGHT);
	xdg_positioner_set_anchor_rect(where, 30, 50, 1, 1);
	xdg_positioner_set_anchor(where, XDG_POSITIONER_ANCHOR_TOP_LEFT);
	xdg_positioner_set_gravity(where, XDG_POSITIONER_GRAVITY_BOTTOM_RIGHT);
	menu = wl_compositor_create_surface(compositor);
	menu_shell = xdg_wm_base_get_xdg_surface(base, menu);
	xdg_surface_add_listener(menu_shell, &shell_listener, NULL);
	popup = xdg_surface_get_popup(menu_shell, shell, where);
	xdg_popup_add_listener(popup, &popup_listener, NULL);
	xdg_popup_grab(popup, seat, serial);
	xdg_positioner_destroy(where);
	wl_surface_commit(menu);
}

static void window_configure(void *data UNUSED, struct xdg_toplevel *t UNUSED, int32_t w, int32_t h, struct wl_array *states)
{
	uint32_t *state;
	printf("%s: size %d %d", name, w, h);
	wl_array_for_each(state, states)
		printf(" %s", (*state == XDG_TOPLEVEL_STATE_ACTIVATED) ? "active" : (*state == XDG_TOPLEVEL_STATE_RESIZING) ? "resizing" :
			(*state == XDG_TOPLEVEL_STATE_MAXIMIZED) ? "maximised" : "?");
	printf(".\n");
	new_width = w;
	new_height = h;
}
static void window_close(void *data UNUSED, struct xdg_toplevel *t UNUSED)
{
	printf("%s: asked to close%s.\n", name, keep ? ", but it's staying" : "");
	running = keep;
	keep = false;
}
static void window_bounds(void *data UNUSED, struct xdg_toplevel *t UNUSED, int32_t w UNUSED, int32_t h UNUSED)
{
}
static void window_can(void *data UNUSED, struct xdg_toplevel *t UNUSED, struct wl_array *a UNUSED)
{
}
static const struct xdg_toplevel_listener window_listener = { window_configure, window_close, window_bounds, window_can };

static void ping(void *data UNUSED, struct xdg_wm_base *b, uint32_t serial)
{
	xdg_wm_base_pong(b, serial);
}
static const struct xdg_wm_base_listener base_listener = { ping };

// ---- The keyboard ----
static void keymap(void *data UNUSED, struct wl_keyboard *k UNUSED, uint32_t format UNUSED, int32_t fd, uint32_t size UNUSED)
{
	close(fd);
}
static void key_enter(void *data UNUSED, struct wl_keyboard *k UNUSED, uint32_t serial UNUSED, struct wl_surface *s UNUSED, struct wl_array *keys UNUSED)
{
	printf("%s: has the keyboard\n", name);
}
static void key_leave(void *data UNUSED, struct wl_keyboard *k UNUSED, uint32_t serial UNUSED, struct wl_surface *s UNUSED)
{
	printf("%s: hasn't the keyboard\n", name);
}
static void key(void *data UNUSED, struct wl_keyboard *k UNUSED, uint32_t serial, uint32_t time UNUSED, uint32_t which, uint32_t pressed)
{
	printf("%s: key %u %s\n", name, which, pressed ? "pressed" : "released");
	if (!pressed)
		return;
	if (which == KEY_Q)
		running = false;
	if (which == KEY_K)
		keep = true;
	if (which == KEY_M && menu == NULL)
		open_menu(serial);
	else if (which == KEY_M)
		close_menu();
	if (which == KEY_C) {
		changed = !changed;
		draw(surface, width, height, 40, 40, 32, 16);
	}
}
static void modifiers(void *data UNUSED, struct wl_keyboard *k UNUSED, uint32_t serial UNUSED, uint32_t held, uint32_t latched UNUSED, uint32_t locked, uint32_t group UNUSED)
{
	printf("%s: modifiers %u %u.\n", name, held, locked);
}
static void repeat(void *data UNUSED, struct wl_keyboard *k UNUSED, int32_t rate UNUSED, int32_t delay UNUSED)
{
}
static const struct wl_keyboard_listener keyboard_listener = { keymap, key_enter, key_leave, key, modifiers, repeat };

// ---- The mouse ----
static const char *what(void)
{
	return (in != NULL && in == menu) ? " in its menu" : "";
}
static void enter(void *data UNUSED, struct wl_pointer *p UNUSED, uint32_t serial UNUSED, struct wl_surface *s, wl_fixed_t x, wl_fixed_t y)
{
	in = s;
	at_x = wl_fixed_to_int(x);
	at_y = wl_fixed_to_int(y);
	printf("%s: pointer enters at %d, %d%s.\n", name, at_x, at_y, what());
}
static void leave(void *data UNUSED, struct wl_pointer *p UNUSED, uint32_t serial UNUSED, struct wl_surface *s UNUSED)
{
	printf("%s: pointer leaves%s.\n", name, what());
	in = NULL;
}
static void motion(void *data UNUSED, struct wl_pointer *p UNUSED, uint32_t time UNUSED, wl_fixed_t x, wl_fixed_t y)
{
	at_x = wl_fixed_to_int(x);
	at_y = wl_fixed_to_int(y);
	printf("%s: pointer at %d, %d%s.\n", name, at_x, at_y, what());
}
static void button(void *data UNUSED, struct wl_pointer *p UNUSED, uint32_t serial, uint32_t time UNUSED, uint32_t which, uint32_t pressed)
{
	printf("%s: button %u %s at %d, %d%s.\n", name, which, pressed ? "pressed" : "released", at_x, at_y, what());
	if (!own || !pressed || which != BUTTON_LEFT || in != surface)
		return;
	if (at_y < 16)
		xdg_toplevel_move(window, seat, serial);
	else if (at_x >= width - 16 && at_y >= height - 16)
		xdg_toplevel_resize(window, seat, serial, XDG_TOPLEVEL_RESIZE_EDGE_BOTTOM_RIGHT);
}
static void axis(void *data UNUSED, struct wl_pointer *p UNUSED, uint32_t time UNUSED, uint32_t which, wl_fixed_t value)
{
	printf("%s: wheel %u by %d.\n", name, which, wl_fixed_to_int(value));
}
static const struct wl_pointer_listener pointer_listener = { .enter = enter, .leave = leave, .motion = motion, .button = button, .axis = axis };

static void global(void *data UNUSED, struct wl_registry *r, uint32_t id, const char *interface, uint32_t version UNUSED)
{
	if (strcmp(interface, wl_compositor_interface.name) == 0)
		compositor = wl_registry_bind(r, id, &wl_compositor_interface, 4);
	else if (strcmp(interface, wl_shm_interface.name) == 0)
		shm = wl_registry_bind(r, id, &wl_shm_interface, 1);
	else if (strcmp(interface, wl_seat_interface.name) == 0)
		seat = wl_registry_bind(r, id, &wl_seat_interface, 4);
	else if (strcmp(interface, xdg_wm_base_interface.name) == 0)
		base = wl_registry_bind(r, id, &xdg_wm_base_interface, 1);
	else if (strcmp(interface, zxdg_decoration_manager_v1_interface.name) == 0)
		decorations = wl_registry_bind(r, id, &zxdg_decoration_manager_v1_interface, 1);
}
static void global_gone(void *data UNUSED, struct wl_registry *r UNUSED, uint32_t id UNUSED)
{
}
static const struct wl_registry_listener registry_listener = { global, global_gone };

int main(int argc, char **argv)
{
	int red, green, blue;
	struct wl_display *display = wl_display_connect(NULL);
	if (argc < 5 || sscanf(argv[2], "%d,%d,%d", &red, &green, &blue) != 3 || display == NULL) {
		fprintf(stderr, "window: it needs its name, colour and size, and a session\n");
		return 1;
	}
	setvbuf(stdout, NULL, _IOLBF, 0);
	name = argv[1];
	colour = (uint32_t)(red << 16 | green << 8 | blue);
	width = atoi(argv[3]);
	height = atoi(argv[4]);
	own = argc > 5;
	wl_registry_add_listener(wl_display_get_registry(display), &registry_listener, NULL);
	wl_display_roundtrip(display);
	if (compositor == NULL || shm == NULL || seat == NULL || base == NULL || decorations == NULL) {
		fprintf(stderr, "window: the session hasn't got everything\n");
		return 1;
	}
	wl_keyboard_add_listener(wl_seat_get_keyboard(seat), &keyboard_listener, NULL);
	wl_pointer_add_listener(wl_seat_get_pointer(seat), &pointer_listener, NULL);
	xdg_wm_base_add_listener(base, &base_listener, NULL);
	surface = wl_compositor_create_surface(compositor);
	shell = xdg_wm_base_get_xdg_surface(base, surface);
	xdg_surface_add_listener(shell, &shell_listener, NULL);
	window = xdg_surface_get_toplevel(shell);
	xdg_toplevel_add_listener(window, &window_listener, NULL);
	xdg_toplevel_set_title(window, name);
	if (!own)
		zxdg_toplevel_decoration_v1_set_mode(zxdg_decoration_manager_v1_get_toplevel_decoration(decorations, window),
			ZXDG_TOPLEVEL_DECORATION_V1_MODE_SERVER_SIDE);
	wl_surface_commit(surface);
	while (running && wl_display_dispatch(display) != -1)
		;
	printf("%s: ends\n", name);
	wl_display_disconnect(display);
	return 0;
}
