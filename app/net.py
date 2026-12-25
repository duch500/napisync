"""Asking the other programs (Sonarr, Radarr, Bazarr, Jellyfin...): an answer has a largest size and a longest time.

httpx on its own reads whatever comes, for as long as something comes every now and then."""
import asyncio
import logging
import time

import httpx
from starlette.exceptions import HTTPException

LIMIT = 100 * 1024 * 1024       # the list of a very big library is some 20 MB
BODY = 60                       # seconds for a whole request sent to Napisync, however slowly it comes
LONGEST = 600                   # seconds for a whole answer, however slowly it comes

for _name in ("httpx", "httpx2", "httpcore", "apprise"):       # every address on a line of its own says nothing new, and some hold a token
    logging.getLogger(_name).setLevel(logging.WARNING)


class TooMuch(httpx.HTTPError):
    """The answer is far bigger or takes far longer than it could."""


def request(method, url, limit=LIMIT, **kw):
    """Like httpx.request, with the two limits."""
    end = time.monotonic() + LONGEST
    with httpx.stream(method, url, **kw) as r:
        got = bytearray()
        for piece in r.iter_bytes():
            got += piece
            if len(got) > limit:
                raise TooMuch(f"the answer is bigger than {limit // 1024 // 1024} MB")
            if time.monotonic() > end:
                raise TooMuch("the answer takes too long")
        headers = [(k, v) for k, v in r.headers.multi_items() if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")]
        return httpx.Response(r.status_code, headers=headers, content=bytes(got), request=r.request)


class Limit:
    """No request is read beyond a size: before anybody is logged in only a form is expected, later a list of numbers at most."""

    def __init__(self, app, most=2_000_000, form=64_000, forms=("/login", "/setup", "/logout")):
        self.app, self.most, self.form, self.forms = app, most, form, forms

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = self.form if scope["path"].startswith(self.forms) else self.most
        said = next((v for k, v in scope["headers"] if k == b"content-length"), b"0")
        if not said.isdigit() or int(said[:20]) > limit:
            return await self.refuse(send)
        n, over, answered, whole = 0, False, False, False

        end = time.monotonic() + BODY

        async def counted():
            nonlocal n, over, whole
            try:
                message = await (receive() if whole else asyncio.wait_for(receive(), max(0, end - time.monotonic())))
            except asyncio.TimeoutError:
                over = 408
                raise HTTPException(408) from None
            whole = not message.get("more_body")
            n += len(message.get("body") or b"")
            if n > limit:       # no length was given, or a wrong one
                over = True
                raise HTTPException(413)
            return message

        async def sent(message):
            nonlocal answered
            answered = True
            await send(message)
        try:
            await self.app(scope, counted, sent)
        except Exception:       # the layers in between wrap it into something else
            if not over or answered:
                raise
            await self.refuse(send, 408 if over == 408 else 413)

    @staticmethod
    async def refuse(send, status=413):
        await send({"type": "http.response.start", "status": status, "headers": [(b"content-type", b"text/plain"), (b"connection", b"close")]})
        await send({"type": "http.response.body", "body": b"too slow" if status == 408 else b"too large"})
