import asyncio
import unittest
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock

from server import Device, make_bot
from simulator import Simulator, lib, now


class TestController(unittest.TestCase):
    def setUp(self):
        lib.reset_sim()

    def test_timing_and_duplicate(self):
        self.assertIsNone(lib.request(b"1 OPEN", 0))
        self.assertEqual(lib.request(b"2 CLOSE", 1), b"2 BUSY")
        self.assertIsNone(lib.step(999))
        self.assertEqual(lib.step(1000), b"1 SIMULATED")
        self.assertEqual(lib.request(b"1 OPEN", 1001), b"0 INVALID")
        self.assertEqual(lib.request(b"3 ANGLE:abc", 1002), b"3 INVALID")

    def test_alarm_during_motion(self):
        lib.door(True, 0)
        lib.request(b"1 OPEN", 9500)
        self.assertEqual(lib.step(10000), b"0 ALARM")
        self.assertIsNone(lib.step(10001))
        lib.connect_sim()
        self.assertEqual(lib.request(b"1 STATUS", 10002), b"1 ALARM")
        lib.door(False, 10003)
        self.assertEqual(lib.request(b"2 STATUS", 10004), b"2 CLOSED")

    def test_wrap(self):
        lib.request(b"1 CLOSE", 2**32-500)
        self.assertEqual(lib.step(500), b"1 SIMULATED")


class TestSystem(unittest.IsolatedAsyncioTestCase):
    async def connect(self, handler):
        server = await asyncio.start_server(handler, "127.0.0.1", 0)
        self.addCleanup(server.close)
        device = Device(port=server.sockets[0].getsockname()[1])
        task = asyncio.create_task(device.session())
        async def stop():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self.addAsyncCleanup(stop)
        async with asyncio.timeout(2):
            while device.sequence == 0 or device.pending:
                await asyncio.sleep(.01)
        return device

    async def test_offline(self):
        self.assertEqual(await Device().command("OPEN"), "OFFLINE")

    async def test_discord_to_cpp(self):
        lib.reset_sim()
        d = await self.connect(Simulator().handle)
        bot = make_bot(d, 1, 2, 3)
        channel = Obj(id=2, send=AsyncMock())
        user = Obj(bot=False, id=4, roles=[])
        msg = Obj(author=user, guild=Obj(id=1), channel=channel, webhook_id=None, content="あけて")
        await bot.on_message(msg)
        channel.send.assert_not_called()
        user.roles = [Obj(id=3)]
        msg.guild = None
        await bot.on_message(msg)
        channel.send.assert_not_called()
        msg.guild = Obj(id=1)
        await bot.on_message(msg)
        self.assertIn("模擬駆動完了", channel.send.call_args.args[0])
        self.assertEqual(await d.command("CLOSE"), "SIMULATED")
        lib.door(True, now()-10001)
        self.assertEqual(await asyncio.wait_for(d.alarms.get(), 1), "ALARM")
        self.assertEqual(await d.command("STATUS"), "ALARM")
        self.assertTrue(d.alarms.empty())

    async def failure(self, response):
        requests = []
        async def fake(reader, writer):
            try:
                await reader.readline()
                writer.write(b"1 CLOSED\n")
                requests.append(await reader.readline())
                if response is not None:
                    writer.write(response)
                else:
                    await reader.read()
            finally:
                writer.close()
        device = await self.connect(fake)
        device.timeout = .15
        self.assertEqual(await device.command("OPEN"), "UNKNOWN")
        self.assertEqual(await device.command("OPEN"), "OFFLINE")
        self.assertEqual(requests, [b"2 OPEN\n"])

    async def test_timeout(self):
        await self.failure(None)

    async def test_disconnect(self):
        await self.failure(b"")

    async def test_wrong_id(self):
        await self.failure(b"9 SIMULATED\n")
