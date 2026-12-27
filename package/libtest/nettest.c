//              ---- nettest.c ----
// this source code (making up part of the network test)
// is copyright 2008 ScottNZ LTD, ALL RIGHTS RESERVED
// this code is covered by the BGL (BFOS Global License)

// Try the standard socket calls, with ourselves and with the servers that scripts/sockets.py has on the
// computer that qemu's on

#include "errno.h"
#include "fcntl.h"
#include "netdb.h"
#include "poll.h"
#include "pthread.h"
#include "stdio.h"
#include "stdlib.h"
#include "string.h"
#include "unistd.h"
#include "arpa/inet.h"
#include "netinet/in.h"
#include "sys/select.h"
#include "sys/socket.h"
#include "sys/time.h"
#include "sys/os.h"
#include "extra/diag.h"
#include "auth/auth.h"

#define THEM 0x0A000202 // 10.0.2.2
#define ECHO_PORT 7001 // sends back all that it's sent
#define RESET_PORT 7002 // gives up on everyone
#define HOLD_PORT 7003 // waits for us to finish, and says so
#define NOBODY_PORT 7004
#define UDP_PORT 7005 // answers "heard " and the same
#define POLL_PORT 7007 // (this and the next are ours)

#define LOTS (1024 * 1024)

static int wrong = 0;

#define CHECK(X) do { \
		if(!(X)){ \
			wrong++; \
			printf("NETTEST: WRONG: line %d: %s (errno is %d)\n", __LINE__, #X, errno); \
		} \
	} while(0)

static struct sockaddr_in address(u32 ip, u16 port){
	return (struct sockaddr_in){ .sin_family = AF_INET, .sin_port = htons(port), .sin_addr.s_addr = htonl(ip) };
}

static int connect_to(int s, u32 ip, u16 port){
	const struct sockaddr_in a = address(ip, port);
	return connect(s, (const struct sockaddr *)&a, sizeof(a));
}

static u8 pattern(size_t at){
	return at * 7 + (at >> 8) * 13 + (at >> 16);
}

static u64 time_now(void){
	u64 t;
	get_time(&t);
	return t;
}

// ---- lots of data, both ways at once

struct lots {
	int s;
	size_t count;
};

static void *send_lots(void *arg){
	const struct lots *l = arg;
	static u8 data[20000];
	size_t at = 0;
	while(at < l->count){
		const size_t part = (l->count - at < sizeof(data)) ? l->count - at : sizeof(data);
		for(size_t i = 0; i < part; i++){
			data[i] = pattern(at + i);
		}
		const ssize_t sent = send(l->s, data, part, 0);
		if(sent <= 0){
			CHECK(sent > 0);
			break;
		}
		at += sent;
	}
	CHECK(shutdown(l->s, SHUT_WR) == 0);
	return NULL;
}

// Returns how much came, until the end of it
static size_t receive_lots(int s){
	static u8 data[30000];
	size_t at = 0, bad = 0;
	ssize_t got;
	while((got = recv(s, data, sizeof(data), 0)) > 0){
		for(ssize_t i = 0; i < got; i++){
			bad += (data[i] != pattern(at + i));
		}
		at += got;
	}
	CHECK(got == 0);
	CHECK(bad == 0);
	return at;
}

static void lots_with_them(void){
	struct lots l = { socket(AF_INET, SOCK_STREAM, 0), LOTS };
	pthread_t sender;
	CHECK(connect_to(l.s, THEM, ECHO_PORT) == 0);
	const u64 start = time_now();
	CHECK(pthread_create(&sender, NULL, send_lots, &l) == 0);
	CHECK(receive_lots(l.s) == LOTS);
	pthread_join(sender, NULL);
	printf("NETTEST: %d KB there and back took %d ms\n", LOTS / 1024, (int)(time_now() - start) * 10);
	CHECK(close(l.s) == 0);
}

// ---- with ourselves

static void *echo(void *arg){
	const int listener = *(int *)arg;
	struct sockaddr_in from;
	socklen_t length = sizeof(from);
	static char data[10000];
	const int s = accept(listener, (struct sockaddr *)&from, &length);
	CHECK(s >= 0 && from.sin_addr.s_addr == htonl(INADDR_LOOPBACK));
	ssize_t got;
	while((got = read(s, data, sizeof(data))) > 0){
		for(ssize_t done = 0; done < got;){
			const ssize_t sent = write(s, data + done, got - done);
			if(sent <= 0){
				CHECK(sent > 0);
				close(s);
				return NULL;
			}
			done += sent;
		}
	}
	CHECK(got == 0);
	CHECK(close(s) == 0);
	return NULL;
}

static int listener_on(u16 *port){
	const int l = socket(AF_INET, SOCK_STREAM, 0);
	struct sockaddr_in a = address(INADDR_ANY, *port);
	socklen_t length = sizeof(a);
	CHECK(bind(l, (const struct sockaddr *)&a, sizeof(a)) == 0);
	CHECK(listen(l, 60) == 0);
	CHECK(getsockname(l, (struct sockaddr *)&a, &length) == 0);
	*port = ntohs(a.sin_port);
	CHECK(*port != 0);
	return l;
}

static void with_ourselves(void){
	u16 port = 0;
	int l = listener_on(&port);
	struct lots with = { socket(AF_INET, SOCK_STREAM, 0), 300000 };
	pthread_t server, sender;
	CHECK(pthread_create(&server, NULL, echo, &l) == 0);
	CHECK(connect_to(with.s, INADDR_LOOPBACK, port) == 0);
	CHECK(pthread_create(&sender, NULL, send_lots, &with) == 0);
	CHECK(receive_lots(with.s) == with.count);
	pthread_join(sender, NULL);
	pthread_join(server, NULL);
	CHECK(close(with.s) == 0);

	// Nobody else can have the port, until it's closed
	const int other = socket(AF_INET, SOCK_STREAM, 0);
	const struct sockaddr_in a = address(INADDR_ANY, port);
	CHECK(bind(other, (const struct sockaddr *)&a, sizeof(a)) == 0);
	CHECK(listen(other, 1) == -1 && errno == EADDRINUSE);
	CHECK(close(l) == 0);
	CHECK(listen(other, 1) == 0);
	CHECK(close(other) == 0);
}

#define MANY 25

static void many_at_once(void){
	u16 port = 0;
	const int l = listener_on(&port);
	int s[MANY], theirs[MANY];
	for(int i = 0; i < MANY; i++){
		s[i] = socket(AF_INET, SOCK_STREAM, 0);
		CHECK(connect_to(s[i], INADDR_LOOPBACK, port) == 0);
		CHECK(send(s[i], &i, sizeof(i), 0) == sizeof(i));
	}
	for(int i = 0; i < MANY; i++){
		int n = -1;
		theirs[i] = accept(l, NULL, NULL);
		CHECK(theirs[i] >= 0);
		CHECK(recv(theirs[i], &n, sizeof(n), MSG_WAITALL) == sizeof(n) && n == i);
	}
	for(int i = 0; i < MANY; i++){
		CHECK(close(s[i]) == 0);
		char c;
		CHECK(recv(theirs[i], &c, 1, 0) == 0);
		CHECK(close(theirs[i]) == 0);
	}
	CHECK(close(l) == 0);
}

// ---- not waiting, or not for long

static void waiting(void){
	u16 port = 0;
	const int l = listener_on(&port), s = socket(AF_INET, SOCK_STREAM, 0);
	int error = -1;
	socklen_t length = sizeof(error);
	char c = 'x';
	CHECK(fcntl(l, F_SETFL, O_NONBLOCK) == 0);
	CHECK(accept(l, NULL, NULL) == -1 && errno == EAGAIN);
	CHECK(fcntl(s, F_SETFL, O_NONBLOCK) == 0 && (fcntl(s, F_GETFL) & O_NONBLOCK));
	CHECK(connect_to(s, INADDR_LOOPBACK, port) == 0 || errno == EINPROGRESS);
	struct pollfd p[2] = { { .fd = s, .events = POLLOUT }, { .fd = l, .events = POLLIN } };
	CHECK(poll(&p[0], 1, 5000) == 1 && p[0].revents == POLLOUT);
	CHECK(getsockopt(s, SOL_SOCKET, SO_ERROR, &error, &length) == 0 && error == 0);
	CHECK(poll(&p[1], 1, 5000) == 1 && p[1].revents == POLLIN);
	const int theirs = accept(l, NULL, NULL);
	CHECK(theirs >= 0);
	CHECK(recv(s, &c, 1, 0) == -1 && errno == EAGAIN);

	const struct timeval time = { .tv_sec = 0, .tv_usec = 500000 };
	CHECK(setsockopt(theirs, SOL_SOCKET, SO_RCVTIMEO, &time, sizeof(time)) == 0);
	u64 start = time_now();
	CHECK(recv(theirs, &c, 1, 0) == -1 && errno == EAGAIN);
	CHECK(time_now() - start >= 45 && time_now() - start < 200);

	fd_set set;
	struct timeval short_time = { .tv_sec = 0, .tv_usec = 200000 };
	FD_ZERO(&set);
	FD_SET(theirs, &set);
	CHECK(select(theirs + 1, &set, NULL, NULL, &short_time) == 0);
	CHECK(send(s, "yz", 2, 0) == 2);
	FD_SET(theirs, &set);
	CHECK(select(theirs + 1, &set, NULL, NULL, NULL) == 1 && FD_ISSET(theirs, &set));
	CHECK(recv(theirs, &c, 1, 0) == 1 && c == 'y');

	// There's only so much room, if nobody reads it
	static char data[10000];
	size_t total = 0;
	ssize_t sent;
	for(int quiet = 0; quiet < 5;){
		sent = send(s, data, sizeof(data), 0);
		if(sent < 0){
			CHECK(errno == EAGAIN);
			quiet++;
			thread_sleep(10);
		}else{
			total += sent;
		}
	}
	CHECK(total > 40000 && total < 100000);
	CHECK(close(s) == 0); // (what's left still gets there)
	size_t got = 0;
	ssize_t more;
	while((more = recv(theirs, data, sizeof(data), 0)) > 0){
		got += more;
	}
	CHECK(more == 0 && got == total + 1);
	CHECK(close(theirs) == 0);
	CHECK(close(l) == 0);
}

// ---- what goes wrong

static void what_goes_wrong(void){
	char c;
	int s = socket(AF_INET, SOCK_STREAM, 0);
	CHECK(send(s, "x", 1, 0) == -1 && errno == ENOTCONN);
	CHECK(connect_to(s, THEM, NOBODY_PORT) == -1 && errno == ECONNREFUSED);
	CHECK(connect_to(s, INADDR_LOOPBACK, NOBODY_PORT) == -1 && errno == ECONNREFUSED);
	CHECK(connect_to(s, THEM, RESET_PORT) == 0); // (it can be tried again)
	CHECK(recv(s, &c, 1, 0) == -1 && errno == ECONNRESET);
	CHECK(send(s, "x", 1, 0) == -1);
	CHECK(close(s) == 0);
	CHECK(close(s) == -1 && errno == EBADF);
	CHECK(send(s, "x", 1, 0) == -1 && errno == EBADF);
	CHECK(socket(AF_INET + 1, SOCK_STREAM, 0) == -1 && errno == EAFNOSUPPORT);
}

// ---- the rest

static void udp(void){
	const int s = socket(AF_INET, SOCK_DGRAM, 0);
	const struct sockaddr_in to = address(THEM, UDP_PORT);
	const struct timeval time = { .tv_sec = 5, .tv_usec = 0 };
	struct sockaddr_in from;
	socklen_t length = sizeof(from);
	char data[50];
	CHECK(setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &time, sizeof(time)) == 0);
	CHECK(sendto(s, "hello", 5, 0, (const struct sockaddr *)&to, sizeof(to)) == 5);
	CHECK(recvfrom(s, data, sizeof(data), 0, (struct sockaddr *)&from, &length) == 11 && memcmp(data, "heard hello", 11) == 0);
	CHECK(from.sin_addr.s_addr == htonl(THEM) && from.sin_port == htons(UDP_PORT));

	// One that needs several packets
	static char big[8000], back[sizeof(big) + 100];
	for(size_t i = 0; i < sizeof(big); i++){
		big[i] = pattern(i);
	}
	CHECK(sendto(s, big, sizeof(big), 0, (const struct sockaddr *)&to, sizeof(to)) == sizeof(big));
	CHECK(recv(s, back, sizeof(back), 0) == sizeof(big) + 6 && memcmp(back + 6, big, sizeof(big)) == 0);

	// and one to nobody
	CHECK(connect_to(s, INADDR_LOOPBACK, NOBODY_PORT) == 0);
	CHECK(send(s, "x", 1, 0) == 1);
	CHECK(recv(s, back, sizeof(back), 0) == -1 && errno == ECONNREFUSED);
	CHECK(close(s) == 0);
}

static void poll_pipe(void){
	int ends[2];
	char c;
	CHECK(pipe(ends) == 0);
	struct pollfd p = { .fd = ends[0], .events = POLLIN }, w = { .fd = ends[1], .events = POLLOUT };
	CHECK(poll(&p, 1, 50) == 0 && p.revents == 0);
	CHECK(poll(&w, 1, 0) == 1 && w.revents == POLLOUT);
	CHECK(write(ends[1], "a", 1) == 1 && poll(&p, 1, 0) == 1 && p.revents == POLLIN);
	CHECK(read(ends[0], &c, 1) == 1 && c == 'a' && poll(&p, 1, 0) == 0);
	CHECK(close(ends[1]) == 0 && poll(&p, 1, 0) == 1 && p.revents == POLLHUP);
	CHECK(close(ends[0]) == 0);
}

static void poll_udp(void){
	const int s = socket(AF_INET, SOCK_DGRAM, 0), other = socket(AF_INET, SOCK_DGRAM, 0);
	struct sockaddr_in ours = address(INADDR_LOOPBACK, POLL_PORT);
	struct sockaddr_in others = address(INADDR_LOOPBACK, POLL_PORT + 1);
	struct pollfd p = { .fd = s, .events = POLLIN };
	char data[10];
	CHECK(bind(s, (const struct sockaddr *)&ours, sizeof(ours)) == 0);
	CHECK(bind(other, (const struct sockaddr *)&others, sizeof(others)) == 0);
	CHECK(poll(&p, 1, 50) == 0 && p.revents == 0);
	CHECK(sendto(other, "one", 3, 0, (const struct sockaddr *)&ours, sizeof(ours)) == 3);
	CHECK(poll(&p, 1, 5000) == 1 && p.revents == POLLIN);
	CHECK(poll(&p, 1, 0) == 1 && p.revents == POLLIN); // (that didn't take it)
	CHECK(recv(s, data, sizeof(data), 0) == 3 && memcmp(data, "one", 3) == 0);
	CHECK(poll(&p, 1, 0) == 0);

	// with another that never has any
	fd_set read;
	struct timeval time = { .tv_sec = 5, .tv_usec = 0 };
	FD_ZERO(&read);
	FD_SET(s, &read);
	FD_SET(other, &read);
	CHECK(sendto(other, "two", 3, 0, (const struct sockaddr *)&ours, sizeof(ours)) == 3);
	CHECK(select((s > other ? s : other) + 1, &read, NULL, NULL, &time) == 1 && FD_ISSET(s, &read) && !FD_ISSET(other, &read));
	CHECK(recv(s, data, sizeof(data), 0) == 3);

	// Once it's connected, what's from anyone else isn't for it
	CHECK(connect_to(s, INADDR_LOOPBACK, NOBODY_PORT) == 0);
	CHECK(sendto(other, "three", 5, 0, (const struct sockaddr *)&ours, sizeof(ours)) == 5);
	CHECK(poll(&p, 1, 50) == 0);
	CHECK(send(s, "x", 1, 0) == 1);
	CHECK(poll(&p, 1, 5000) == 1 && p.revents == (POLLIN | POLLERR));
	CHECK(recv(s, data, sizeof(data), 0) == -1 && errno == ECONNREFUSED);
	CHECK(poll(&p, 1, 0) == 0);
	CHECK(close(s) == 0);
	CHECK(close(other) == 0);
}

static void names(void){
	const struct addrinfo hints = { .ai_family = AF_INET, .ai_socktype = SOCK_STREAM };
	struct addrinfo *a = NULL;
	char text[INET_ADDRSTRLEN];
	CHECK(getaddrinfo("localhost", "http", &hints, &a) == 0 && a != NULL);
	if(a != NULL){
		const struct sockaddr_in *in = (const struct sockaddr_in *)a->ai_addr;
		CHECK(in->sin_port == htons(80));
		CHECK(inet_ntop(AF_INET, &in->sin_addr, text, sizeof(text)) != NULL && strcmp(text, "127.0.0.1") == 0);
		freeaddrinfo(a);
	}
	const struct hostent *h = gethostbyname("10.0.2.2");
	CHECK(h != NULL && *(in_addr_t *)h->h_addr == htonl(THEM));
	CHECK(inet_addr("1.2.3") == INADDR_NONE);
	CHECK(gethostbyname("not..a.name") == NULL);
}

int main(void){
	set_description("NETTEST");
	if(!auth_init_connect()){
		printf("NETTEST: WRONG: there's no auth\n");
		return 1;
	}
	static const struct {
		const char *name;
		void (*test)(void);
	} tests[] = {
		{ "poll with a pipe", poll_pipe },
		{ "names", names }, { "udp", udp }, { "poll with udp", poll_udp }, { "with ourselves", with_ourselves },
		{ "many at once", many_at_once }, { "waiting", waiting }, { "what goes wrong", what_goes_wrong }, { "lots", lots_with_them },
	};
	for(size_t i = 0; i < sizeof(tests) / sizeof(tests[0]); i++){
		printf("NETTEST: %s\n", tests[i].name);
		tests[i].test();
	}
	for(int i = 0; i < 100; i++){ // (nothing's used up)
		const int s = socket(AF_INET, SOCK_STREAM, 0);
		char data[5];
		CHECK(connect_to(s, THEM, ECHO_PORT) == 0);
		CHECK(send(s, "again", 5, 0) == 5);
		CHECK(recv(s, data, 5, MSG_WAITALL) == 5 && memcmp(data, "again", 5) == 0);
		CHECK(close(s) == 0);
	}
	// A program that ends closes what it has open
	CHECK(connect_to(socket(AF_INET, SOCK_STREAM, 0), THEM, HOLD_PORT) == 0);
	printf("NETTEST: finished, and %d were wrong\n", wrong);
	return wrong;
}
