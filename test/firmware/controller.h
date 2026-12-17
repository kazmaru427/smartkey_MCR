#pragma once
#include <stdint.h>
#include <string.h>
#include <stdio.h>

// Simulation only. No servo, PWM or GPIO access.
struct Controller {
    uint32_t started = 0, opened = 0;
    bool moving = false, door = false, alarm = false;
    unsigned long pending = 0, last = 0;
    char out[80] = {};

    void connected() { last = pending = 0; } // never resume a previous reply
    const char* tick(uint32_t now) {
        if (moving && now - started >= 1000) {
            moving = false;
            if (pending) {
                snprintf(out, sizeof(out), "%lu SIMULATED", pending);
                pending = 0;
                return out;
            }
        }
        if (door && !alarm && now - opened >= 10000) {
            alarm = true;
            return "0 ALARM";
        }
        return nullptr;
    }

    const char* request(const char* line, uint32_t now) {
        unsigned long id = 0;
        const char* p = line;
        if (*p < '1' || *p > '9') return "0 INVALID";
        while (*p >= '0' && *p <= '9') {
            if (p - line >= 9) return "0 INVALID";
            id = id * 10 + (*p++ - '0');
        }
        if (*p++ != ' ' || id <= last) return "0 INVALID";
        last = id;
        const char* result = "INVALID";
        if (!strcmp(p,"STATUS")) result = alarm ? "ALARM" : door ? "OPEN" : "CLOSED";
        else if (!strcmp(p,"OPEN") || !strcmp(p,"CLOSE")) {
            if (moving) result = "BUSY";
            else {
                pending = id;
                started = now;
                moving = true;
                return nullptr;
            }
        }
        snprintf(out, sizeof(out), "%lu %s", id, result);
        return out;
    }
};
