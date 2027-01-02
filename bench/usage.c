// Linux can count the pre-exec RSS in ru_maxrss. Fork each pair from the same small parent.
#include <stdio.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

static double now(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec + t.tv_nsec * 1e-9;
}

static int measure(char **program, char **env, struct rusage *r, double *wall) {
    int status;
    double start = now();
    pid_t child = fork();
    if (child == 0) {
        alarm(30);
        execve(program[0], program, env);
        _exit(127);
    }
    if (child < 0 || wait4(child, &status, 0, r) != child || status != 0) return 1;
    *wall = (now() - start) * 1e6;
    return 0;
}

int main(int argc, char **argv, char **env) {
    if (argc != 3 || (strcmp(argv[1], "0") && strcmp(argv[1], "1"))) return 1;
    // Put the opt-out first so the enabled child can skip it without allocating.
    char **flag = env;
    while (*flag && strcmp(*flag, "LUNULA_HUGEPAGES=0")) ++flag;
    if (!*flag) return 1;
    char *first = *env;
    *env = *flag;
    *flag = first;
    struct rusage usage[2];
    double wall[2];
    for (int i = 0; i < 2; ++i) {
        int enabled = (argv[1][0] - '0') ^ i;
        if (measure(argv + 2, env + enabled, &usage[enabled], &wall[enabled])) return 1;
        if (!i && write(STDOUT_FILENO, "\0", 1) != 1) return 1;
    }
    for (int i = 0; i < 2; ++i) {
        struct rusage r = usage[i];
        long cpu = (r.ru_utime.tv_sec + r.ru_stime.tv_sec) * 1000000L +
                   r.ru_utime.tv_usec + r.ru_stime.tv_usec;
        fprintf(stderr, "%ld %.0f %ld %ld\n", cpu, wall[i], r.ru_maxrss, r.ru_minflt);
    }
}
