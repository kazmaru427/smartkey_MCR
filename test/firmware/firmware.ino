#include <WiFi.h>
#include "controller.h"
#if __has_include("secrets.h")
#include "secrets.h"
#else
#define TEST_SSID ""
#define TEST_PASSWORD ""
#endif

WiFiServer server(5000);
WiFiClient peer;
Controller sim;
char line[48];
size_t used = 0;
bool listening = false;
uint32_t received = 0;

void setup() {
    Serial.begin(115200);
    if (strlen(TEST_SSID)) {
        WiFi.mode(WIFI_STA);
        WiFi.setAutoReconnect(true);
        WiFi.begin(TEST_SSID, TEST_PASSWORD);
    }
}

void loop() {
    uint32_t now = millis();
    int c = Serial.read();
    if (c == '1' && !sim.door) { sim.door = true; sim.opened = now; }
    if (c == '0') sim.door = sim.alarm = false;
    const char* event = sim.tick(now);
    if (!WiFi.isConnected()) {
        if (listening) { peer.stop(); server.end(); listening = false; }
        delay(1);
        return;
    }
    if (!listening) {
        server.begin();
        Serial.println(WiFi.localIP());
        listening = true;
    }
    if (!peer.connected()) {
        peer = server.accept();
        sim.connected();
        used = 0;
        received = now;
    } else if (now - received > 15000) peer.stop();
    else {
        if (event) peer.println(event);
        for (int budget = 64; budget && peer.available(); --budget) {
            int ch = peer.read();
            received = now;
            if (ch == '\n') {
                line[used] = 0;
                const char* reply = sim.request(line, now);
                if (reply) peer.println(reply);
                used = 0;
            } else if (ch < 32 || ch > 126 || used >= sizeof(line)-1) {
                peer.stop();
                break;
            } else line[used++] = ch;
        }
    }
    delay(1);
}
