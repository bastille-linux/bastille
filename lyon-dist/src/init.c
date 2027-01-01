#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>
#include <stdlib.h>
#include <fcntl.h>
#include <signal.h>
#include <errno.h>

int main(void) {
    mkdir("/dev", 0755);
    mount("devtmpfs", "/dev", "devtmpfs", 0, "");
    int tty = open("/dev/console", O_RDWR);
    if (tty >= 0) {
        for (int i = 0; i < 3; i++) dup2(tty, i);
        if (tty > 2) close(tty);
    }
    mkdir("/proc", 0555); mount("proc", "/proc", "proc", 0, "");
    mkdir("/sys", 0555); mount("sysfs", "/sys", "sysfs", 0, "");
    mkdir("/tmp", 01777); chmod("/tmp", 01777);
    mkdir("/root", 0700);
    setenv("HOME", "/root", 1);
    setenv("PATH", "/bin", 1);
    setenv("TERM", "linux", 1);
    for (;;) {
        pid_t child = fork();
        if (child == 0) {
            setsid();
            int fd = open("/dev/console", O_RDWR);
            if (fd >= 0) {
                for (int i = 0; i < 3; i++) dup2(fd, i);
                if (fd > 2) close(fd);
            }
            chdir("/root");
            execl("/bin/bash", "bash", "--noprofile", "--rcfile", "/etc/lyonrc", "-i", (char *)0);
            _exit(127);
        }
        if (child < 0) { sleep(1); continue; }
        int status;
        pid_t p;
        do { p = waitpid(-1, &status, 0); } while (p != child && (p >= 0 || errno == EINTR));
        sleep(1);
    }
}
