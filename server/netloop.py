"""Event loop for the local server on Windows.

CPython's Proactor loop closes the listening socket when a client aborts the connection during accept (WinError 64):
the process keeps running but nothing can connect any more. The selector loop is no alternative, it dies above 512 sockets.
Here a failed accept is simply repeated. Regression test: scripts/abort_e2e.py
"""
from __future__ import annotations

import asyncio
import sys

CLIENT_GONE = {64, 121, 1225, 1236, 10053, 10054}  # network name gone, timeout, refused, aborted, reset


def new_loop() -> asyncio.AbstractEventLoop:
    if sys.platform != "win32":
        return asyncio.new_event_loop()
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
    server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, log_level="info"))
    with asyncio.Runner(loop_factory=new_loop) as r:
        r.run(server.serve())
