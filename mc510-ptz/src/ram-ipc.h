#ifndef MC510_IPC_H
#define MC510_IPC_H
#include <stdint.h>
#include <time.h>
#include <poll.h>

#define RAM_SOCKET "/run/mc510-ptz/motor.sock"
enum { LEASE_MS = 750, MAX_AGE_MS = 350, MIN_SPEED = 50, MAX_SPEED = 1000 };

struct ram_request {
  int64_t created;
  int x, y, speed, timeout;
  char op;
};

struct ram_reply {
  struct motor_message state;
  int error;
};

static int64_t now_us(void) {
  struct timespec t;
  if (clock_gettime(CLOCK_MONOTONIC, &t) < 0)
    return -1;
  return (int64_t)t.tv_sec * 1000000 + t.tv_nsec / 1000;
}
#endif
