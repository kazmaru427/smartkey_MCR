import asyncio
import logging
import os

import discord

COMMANDS = {"あけて": "OPEN", "しめて": "CLOSE", "状態": "STATUS"}
RESULTS = {"SIMULATED": "模擬駆動完了。鍵の状態は未確認",
           "OPEN": "ドア開", "CLOSED": "ドア閉", "ALARM": "ドア開放警報",
           "BUSY": "処理中", "OFFLINE": "未接続のため拒否", "UNKNOWN": "結果不明。再送なし"}


class Device:
    def __init__(self, host="127.0.0.1", port=5000, timeout=3):
        self.host, self.port, self.timeout = host, port, timeout
        self.writer = self.pending = None
        self.sequence = 0
        self.alarms = asyncio.Queue(maxsize=1)
        self.alarm_active = False

    def observe(self, status):
        if status == "ALARM" and not self.alarm_active and self.alarms.empty():
            self.alarms.put_nowait(status)
        self.alarm_active = status == "ALARM"

    def disconnect(self):
        if self.writer:
            self.writer.close()
        self.writer = None
        if self.pending and not self.pending.done():
            self.pending.set_result("UNKNOWN")

    async def command(self, action):
        if action not in COMMANDS.values():
            raise ValueError("invalid action")
        if not self.writer or self.writer.is_closing():
            return "OFFLINE"
        if self.pending:
            return "BUSY"
        self.sequence += 1
        self.pending = asyncio.get_running_loop().create_future()
        try:
            async with asyncio.timeout(self.timeout):
                self.writer.write(f"{self.sequence} {action}\n".encode("ascii"))
                await self.writer.drain()
                result = await self.pending
                allowed = {"ALARM","OPEN","CLOSED"} if action == "STATUS" else {"SIMULATED","BUSY"}
                if result not in allowed:
                    raise ConnectionError()
                if action == "STATUS":
                    self.observe(result)
                return result
        except (OSError, TimeoutError):
            self.disconnect()
            return "UNKNOWN"
        except asyncio.CancelledError:
            self.disconnect()
            raise
        finally:
            self.pending = None

    async def poll(self):
        while self.writer:
            await self.command("STATUS")
            await asyncio.sleep(4)

    async def session(self):
        async with asyncio.timeout(4):
            reader, self.writer = await asyncio.open_connection(self.host, self.port, limit=80)
        monitor = asyncio.create_task(self.poll())
        try:
            while True:
                async with asyncio.timeout(10):
                    line = await reader.readuntil(b"\n")
                if line.rstrip(b"\r\n") == b"0 ALARM":
                    self.observe("ALARM")
                    continue
                tag, result = line.decode("ascii").rstrip("\r\n").split(" ")
                if tag != str(self.sequence) or not self.pending or self.pending.done():
                    raise ConnectionError("unexpected response")
                self.pending.set_result(result)
        finally:
            self.disconnect()
            monitor.cancel()
            await asyncio.gather(monitor, return_exceptions=True)

    async def run(self):
        while True:
            try:
                await self.session()
            except (OSError, EOFError, ValueError, asyncio.LimitOverrunError) as exc:
                logging.warning("device offline (%s)", type(exc).__name__)
            await asyncio.sleep(3)


def make_bot(device, guild, channel, role):
    if min(guild, channel, role) <= 0 or role == guild:
        raise ValueError("specific test role required")
    intents = discord.Intents.default()
    intents.message_content = True

    class Bot(discord.Client):
        async def setup_hook(self):
            self.tasks = [asyncio.create_task(device.run()), asyncio.create_task(self.notify())]

        async def close(self):
            tasks = getattr(self, "tasks", [])
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await super().close()

        async def notify(self):
            await self.wait_until_ready()
            while True:
                await device.alarms.get()
                while True:
                    target = self.get_channel(channel)
                    if target and getattr(target, "guild", None) and target.guild.id == guild:
                        try:
                            await target.send("[TEST] ドア開放を検知")
                            break
                        except discord.HTTPException:
                            logging.warning("alert failed")
                    await asyncio.sleep(5)

        async def on_message(self, message):
            if (message.author.bot or message.webhook_id or not message.guild
                    or message.guild.id != guild or message.channel.id != channel
                    or not any(r.id == role for r in getattr(message.author, "roles", ()))):
                return
            action = COMMANDS.get(message.content)
            if action:
                result = await device.command(action)
                logging.info("test user=%s action=%s result=%s", message.author.id, action, result)
                await message.channel.send("[TEST] " + RESULTS[result])

    return Bot(intents=intents)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    bot = make_bot(Device(os.getenv("TEST_HOST", "127.0.0.1")),
                   *(int(os.environ["TEST_" + key]) for key in ("GUILD","CHANNEL","ROLE")))
    bot.run(os.environ["TEST_TOKEN"])
