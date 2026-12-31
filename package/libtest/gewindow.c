//              ---- gewindow.c ----
// this source code (making up part of the graphics test)
// is copyright 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

// gewindow NAME RED,GREEN,BLUE WIDTH HEIGHT: a program with a window, for scripts/session.py. What's happened to it is in
// the window: what's been typed, the mouse, its size and whether it has the keyboard. Its title says it's closing before it
// does, which is once it's been asked twice

#include "stdio.h"
#include "stdlib.h"
#include "string.h"
#include "auth/auth.h"
#include "con/keys.h"
#include "graphics/ge.h"

#define TYPED 16
#define TEXT_AT 8 // (each way)

static draw_colour colour;
static char typed[TYPED + 1], mouse[40];
static bool keyboard = false, full = false;

static void draw(ge_window *w, bool all){
	const draw_font *font = draw_font_for(640); // (always the smallest)
	const int rows = 3 * font->height;
	char size[40];
	snprintf(size, sizeof(size), "%ux%u%s%s", (unsigned)w->picture.width, (unsigned)w->picture.height, keyboard ? " keys" : "",
		full ? " full" : "");
	const char *const text[] = { typed, mouse, size };
	draw_fill(&w->picture, 0, all ? 0 : TEXT_AT, w->picture.width, all ? (int)w->picture.height : rows, colour);
	for(int i = 0; i < 3; i++){
		draw_text(&w->picture, font, TEXT_AT, TEXT_AT + i * font->height, text[i], strlen(text[i]), DRAW_RGB(255, 255, 0), colour);
	}
	ge_changed(w, 0, all ? 0 : TEXT_AT, w->picture.width, all ? (int)w->picture.height : rows);
	ge_show(w);
}

int main(int argc, char **argv){
	int red, green, blue, asked = 0;
	unsigned down = 0;
	ge_event e;
	if(argc != 5 || sscanf(argv[2], "%d,%d,%d", &red, &green, &blue) != 3){
		printf("Usage: gewindow NAME RED,GREEN,BLUE WIDTH HEIGHT\n");
		return 1;
	}
	colour = DRAW_RGB(red, green, blue);
	if(!auth_init_connect() || !ge_open()){
		printf("gewindow: nothing here shows windows\n");
		return 1;
	}
	ge_window *w = ge_window_new(argv[1], atoi(argv[3]), atoi(argv[4]));
	if(w == NULL){
		printf("gewindow: it can't have a window\n");
		return 1;
	}
	ge_limits(w, 100, 80, 0, 0);
	draw(w, true);
	while(ge_wait(&e)){
		const size_t length = strlen(typed);
		bool all = false;
		switch(e.type){
			case GE_KEY:
				if(e.key == KEY_F1 + 10 && e.pressed){ // (F11)
					ge_full(w, !full);
				}else if(e.character == '\b' && length > 0){
					typed[length - 1] = '\0';
				}else if(e.character >= ' ' && length < TYPED){
					typed[length] = e.character;
				}
				break;
			case GE_MOVE: case GE_BUTTON:
				down = (e.type == GE_MOVE) ? down : e.pressed ? (down | 1u << e.button) : (down & ~(1u << e.button));
				snprintf(mouse, sizeof(mouse), "%d,%d %u", e.x, e.y, down);
				break;
			case GE_GONE:
				mouse[0] = '\0';
				break;
			case GE_WHEEL:
				snprintf(mouse, sizeof(mouse), "wheel %d", e.y);
				break;
			case GE_SIZE:
				all = ge_size(w, e.x, e.y);
				full = e.pressed;
				break;
			case GE_KEYBOARD:
				keyboard = e.pressed;
				break;
			case GE_OTHER:
				break;
			case GE_CLOSE:
				if(++asked == 2){
					ge_window_free(w);
					return 0;
				}
				ge_title(w, "really?");
				break;
		}
		draw(w, all);
	}
	return 1;
}
