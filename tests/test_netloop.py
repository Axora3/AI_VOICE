"""A large answer must arrive whole when the server closes the connection afterwards."""
import asyncio
import socket
import sys
import threading
import time

import pytest

from server.netloop import new_loop


@pytest.mark.skipif(sys.platform != "win32", reason="the fault is in the Windows event loop")
def test_the_last_bytes_arrive_before_the_socket_is_closed():
    body, port, loop = b"x" * 13_000_000, [], new_loop()

    class P(asyncio.Protocol):
        def connection_made(self, t):
            self.t = t

        def data_received(self, d):
            if d == b"quiet":
                return self.t.close()
            loop.call_later(0.02, self.answer)  # as in a web server: the next read is already waiting on the socket

        def answer(self):
            self.t.write(body)
            self.t.close()

    async def run():
        s = await loop.create_server(P, "127.0.0.1", 0)
        port.append(s.sockets[0].getsockname()[1])

    def serve():
        loop.run_until_complete(run())
        loop.run_forever()
    threading.Thread(target=serve, daemon=True).start()
    while not port:
        time.sleep(0.01)
    try:
        for _ in range(5):
            c, n = socket.create_connection(("127.0.0.1", port[0])), 0
            c.sendall(b"go")
            while n < len(body) and (b := c.recv(65536)):  # like any HTTP client: the length is known
                n += len(b)
                if n % 5 == 0:
                    time.sleep(0.001)  # a client that is a little slower than the server
            c.close()
            assert n == len(body)
        c = socket.create_connection(("127.0.0.1", port[0]))  # a connection that was idle is ended at once
        c.settimeout(5)
        c.sendall(b"quiet")
        assert c.recv(10) == b""
        c.close()
    finally:
        loop.call_soon_threadsafe(loop.stop)
        time.sleep(0.1)


@pytest.mark.skipif(sys.platform != "win32", reason="the fault is in the Windows event loop")
def test_a_request_that_crosses_the_close_is_not_handed_to_the_finished_connection():
    loop, late, errors = new_loop(), [], []
    loop.set_exception_handler(lambda _, ctx: errors.append(ctx))

    class P(asyncio.Protocol):
        closed = False

        def connection_made(self, t):
            self.t = t

        def data_received(self, d):
            if self.closed:
                return late.append(d)
            self.t.write(b"ok")
            loop.call_later(1.2, self.end)  # idle for longer than IDLE_S, as after a keep-alive timeout

        def end(self):
            self.closed = True
            self.t.close()

    async def run():
        s = await loop.create_server(P, "127.0.0.1", 0)
        r, w = await asyncio.open_connection(*s.sockets[0].getsockname())
        w.write(b"first")
        assert await r.read(2) == b"ok"
        assert await r.read(1) == b""
        w.write(b"second")  # the client had not noticed the end yet
        await asyncio.sleep(0.3)
        w.close()
        s.close()
    try:
        loop.run_until_complete(asyncio.wait_for(run(), 10))
    finally:
        loop.close()
    assert late == [] and errors == []
