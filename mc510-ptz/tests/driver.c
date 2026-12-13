/* QEMU only. No device is accessed. Always running until STOP, with
 * synthetic phase readings, so sleeping for the old queue is observable. */
#define _GNU_SOURCE
#include <stdarg.h>
#include <errno.h>
#include <stdio.h>
#include <fcntl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <time.h>
#include <string.h>
#include <stdlib.h>
#include "motor.h"

static struct sockaddr_un addr = {.sun_family=AF_UNIX, .sun_path="ptz.sock"};
int bind(int fd, const struct sockaddr *a, socklen_t n) {
  (void)a; (void)n;
  return syscall(SYS_bind,fd,&addr,sizeof(addr));
}
int connect(int fd, const struct sockaddr *a, socklen_t n) {
  (void)a; (void)n;
  return syscall(SYS_connect,fd,&addr,sizeof(addr));
}
int unlink(const char *p) {
  if (strcmp(p,"/run/mc510-ptz/motor.sock")) return -1;
  return syscall(SYS_unlink,addr.sun_path);
}

static struct motor_message m = {.x=3925,.y=2100,.x_max_steps=7850,.y_max_steps=4200};
int ioctl(int fd, unsigned long op, ...) {
  (void)fd;
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC,&t);
  va_list ap;
  va_start(ap,op);
  void *arg=va_arg(ap,void *);
  va_end(ap);
  if (op==MOTOR_GET_STATUS) {
    if (!access("bad-limit", F_OK)) m.y_max_steps=2730;
    memcpy(arg,&m,sizeof(m));
    return 0;
  }
  fprintf(stderr,"%ld.%06ld ", (long)t.tv_sec, t.tv_nsec/1000L);
  switch(op) {
    case MOTOR_STOP:
      fprintf(stderr,"STOP\n");
      if (!access("bad-stop",F_OK)) { errno=EIO; return -1; }
      if (!m.status) abort();
      m.status=MOTOR_IS_STOP;
      break;
    case MOTOR_SPEED_AXIS: {
      struct motor_axis_speed *s=arg;
      fprintf(stderr,"SPEED %d %d\n",s->x_speed,s->y_speed);
      if (!access("bad-speed", F_OK)) {errno=ENOTTY;return -1;}
      break;
    }
    case MOTOR_MOVE: {
      struct motors_steps *s=arg;
      fprintf(stderr,"MOVE %d %d\n",s->x,s->y);
      if (m.status || s->x%16 || s->y%16) abort();
      m.status=MOTOR_IS_RUNNING;
      break;
    }
    default: abort();
  }
  return 0;
}
