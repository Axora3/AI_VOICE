"""Event loop for the local server on Windows.

CPython's Proactor loop closes the listening socket when a client aborts the connection during accept (WinError 64):
the process keeps running but nothing can connect any more. The selector loop is no alternative, it dies above 512 sockets.
Here a failed accept is simply repeated. Regression test: scripts/abort_e2e.py

It also closes a socket while the last bytes are still on their way, and Windows then drops them: every download of a large file with
"Connection: close" (curl, scripts, download managers) lost its end. Measured on Windows 11: closing right after the write loses megabytes,
shutdown() right after the write still loses the last 32 KB. So after an answer we wait until the client closes, which it does as soon as
it has everything. A connection that was idle has nothing on its way and is ended at once, so a browser does not use it again.
Regression test: tests/test_netloop.py
"""
from __future__ import annotations

import asyncio
import socket
import sys
import time

CLIENT_GONE = {64, 121, 1225, 1236, 10053, 10054}  # network name gone, timeout, refused, aborted, reset


LINGER_S, IDLE_S = 30.0, 1.0
KEEP_ALIVE_S = 75  # uvicorn's 5 s is exactly how often the pages ask for the state: every request raced with the close


class _Finishing:
    """Stands in for the socket while asyncio lets go of it. The real close comes when the client has closed."""

    def __init__(self, sock, loop, read, idle):
        self._sock, self._loop, self._read, self._idle = sock, loop, read, idle

    def fileno(self):
        return self._sock.fileno()

    def shutdown(self, _how):
        try:
            if self._idle:
                self._sock.shutdown(socket.SHUT_WR)
        except OSError:  # the client is already gone
            self._loop = None

    def close(self):
        if self._loop is None or self._loop.is_closed() or self._read is None:
            return self._end()
        self._loop.call_later(LINGER_S, self._end)
        self._read.add_done_callback(self._end)

    def _end(self, _=None):
        read, self._read = self._read, None
        if read is not None:
            if not read.done():
                read.cancel()
            elif not read.cancelled():
                read.exception()  # looked at, so asyncio does not report it: the client is simply gone
        self._sock.close()


def _close_gently() -> None:
    from asyncio import proactor_events
    T = proactor_events._ProactorBasePipeTransport
    if getattr(T, "_gentle", False):
        return
    W = proactor_events._ProactorBaseWritePipeTransport
    lost, shut, wrt = T._call_connection_lost, T.close, W.write

    def write(self, data):
        self._wrote = time.monotonic()
        wrt(self, data)

    def close(self):
        read = None if self._closing else self._read_fut
        if read is not None:
            self._read_fut, self._kept_read = None, read  # asyncio would cancel it here
            read.remove_done_callback(self._loop_reading)  # a request that crosses the close must not reach the finished connection
        shut(self)

    def call(self, exc):
        if exc is None and isinstance(getattr(self, "_sock", None), socket.socket) and self._sock.fileno() != -1:
            self._sock = _Finishing(self._sock, self._loop, getattr(self, "_kept_read", None), time.monotonic() - getattr(self, "_wrote", 0) > IDLE_S)
        elif getattr(self, "_kept_read", None) is not None:
            self._kept_read.cancel()
        return lost(self, exc)
    T.close, T._call_connection_lost, W.write, T._gentle = close, call, write, True


def new_loop() -> asyncio.AbstractEventLoop:
    if sys.platform != "win32":
        return asyncio.new_event_loop()
    _close_gently()
    loop = asyncio.ProactorEventLoop()
    accept = loop._proactor.accept

    async def accept_again(listener):
        while True:
            try:
                return await accept(listener)
            except OSError as e:
                if listener.fileno() == -1 or getattr(e, "winerror", None) not in CLIENT_GONE:
                    raise

    loop._proactor.accept = lambda listener: loop.create_task(accept_again(listener))
    quiet = loop.default_exception_handler

    def handler(lp, ctx):
        if getattr(ctx.get("exception"), "winerror", None) not in CLIENT_GONE:  # an aborted client is not an error of ours
            quiet(ctx)
    loop.set_exception_handler(handler)
    return loop


def serve(app, host: str, port: int) -> None:
    import uvicorn
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="info", timeout_keep_alive=KEEP_ALIVE_S))
    with asyncio.Runner(loop_factory=new_loop) as r:
        r.run(server.serve())
