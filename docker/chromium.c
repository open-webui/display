/* Start Chromium as its own user, so agent-written pages cannot read Portal's data or keys. */
#include <grp.h>
#include <unistd.h>

#define CHROMIUM "/usr/lib/chromium/chromium-headless-shell"

int main(int argc, char **argv) {
    char *env[] = {"HOME=/tmp", "PATH=/usr/bin:/bin", "LANG=C.UTF-8", 0};
    (void)argc;
    if (setgroups(0, 0) || setgid(10002) || setuid(10002) || setuid(0) == 0) return 126;
    argv[0] = CHROMIUM;
    execve(CHROMIUM, argv, env);
    return 127;
}
