#include "ram-ipc.h"

static long long number(const char *s, long long lo, long long hi) {
  char *end;
  errno = 0;
  long long n = strtoll(s, &end, 10);
  if (errno || end == s || *end || n < lo || n > hi) {
    fprintf(stderr, "Invalid numeric PTZ parameter\n");
    exit(2);
  }
  return n;
}

static int ram_client(int argc, char **argv) {
  struct ram_request req = {.created = now_us(), .timeout = LEASE_MS};
  struct ram_reply reply;
  const char *stamp = getenv("PTZ_CREATED");
  const char *timeout = getenv("PTZ_TIMEOUT_MS");
  if (stamp)
    req.created = number(stamp, 1, INT64_MAX);
  if (timeout)
    req.timeout = (int)number(timeout, 1, LEASE_MS);
  if (argc == 2 && strlen(argv[1]) == 2 && argv[1][0] == '-' &&
      strchr("pbijS", argv[1][1])) {
    req.op = argv[1][1];
  } else if (argc == 3 && !strcmp(argv[1], "-d") &&
             (!strcmp(argv[2], "s") || !strcmp(argv[2], "q"))) {
    req.op = argv[2][0];
  } else if ((argc == 7 || argc == 9) && !strcmp(argv[1], "-d") &&
             !strcmp(argv[3], "-x") && !strcmp(argv[5], "-y") &&
             ((argc == 7 && !strcmp(argv[2], "v")) ||
              (argc == 9 && !strcmp(argv[2], "h") && !strcmp(argv[7], "-s")))) {
    req.op = argv[2][0];
    req.x = (int)number(argv[4], -1000, 7850);
    req.y = (int)number(argv[6], -1000, 4200);
    if (argc == 9)
      req.speed = (int)number(argv[8], MIN_SPEED, MAX_SPEED);
  } else {
    fprintf(stderr, "motors -p|-b|-i|-j|-S|-d s|-d q|-d v -x VX -y VY|-d h -x X -y Y -s S\n");
    return 2;
  }

  struct sockaddr_un addr = {.sun_family = AF_UNIX, .sun_path = RAM_SOCKET};
  int fd = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_NONBLOCK, 0);
  if (fd < 0 || connect(fd, (struct sockaddr *)&addr, sizeof(addr)) < 0 ||
      send(fd, &req, sizeof(req), MSG_NOSIGNAL) != sizeof(req)) {
    perror("PTZ socket");
    return 2;
  }
  struct pollfd p = {.fd = fd, .events = POLLIN};
  if (poll(&p, 1, 1200) != 1 || recv(fd, &reply, sizeof(reply), 0) != sizeof(reply)) {
    fprintf(stderr, "PTZ acknowledgement missing\n");
    return 2;
  }
  close(fd);
  if (reply.error) {
    fprintf(stderr, "PTZ: %s\n", strerror(reply.error));
    return 2;
  }
  switch (req.op) {
  case 'j': JSON_status(&reply.state); break;
  case 'i': JSON_initial(&reply.state); break;
  case 'S': show_status(&reply.state); break;
  case 'p': xy_pos(&reply.state); break;
  case 'b':
    printf("%d\n", reply.state.status == MOTOR_IS_RUNNING);
    return reply.state.status == MOTOR_IS_RUNNING;
  }
  return 0;
}
