libcount.a: count.o
	ar rcs $@ $^

count.o: count.c count.h
	gcc -O2 -Wall -c -o $@ $<

install: libcount.a
	mkdir -p $(DESTDIR)/lib $(DESTDIR)/include
	cp libcount.a $(DESTDIR)/lib/
	cp count.h $(DESTDIR)/include/
