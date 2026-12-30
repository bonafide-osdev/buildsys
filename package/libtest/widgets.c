//              ---- widgets.c ----
// this source code (making up part of the graphics test)
// is copyright 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

// One of everything that libwidget has, for scripts/widgets.py (and to look at). The last line says what was done

#include "stdio.h"
#include "stdlib.h"
#include "auth/auth.h"
#include "graphics/widget.h"

static widget *said, *button;

static void entry_changed(widget *w, void *data){
	char text[80];
	snprintf(text, sizeof(text), "%s '%s'", (const char *)data, widget_entry_text(w));
	widget_label_set(said, text);
}

static void entered(widget *w, void *data){
	(void)data;
	widget_label_set(said, "Entered");
	widget_entry_set(w, "");
}

static void ticked(widget *w, void *data){
	(void)data;
	widget_enable(button, widget_ticked(w));
	widget_label_set(said, widget_ticked(w) ? "The button can be used" : "The button can't be used");
}

static void chosen(widget *w, void *data){
	(void)data;
	widget_label_set(said, widget_list_text(w, widget_list_chosen(w)));
}

static void opened(widget *w, void *data){
	(void)w;
	(void)data;
	widget_label_set(said, "Opened");
}

static void say(widget *w, void *data){
	(void)w;
	widget_label_set(said, data);
}

static void finish(widget *w, void *data){
	(void)data;
	widget_window_free(widget_window_of(w));
}

int main(void){
	static char typed[] = "Typed", pressed[] = "Pressed", first[] = "The first item", second[] = "The second item";
	if(!auth_init_connect() || !widget_open()){
		printf("widgets: nothing here shows windows\n");
		return 1;
	}
	widget *menus = widget_menus(), *names = widget_rows(), *entries = widget_rows(), *form = widget_columns(), *buttons = widget_columns();
	widget_menu_item(widget_menu(menus, "File"), "Close", finish, NULL);
	widget_menu_item(widget_menu_item(widget_menu(menus, "Say"), "First", say, first), "Second", say, second);
	widget_add(names, widget_label("Name:"));
	widget_add(entries, widget_grow(widget_entry("", 20, entry_changed, entered, typed), true, false));
	widget_add(widget_add(form, names), entries);
	widget *list = widget_list(30, 5, chosen, opened, NULL);
	for(int i = 1; list != NULL && i <= 100; i++){
		char text[20];
		snprintf(text, sizeof(text), "Line %d", i);
		widget_list_add(list, text);
	}
	button = widget_button("Press", say, pressed);
	widget_add(widget_add(buttons, widget_tick("Use it", true, ticked, NULL)), widget_space());
	widget_add(buttons, button);
	said = widget_label("Nothing yet");
	widget *box = widget_rows();
	widget_add(widget_add(widget_add(box, menus), form), widget_grow(list, true, true));
	if(widget_window_new("Widgets", widget_add(widget_add(box, buttons), said)) == NULL){
		printf("widgets: it can't have a window\n");
		return 1;
	}
	return widget_run() ? 0 : 1;
}
