/*
 * Firmware for 5x5x5 LED cube driven by shift registers
 * Serial protocol is described in README.md
 */

/* Define Pins */
#define SRDATA  D4
#define SRCLK   D5
#define SRSTB   D6

#define CUBE_DIM (5)

#define SR_COUNT (4)
#define SR_BITS (8 * SR_COUNT)

#define LAYER_SIZE (CUBE_DIM * CUBE_DIM)
#define LAYER_COUNT (CUBE_DIM)
#define LED_COUNT (CUBE_DIM * CUBE_DIM * CUBE_DIM)

#if SR_BITS < (LAYER_SIZE + LAYER_COUNT)
	#error "Not enough bits in shift registers"
#endif

#if (LED_COUNT + LAYER_COUNT > 256)
	#error "Not enough indexes for LED and layers"
#endif

#define LR_INDEX_OFFSET (0xF0)
#define LR(x) (LR_INDEX_OFFSET + x)

#define SEQ_COUNT (16)
#define SEQ_SIZE  (8)

#define SEQ_CMD_GOTO    (0x0000)
#define SEQ_CMD_SET     (0x4000)
#define SEQ_CMD_INC     (0x8000)
#define SEQ_CMD_DEC     (0xC000)

#define PWM_SEQ_SHIFT (9)
#define PWM_STEPS (128 - SEQ_COUNT)

#define SEQ_TABLE_ITEM_CMD(x) ((x >>  0) & 0xC000)
#define SEQ_TABLE_ITEM_CNT(x) ((x >>  0) & 0x3FFF)
#define SEQ_TABLE_ITEM_INC(x) ((x >> 16) & 0xFFFF)


/* Fast platform GPIO write */
#define digitalWriteCustom(ulPin, ulVal) \
	gpio_put(ulPin, ulVal)


/* Define pinout for shift registers */
uint8_t ttable[SR_BITS] = {
	LR(0), LR(1), LR(2), LR(3), LR(4),     9,    14,  0xFF,
	   19,    18,     4,     3,     8,    24,    23,  0xFF,
	    5,     6,    10,    11,     1,     2,     7,     0,
	   15,    13,    12,    17,    22,    20,    21,    16,
};

uint32_t seq_table[SEQ_COUNT][SEQ_SIZE];       /* running sequences */
uint32_t seq_table_temp[SEQ_COUNT][SEQ_SIZE];  /* sequences prepared by host */

uint16_t seq_val[SEQ_COUNT];    /* current index sequence value */
uint16_t seq_cnt[SEQ_COUNT];    /* current index sequence counter */
uint8_t seq_state[SEQ_COUNT];   /* index to seq_table */
uint8_t seq_state_temp[SEQ_COUNT];        /* prepared start index to seq_table */
uint8_t seq_state_temp_valid[SEQ_COUNT];  /* sequence waits for start */

uint8_t led_values[LED_COUNT];
uint8_t layer;
uint8_t pwm;

unsigned long last_millis = 0;

#define SRS_DEFAULT         (0)
#define SRS_SET_SEQ_ITEM    (1)
#define SRS_SET_SEQ_STATE   (2)

uint8_t serial_state = SRS_DEFAULT;


void update_seq(uint8_t i)
{
	uint32_t st_item;
	uint16_t st_inc, st_cmd, st_cnt, st_val;
	uint8_t d;

	uint8_t st_iter = 0;
	/*
	 * More states can be applied in one call,
	 * this limit prevents endless loop for misconfigured sequence.
	 */
	while (st_iter++ < SEQ_SIZE) {
		d = seq_state[i];

		st_val = seq_val[i];
		st_item = seq_table[i][d];

		st_cmd = SEQ_TABLE_ITEM_CMD(st_item);
		st_cnt = SEQ_TABLE_ITEM_CNT(st_item);
		st_inc = SEQ_TABLE_ITEM_INC(st_item);

		if (st_cmd == SEQ_CMD_INC) {
			if ((uint16_t)(st_val + st_inc) >= st_val) {
				st_val += st_inc;
			} else {
				st_val = 0xFFFF;
			}
		} else if (st_cmd == SEQ_CMD_DEC) {
			if ((uint16_t)(st_val - st_inc) <= st_val) {
				st_val -= st_inc;
			} else {
				st_val = 0x0;
			}
		} else if (st_cmd == SEQ_CMD_SET) {
			st_val = st_inc;
		}

		seq_val[i] = st_val;

		if (seq_cnt[i] == st_cnt) {
			/* Increase counter / advance state */
			seq_cnt[i] = 0;

			if (st_cmd == SEQ_CMD_GOTO) {
				seq_state[i] = st_inc;
			} else {
				seq_state[i] += 1;
			}

			if (seq_state[i] >= SEQ_SIZE) {
				seq_state[i] = 0;
			}
		} else {
			/* This sequence still runs, do not continue */
			seq_cnt[i]++;
			break;
		}
	}
}

void check_commands()
{
	uint8_t i, d;
	static uint8_t reg = 0;
	static uint64_t srs_reg;
	static uint8_t srs_cnt = 0;

	while (Serial.available() > 0) {
		d = Serial.read();
		/* This parser is optimized for 5x5x5 cube only */
		if (serial_state != SRS_DEFAULT) {
			srs_reg <<= 8;
			srs_reg |= d;
			srs_cnt++;

			if (srs_cnt == sizeof(**seq_table) + 2 && serial_state == SRS_SET_SEQ_ITEM) {
				serial_state = SRS_DEFAULT;

				i = (srs_reg >> 40) & (SEQ_COUNT - 1);
				d = (srs_reg >> 32) & (SEQ_SIZE - 1);
				seq_table_temp[i][d] = (srs_reg >> 0) & 0xFFFFFFFF;

				Serial.write(0x7E);
			} else if (srs_cnt == sizeof(*seq_state) + 2 && serial_state == SRS_SET_SEQ_STATE) {
				serial_state = SRS_DEFAULT;

				d = (srs_reg >> 16) & 0xFF;
				i = (srs_reg >> 8) & (SEQ_COUNT - 1);
				seq_state_temp[i] = (srs_reg >> 0) & (SEQ_SIZE - 1);
				seq_state_temp_valid[i] = 1;

				Serial.write(0x7D);
				if (d & 0x01) {
					/* Fields validated */
					for (i = 0; i < SEQ_COUNT; i++) {
						if (seq_state_temp_valid[i]) {
							Serial.write(i+0x20);
							seq_cnt[i] = 0;
							memcpy(seq_table[i], seq_table_temp[i], sizeof(seq_table[i]));
							seq_state[i] = seq_state_temp[i];
							seq_state_temp_valid[i] = 0;
						}
					}
				}
			}

			if (serial_state == SRS_DEFAULT) {
				srs_cnt = 0;
				srs_reg = 0;
			}
		} else if (d == 0x7F) {
			/* Init cube and send firmware configuration */
			Serial.write(0x7F);
			Serial.write(CUBE_DIM);

			for (i = 0 ; i < LED_COUNT; i++)
				led_values[i] = 0;
		} else if (d == 0x7E) {
			/* Prepare one step of sequence */
			serial_state = SRS_SET_SEQ_ITEM;
		} else if (d == 0x7D) {
			/* Prepare start of sequence, optionally start all prepared */
			serial_state = SRS_SET_SEQ_STATE;
		} else if (d & 0x80) {
			/* Store value to be assigned in next index(es) */
			reg = d & 0x7F;
		} else {
			/* Set led value from previously stored value */
			led_values[d] = reg;
		}
	}
}

void setup() {
	layer = 0;
	pwm = 0;
	Serial.begin(115200);

	pinMode(SRDATA, OUTPUT);
	pinMode(SRCLK, OUTPUT);
	pinMode(SRSTB, OUTPUT);

	digitalWrite(SRDATA, 0);
	digitalWrite(SRCLK, 0);
	digitalWrite(SRSTB, 0);

	last_millis = millis();

	serial_state = SRS_DEFAULT;
}

void loop() {
	uint8_t i, c, d;
	unsigned long current_millis;

	check_commands();

	/* Clear registers to minimize ghosting */
	digitalWriteCustom(SRDATA, 0);
	for (i = 0; i < SR_BITS; i++) {
		digitalWriteCustom(SRCLK, 1);
		digitalWriteCustom(SRCLK, 0);
	}
	/* Strobe all shift registers to outputs */
	digitalWriteCustom(SRSTB, 1);
	digitalWriteCustom(SRSTB, 0);

	/* Shift values for current layer to shift registers */
	for (i = 0; i < SR_BITS; i++) {
		c = 0;
		d = ttable[i];
		if (d >= LR_INDEX_OFFSET && d < LR_INDEX_OFFSET + LAYER_COUNT) {
			c = (layer == (d - LR_INDEX_OFFSET));
		} else if (d < LAYER_SIZE) {
			d += layer * LAYER_SIZE;
			/* Value is either brightness or index of sequence */
			if (led_values[d] < PWM_STEPS) {
				c = led_values[d] > pwm;
			} else if (led_values[d] - PWM_STEPS < SEQ_COUNT) {
				c = led_values[d] - PWM_STEPS;
				c = seq_val[c] >> PWM_SEQ_SHIFT;
				c = c > pwm;
			}
		}

		digitalWriteCustom(SRDATA, c ? 1 : 0);

		digitalWriteCustom(SRCLK, 1);
		digitalWriteCustom(SRCLK, 0);
	}
	/* Strobe all shift registers to outputs */
	digitalWriteCustom(SRSTB, 1);
	digitalWriteCustom(SRSTB, 0);

	/* Update layers and counters */
	layer += 1;
	if (layer >= LAYER_COUNT) {
		layer = 0;

		pwm += 1;
		if (pwm >= PWM_STEPS) {
			pwm = 0;

			/* Update seqs */
			current_millis = millis();
			while (last_millis != current_millis) {
				last_millis++;

				for (i = 0; i < SEQ_COUNT; i++) {
					update_seq(i);
				}
			}
		}
	}
}
