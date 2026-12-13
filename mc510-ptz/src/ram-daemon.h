#include "ram-ipc.h"

/* The TMI8152 latches speed on MOVE. Only this loop can issue ioctls.
 * No move thread, delayed job or software continuation may outlive Stop. */
_Static_assert(sizeof(struct motor_message) == 28, "TMI status ABI");
_Static_assert(sizeof(struct motors_steps) == 8, "TMI steps ABI");
_Static_assert(sizeof(struct motor_axis_speed) == 8, "TMI speed ABI");
enum { PAN = 7850, TILT = 4200, EDGE = 96, QUANTUM = 16, ABS_MS = 12000 };
static volatile sig_atomic_t terminating;
static int64_t barrier, deadline;
static struct ram_request active;
static bool disarmed;

static void leave_loop(int sig) {
  (void)sig;
  terminating = 1;
}

static int read_state(struct motor_message *m) {
  if (ioctl(motorfd, MOTOR_GET_STATUS, m) < 0)
    return errno;
  if (m->x_max_steps != PAN || m->y_max_steps != TILT ||
      m->x < 0 || m->x > PAN || m->y < 0 || m->y > TILT ||
      (m->status != MOTOR_IS_STOP && m->status != MOTOR_IS_RUNNING))
    return EPROTO;
  return 0;
}

static int park(void) {
  struct motor_message m = {0};
  int err = read_state(&m);
  bool retry_stop = false;
  /* STOP in this driver adds the last phase counters to the position.
   * Do not re-apply them when it already reports idle. */
  if ((err && active.op) || (!err && m.status == MOTOR_IS_RUNNING)) {
    if (ioctl(motorfd, MOTOR_STOP, NULL) < 0) {
      retry_stop = true;
      err = errno;
    } else if (!err) {
      err = read_state(&m);
      if (!err && m.status != MOTOR_IS_STOP) {
        retry_stop = true;
        err = EBUSY;
      }
    }
  }
  deadline = 0;
  if (!retry_stop)
    active.op = 0;
  barrier = now_us();
  if (err || barrier < 0) {
    disarmed = true;
    if (retry_stop)
      deadline = barrier + 50000;
    return err ? err : EIO;
  }
  return 0;
}

static int valid_speed(int s) {
  return (s >= MIN_SPEED && s <= MAX_SPEED) ||
         (s <= -MIN_SPEED && s >= -MAX_SPEED) || s == 0;
}

static int bounded_delta(int v, int pos, int limit) {
  int room = v > 0 ? limit - EDGE - pos : pos - EDGE;
  /* Finite displacement also bounds a move if the process is lost. */
  int span = abs(v) * 2;
  if (!v || room < QUANTUM)
    return 0;
  return (v < 0 ? -1 : 1) * (span < room ? span : room);
}

static int stale_request(const char *reason, int64_t created, int64_t now) {
  /* Subtract unsigned magnitudes so even malformed IPC timestamps can be logged. */
  bool future = created > now;
  uint64_t age = future ? (uint64_t)created - (uint64_t)now
                        : (uint64_t)now - (uint64_t)created;
  fprintf(stderr, "PTZ ESTALE reason=%s age_ms=%s%llu.%03u max_age_ms=%d "
                  "created_us=%lld now_us=%lld barrier_us=%lld\n",
          reason, future ? "-" : "", (unsigned long long)(age / 1000),
          (unsigned)(age % 1000), MAX_AGE_MS, (long long)created,
          (long long)now, (long long)barrier);
  return ESTALE;
}

static int dispatch_ram(const struct ram_request *r, struct motor_message *m) {
  if (r->op == 'q')
    disarmed = true;
  if (r->op == 's' || r->op == 'q' || (r->op == 'v' && !r->x && !r->y))
    return park();

  int err = read_state(m);
  if (err) {
    disarmed = true;
    park();
    return err;
  }
  m->inversion_state = motor_inversion_state;
  /* The fork's logical/raw mirror is its own inverse. */
  int lx = motor_x_to_raw(m->x, m), ly = motor_y_to_raw(m->y, m);
  if (r->op && strchr("pbijS", r->op)) {
    m->x = lx;
    m->y = ly;
    return 0;
  }
  if (disarmed || terminating)
    return EPERM;
  bool vector = r->op == 'v';
  if (vector) {
    if (!valid_speed(r->x) || !valid_speed(r->y) ||
        r->timeout < 1 || r->timeout > LEASE_MS)
      return EINVAL;
  } else if (r->op != 'h' || r->x < EDGE || r->x > PAN - EDGE ||
             r->y < EDGE || r->y > TILT - EDGE ||
             r->speed < MIN_SPEED || r->speed > MAX_SPEED) {
    return EINVAL;
  }

  int64_t now = now_us();
  if (r->created <= barrier)
    return stale_request("barrier", r->created, now);
  if (r->created > now)
    return stale_request("future", r->created, now);
  if (now - r->created > MAX_AGE_MS * 1000)
    return stale_request("too_old", r->created, now);
  int64_t end = r->created + (vector ? r->timeout : ABS_MS) * 1000;
  if (end <= now)
    return ETIMEDOUT;
  if (m->status == MOTOR_IS_RUNNING && active.op == r->op &&
      active.x == r->x && active.y == r->y) {
    /* Same absolute destination: never replay a cached relative delta.
     * A repeated vector is a keepalive, not a new MOVE. */
    if (vector)
      deadline = end;
    barrier = r->created;
    return 0;
  }
  if (m->status == MOTOR_IS_RUNNING) {
    if ((err = park()) != 0)
      return err;
    if ((err = read_state(m)) != 0 || m->status != MOTOR_IS_STOP)
      return err ? err : EBUSY;
    lx = motor_x_to_raw(m->x, m);
    ly = motor_y_to_raw(m->y, m);
  }
  barrier = r->created;
  int tx = vector ? lx + bounded_delta(r->x, lx, PAN) : r->x;
  int ty = vector ? ly + bounded_delta(r->y, ly, TILT) : r->y;
  struct motors_steps steps = {motor_x_to_raw(tx, m) - m->x,
                               motor_y_to_raw(ty, m) - m->y};
  /* The chip uses 16-step units. Round toward the current position. */
  steps.x = steps.x / QUANTUM * QUANTUM;
  steps.y = steps.y / QUANTUM * QUANTUM;
  if (!steps.x && !steps.y) {
    active.op = 0;
    deadline = 0;
    return vector ? ERANGE : 0;
  }
  struct motor_axis_speed axis = {
    vector ? (steps.x ? abs(r->x) : MIN_SPEED) : r->speed,
    vector ? (steps.y ? abs(r->y) : MIN_SPEED) : r->speed
  };
  if (ioctl(motorfd, MOTOR_SPEED_AXIS, &axis) < 0)
    return errno;
  now = now_us();
  if (terminating || now < r->created || now >= end ||
      now - r->created > MAX_AGE_MS * 1000)
    return ETIMEDOUT;
  active = *r;
  deadline = end;
  if (ioctl(motorfd, MOTOR_MOVE, &steps) < 0) {
    err = errno;
    park();
    return err;
  }
  return 0;
}

static void watchdog(void) {
  int64_t now = now_us();
  if (deadline && (now < 0 || now >= deadline)) {
    if (park())
      fprintf(stderr, "PTZ stop failed, disarmed\n");
  }
}

static int ram_daemon(int argc, char **argv) {
  struct motor_message m = {0};
  struct sockaddr_un addr = {.sun_family = AF_UNIX, .sun_path = RAM_SOCKET};
  if (argc != 2 || strcmp(argv[1], "-p") || !load_config_file() ||
      !g_cfg.loaded || g_cfg.pan.max_steps != PAN || g_cfg.tilt.max_steps != TILT)
    return 2;
  umask(0077);
  signal(SIGTERM, leave_loop);
  signal(SIGINT, leave_loop);
  signal(SIGHUP, SIG_IGN);
  int server = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_NONBLOCK, 0);
  if (server < 0 || bind(server, (struct sockaddr *)&addr, sizeof(addr)) < 0)
    return 2;
  motorfd = open("/dev/motor", O_RDONLY);
  barrier = now_us();
  if (motorfd < 0 || read_state(&m) || m.status != MOTOR_IS_STOP ||
      barrier < 0 || listen(server, 16) < 0) {
    fprintf(stderr, "MC510 not idle or incompatible limits\n");
    unlink(RAM_SOCKET);
    return 2;
  }
  struct pollfd p = {.fd = server, .events = POLLIN};
  while (!terminating) {
    watchdog();
    int n = poll(&p, 1, deadline ? 10 : 200);
    if (n < 0 && errno != EINTR)
      break;
    if (n <= 0 || !(p.revents & POLLIN))
      continue;
    int fd = accept(server, NULL, NULL);
    if (fd < 0)
      continue;
    struct pollfd client = {.fd = fd, .events = POLLIN};
    struct ram_request r;
    struct ram_reply reply = {0};
    if (poll(&client, 1, 15) == 1 &&
        recv(fd, &r, sizeof(r), MSG_TRUNC | MSG_DONTWAIT) == sizeof(r)) {
      watchdog();
      reply.error = dispatch_ram(&r, &reply.state);
      if (send(fd, &reply, sizeof(reply), MSG_NOSIGNAL | MSG_DONTWAIT) != sizeof(reply)
          && !reply.error && (r.op == 'v' || r.op == 'h'))
        park();
    }
    close(fd);
  }
  int rc = park();
  close(motorfd);
  close(server);
  unlink(RAM_SOCKET);
  return rc != 0 || !terminating;
}
