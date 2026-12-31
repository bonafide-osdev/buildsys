//              ---- gespeed.c ----
// this source code (making up part of the graphics test)
// is copyright 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

// gespeed WIDTH HEIGHT SECONDS: how many times a second can a window be drawn again, if it's a picture (so no row of it is all
// one colour) ? Every pixel is another colour each time. What it finds is the window's title, and it stays until it's closed

#include "stdio.h"
#include "stdlib.h"
#include "sys/os.h"
#include "auth/auth.h"
#include "graphics/ge.h"

static void draw(ge_window *w, u32 time){
	for(u32 y = 0; y < w->picture.height; y++){
		draw_colour *row = w->picture.pixels + (size_t)y * w->picture.row;
		for(u32 x = 0; x < w->picture.width; x++){
			row[x] = DRAW_RGB((x + time) & 0xFF, (y + time) & 0xFF, (x ^ y) & 0xFF);
		}
	}
	ge_changed(w, 0, 0, w->picture.width, w->picture.height);
	ge_show(w);
}

int main(int argc, char **argv){
	u64 start = 0, now = 0;
	u32 frames = 0;
	char title[64];
	ge_event e;
	if(argc != 4 || !auth_init_connect() || !ge_open()){
		printf("Usage: gespeed WIDTH HEIGHT SECONDS (where there are windows)\n");
		return 1;
	}
	ge_window *w = ge_window_new("gespeed", atoi(argv[1]), atoi(argv[2]));
	if(w == NULL){
		printf("gespeed: it can't have a window\n");
		return 1;
	}
	const u64 length = 100 * (u64)atoi(argv[3]); // (time's in hundredths of a second)
	get_time(&start);
	do{
		draw(w, frames++);
		get_time(&now);
	}while(now - start < length);
	const unsigned tenths = (unsigned)((u64)frames * 1000 / (now - start));
	snprintf(title, sizeof(title), "%u.%u a second", tenths / 10, tenths % 10);
	ge_title(w, title);
	printf("gespeed: %s\n", title);
	while(ge_wait(&e) && e.type != GE_CLOSE){
	}
	return 0;
}
