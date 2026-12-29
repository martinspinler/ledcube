/*
 * Runs the real firmware on a PC, the serial line is a pseudo terminal.
 *
 * Path of the terminal is printed to stdout. State of the cube is written
 * to the file given as the first argument whenever the firmware time changes:
 * time in ms, values of all sequences, values of all LEDs.
 */
#include "arduino.h"
#include "../arduino/ledcube/ledcube.ino"

#include <cstdlib>
#include <fcntl.h>
#include <termios.h>

int main(int argc, char **argv)
{
	int master = posix_openpt(O_RDWR | O_NOCTTY | O_NONBLOCK);
	if (master < 0 || grantpt(master) || unlockpt(master)) {
		perror("pseudo terminal");
		return 1;
	}

	/* Keep the other side open, so clients can connect repeatedly */
	int slave = open(ptsname(master), O_RDWR | O_NOCTTY);
	termios attr;
	if (slave < 0 || tcgetattr(slave, &attr)) {
		perror("pseudo terminal");
		return 1;
	}
	cfmakeraw(&attr);
	tcsetattr(slave, TCSANOW, &attr);

	FILE *log = argc > 1 ? fopen(argv[1], "w") : NULL;
	if (argc > 1 && !log) {
		perror(argv[1]);
		return 1;
	}

	Serial.fd = master;
	setup();
	puts(ptsname(master));
	fflush(stdout);

	unsigned long start = last_millis, logged = last_millis;
	while (true) {
		loop();

		if (log && last_millis != logged) {
			logged = last_millis;
			fprintf(log, "%lu", logged - start);
			for (int i = 0; i < SEQ_COUNT; i++)
				fprintf(log, " %u", seq_val[i]);
			for (int i = 0; i < LED_COUNT; i++)
				fprintf(log, " %u", led_values[i]);
			fputc('\n', log);
			fflush(log);
		}

		/* Do not load the CPU, the firmware catches up the lost time */
		if (layer == 0 && pwm == 0)
			usleep(300);
	}
}
