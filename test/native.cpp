#include "firmware/controller.h"

static Controller sim;
extern "C" {
void reset_sim() { sim = Controller{}; }
void connect_sim() { sim.connected(); }
void door(bool open, uint32_t now) {
    if (open && !sim.door) sim.opened = now;
    if (!open) sim.alarm = false;
    sim.door = open;
}
const char* step(uint32_t now) { return sim.tick(now); }
const char* request(const char* line, uint32_t now) { return sim.request(line, now); }
}
