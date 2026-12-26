// One blocking reader per connected video socket. Bytes 12..19 are host time.
#include <stdint.h>
#include <sys/socket.h>
#include <errno.h>

static int fill(int fd, unsigned char *p, size_t n) {
    while (n) {
        ssize_t got = recv(fd, p, n, 0);
        if (got < 0 && errno == EINTR) continue;
        if (got <= 0) return -1;
        p += got;
        n -= (size_t)got;
    }
    return 0;
}

int copilot_packet(int fd, unsigned char *buf, uint32_t capacity) {
    if (capacity < 20 || capacity > 20 + (16u << 20)) return -2;
    if (fill(fd, buf, 12)) return -1;
    uint32_t size = ((uint32_t)buf[8]<<24) | ((uint32_t)buf[9]<<16) |
                    ((uint32_t)buf[10]<<8) | buf[11];
    if (!size || size > capacity-20) return -2;
    if (fill(fd, buf+20, size)) return -1;
    return (int)size+20;
}
