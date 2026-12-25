"""How Napisync listens: uvicorn, with an end to its patience.

A connection that never finishes its request holds a file of this process, and uvicorn waits for it for ever. Enough of them,
from anybody who reaches the port, and neither the pages nor the work in the queue could open a file any more.

Used as:  python -m uvicorn app.main:app --http app.serve:Patient --backlog 100
(the backlog is also how many connections are taken at once, before any of them can be counted)
"""
import asyncio

from uvicorn.protocols.http.auto import AutoHTTPProtocol

HEAD = 15          # seconds to say what one wants; a browser needs a fraction of one
EACH = 200         # ...from one address, so that one device can't take them all
MOST = 400         # connections at the same time; a process may have 1024 files open on many systems


class Patient(AutoHTTPProtocol):
    timer = None

    def connection_made(self, transport):
        host = (transport.get_extra_info("peername") or ("",))[0]
        if len(self.connections) >= MOST or sum(c.client is not None and c.client[0] == host for c in self.connections if hasattr(c, "client")) >= EACH:
            transport.abort()
            self.turned_away = True
            return
        super().connection_made(transport)
        self.watch()

    turned_away = False

    def data_received(self, data):
        if not self.turned_away:
            super().data_received(data)
            self.watch()

    def eof_received(self):
        if not self.turned_away:
            return super().eof_received()

    def connection_lost(self, exc):
        if self.timer:
            self.timer.cancel()
        if not self.turned_away:
            super().connection_lost(exc)

    def answering(self):
        return self.cycle is not None and not self.cycle.response_complete

    def watch(self):
        if self.answering():
            if self.timer:
                self.timer.cancel()
                self.timer = None
        elif self.timer is None:
            self.timer = asyncio.get_running_loop().call_later(HEAD, self.give_up)

    def give_up(self):
        self.timer = None
        if not self.answering() and not self.transport.is_closing():
            self.transport.close()
