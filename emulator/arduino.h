/* Minimal Arduino API to run the firmware on a PC */
#pragma once

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <poll.h>
#include <time.h>
#include <unistd.h>

#define D4 4
#define D5 5
#define D6 6
#define OUTPUT 1

inline void pinMode(int, int) {}
inline void digitalWrite(int, int) {}
inline void gpio_put(int, int) {}

inline unsigned long millis()
{
	timespec t;
	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec * 1000ul + t.tv_nsec / 1000000;
}

/* Serial line connected to a file descriptor */
struct EmulatedSerial {
	int fd = -1;

	void begin(int) {}

	int available()
	{
		pollfd p = {fd, POLLIN, 0};
		return poll(&p, 1, 0) > 0 && (p.revents & POLLIN);
	}

	int read()
	{
		uint8_t byte = 0;
		return ::read(fd, &byte, 1) == 1 ? byte : -1;
	}

	void write(int value)
	{
		uint8_t byte = value;
		/* Data are lost when nobody reads them */
		if (::write(fd, &byte, 1) != 1)
			return;
	}
};

static EmulatedSerial Serial;
