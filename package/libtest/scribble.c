//              ---- scribble.c ----
// this source code (making up part of the graphics test)
// is copyright 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

// scribble: draw with the mouse. The keys 1 to 6 are colours, the wheel changes how wide the pen is, and space starts again

#include "stdio.h"
#include "stdlib.h"
#include "string.h"
#include "auth/auth.h"
#include "graphics/ge.h"

#define PAPER DRAW_RGB(0xF8, 0xF4, 0xE8)

static const draw_colour colours[] = {
	DRAW_RGB(0x20, 0x20, 0x20), DRAW_RGB(0xC0, 0x30, 0x28), DRAW_RGB(0x28, 0x80, 0x38), DRAW_RGB(0x28, 0x50, 0xB8),
	DRAW_RGB(0xE0, 0x98, 0x10), DRAW_RGB(0x80, 0x38, 0x98),
};

static int distance(int a, int b){
	return (a > b) ? a - b : b - a;
}

// Dots, all the way from the last place that the mouse was
static void draw_line(ge_window *w, int from_x, int from_y, int x, int y, int pen, draw_colour colour){
	const int wide = distance(x, from_x), high = distance(y, from_y), steps = (wide > high) ? wide : high;
	for(int i = 0; i <= steps; i++){
		const int at_x = (steps > 0) ? from_x + (x - from_x) * i / steps : x, at_y = (steps > 0) ? from_y + (y - from_y) * i / steps : y;
		draw_fill(&w->picture, at_x - pen / 2, at_y - pen / 2, pen, pen, colour);
	}
	ge_changed(w, ((x < from_x) ? x : from_x) - pen, ((y < from_y) ? y : from_y) - pen, wide + 2 * pen, high + 2 * pen);
	ge_show(w);
}

static void clear(ge_window *w){
	draw_fill(&w->picture, 0, 0, w->picture.width, w->picture.height, PAPER);
	ge_changed(w, 0, 0, w->picture.width, w->picture.height);
	ge_show(w);
}

int main(void){
	int x = 0, y = 0, pen = 3;
	bool down = false;
	draw_colour colour = colours[0];
	ge_event e;
	if(!auth_init_connect() || !ge_open()){
		printf("scribble: there's nothing here that shows windows (BFOS has to be started in a graphics mode)\n");
		return 1;
	}
	ge_window *w = ge_window_new("Scribble", 480, 320);
	if(w == NULL){
		printf("scribble: it can't have a window\n");
		return 1;
	}
	ge_limits(w, 100, 100, 0, 0);
	clear(w);
	while(ge_wait(&e)){
		if(e.type == GE_CLOSE){
			ge_window_free(w);
			return 0;
		}else if(e.type == GE_KEY && e.character == ' '){
			clear(w);
		}else if(e.type == GE_KEY && e.character >= '1' && e.character <= '6'){
			colour = colours[e.character - '1'];
		}else if(e.type == GE_WHEEL){
			pen += (e.y < 0) ? 2 : -2;
			pen = (pen < 1) ? 1 : (pen > 41) ? 41 : pen;
		}else if((e.type == GE_BUTTON && e.button == 0) || (e.type == GE_MOVE && down)){
			if(e.type == GE_BUTTON){
				down = e.pressed;
			}
			if(e.type == GE_MOVE || down){
				draw_line(w, (e.type == GE_MOVE) ? x : e.x, (e.type == GE_MOVE) ? y : e.y, e.x, e.y, pen, colour);
			}
		}else if(e.type == GE_SIZE){ // (what's there stays, as far as there's room)
			const draw_picture old = w->picture;
			draw_colour *pixels = malloc((size_t)old.width * old.height * sizeof(*pixels));
			if(pixels != NULL){
				memcpy(pixels, old.pixels, (size_t)old.width * old.height * sizeof(*pixels));
				if(ge_size(w, e.x, e.y)){
					const draw_picture copy = { pixels, old.width, old.height, old.width };
					draw_fill(&w->picture, 0, 0, w->picture.width, w->picture.height, PAPER);
					draw_copy(&w->picture, 0, 0, &copy, 0, 0, old.width, old.height);
					ge_changed(w, 0, 0, w->picture.width, w->picture.height);
					ge_show(w);
				}
				free(pixels);
			}
		}
		if(e.type == GE_MOVE || e.type == GE_BUTTON){
			x = e.x;
			y = e.y;
		}
	}
	return 1;
}
