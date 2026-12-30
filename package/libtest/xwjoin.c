//              ---- xwjoin.c ----
// this source code (making up part of the graphics test)
// is copyright 2026 Scott Parlane
// SPDX-License-Identifier: GPL-3.0-only

// xwjoin ADDRESS PORT: show the windows of a session that's on another computer. The graphics engine doesn't use the network,
// so this passes on what each says to the other. Nothing's encrypted, and nobody says who they are: it's only for trying
// this with qemu, whose 10.0.2.2 is the computer that it's on

#include "pthread.h"
#include "stdio.h"
#include "stdlib.h"
#include "string.h"
#include "unistd.h"
#include "arpa/inet.h"
#include "netinet/in.h"
#include "sys/socket.h"
#include "sys/os.h"
#include "auth/auth.h"
#include "graphics/engine.h"

typedef union {
	graphics_data packet;
	u8 room[sizeof(graphics_data) + GRAPHICS_DATA_MAX];
} data_packet;

static int s;
static cap_id engine;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t taken = PTHREAD_COND_INITIALIZER;
static int waiting = 0; // how many packets it hasn't taken yet

static void end(const char *why){
	printf("xwjoin: %s\n", why);
	exit(0);
}

// From the session to the engine
static void *to_engine(void *arg){
	static data_packet p;
	(void)arg;
	while(1){
		const ssize_t size = recv(s, p.packet.data, GRAPHICS_DATA_MAX, 0);
		if(size <= 0){
			end("the session has ended");
		}
		pthread_mutex_lock(&lock);
		while(waiting == GRAPHICS_DATA_WAITING){
			pthread_cond_wait(&taken, &lock);
		}
		waiting++;
		pthread_mutex_unlock(&lock);
		p.packet.header = (graphics_packet){ GRAPHICS_DATA, size };
		if(!ipc_reply(engine, &p, sizeof(p.packet.header) + size, NULL, 0)){
			end("the graphics engine doesn't want it");
		}
	}
	return NULL;
}

// And back
static void to_session(void){
	static data_packet p;
	while(1){
		cap_id from = engine, cap = { 0 };
		const size_t size = ipc_recv(&from, &p, sizeof(p), &cap, 1, true);
		if(size == 0){
			end("the graphics engine doesn't want it");
		}
		if(size == sizeof(p.packet.header) && p.packet.header.type == GRAPHICS_TAKEN){
			pthread_mutex_lock(&lock);
			waiting--;
			pthread_cond_signal(&taken);
			pthread_mutex_unlock(&lock);
		}else if(size > sizeof(p.packet.header) && p.packet.header.type == GRAPHICS_DATA){
			const size_t length = size - sizeof(p.packet.header);
			for(size_t at = 0; at < length;){
				const ssize_t sent = send(s, p.packet.data + at, length - at, 0);
				if(sent <= 0){
					end("the session has ended");
				}
				at += sent;
			}
			graphics_packet ok = { GRAPHICS_TAKEN, 0 };
			ipc_reply(engine, &ok, sizeof(ok), NULL, 0); // (if it's gone, we'll hear)
		}
	}
}

int main(int argc, char **argv){
	struct sockaddr_in a = { .sin_family = AF_INET };
	pthread_t thread;
	if(argc != 3 || inet_pton(AF_INET, argv[1], &a.sin_addr) != 1){
		printf("Usage: xwjoin ADDRESS PORT\n");
		return 1;
	}
	if(!auth_init_connect()){
		printf("xwjoin: there's no auth\n");
		return 1;
	}
	a.sin_port = htons(atoi(argv[2]));
	s = socket(AF_INET, SOCK_STREAM, 0);
	if(s < 0 || connect(s, (struct sockaddr *)&a, sizeof(a)) != 0){
		perror("xwjoin: it can't connect");
		return 1;
	}
	engine = auth_get_service(GRAPHICS_SERVICE);
	if(engine.id == 0){
		printf("xwjoin: there's no graphics engine\n");
		return 1;
	}
	if(pthread_create(&thread, NULL, to_engine, NULL) != 0){
		printf("xwjoin: it can't have another thread\n");
		return 1;
	}
	printf("xwjoin: connected\n");
	to_session();
	return 0;
}
