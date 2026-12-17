import asyncio
import ctypes as c
import os
import time
from pathlib import Path

lib = c.CDLL(str(Path(__file__).resolve().with_name("sim.dll" if os.name == "nt" else "sim.so")))
lib.step.restype = lib.request.restype = c.c_char_p
lib.step.argtypes = [c.c_uint32]
lib.request.argtypes = [c.c_char_p, c.c_uint32]
lib.door.argtypes = [c.c_bool, c.c_uint32]
lib.door.restype = lib.reset_sim.restype = lib.connect_sim.restype = None


def now():
    return time.monotonic_ns() // 1_000_000


class Simulator:
    active = False

    async def handle(self, reader, writer):
        if self.active:
            writer.close()
            return
        self.active = True
        lib.connect_sim()
        try:
            while True:
                reply = lib.step(now())
                if reply:
                    writer.write(reply + b"\r\n")
                try:
                    line = await asyncio.wait_for(reader.readline(), 0.01)
                except TimeoutError:
                    continue
                if not line.endswith(b"\n") or len(line) > 48 or any(
                        b < 32 or b > 126 for b in line[:-1]):
                    break
                reply = lib.request(line[:-1], now())
                if reply:
                    writer.write(reply + b"\r\n")
                await writer.drain()
        except (OSError, ValueError):
            pass
        finally:
            self.active = False
            writer.close()


async def main():
    server = await asyncio.start_server(Simulator().handle, "127.0.0.1", 5000, limit=48)
    async with server:
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
