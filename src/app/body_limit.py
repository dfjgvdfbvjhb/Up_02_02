from __future__ import annotations

from tempfile import SpooledTemporaryFile


class UploadBodyLimit:
    """Limit the entire upload request before passing it to the multipart parser."""

    def __init__(self, app, limit: int, reject):
        self.app = app
        self.limit = limit
        self.reject = reject

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or scope["path"].rstrip("/") != "/api/files/upload"
        ):
            await self.app(scope, receive, send)
            return

        for name, value in scope["headers"]:
            if name == b"content-length" and value.isdigit() and int(value) > self.limit:
                await self.reject(scope, receive, send)
                return

        with SpooledTemporaryFile(max_size=256 * 1024) as body:
            size = 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                size += len(chunk)
                if size > self.limit:
                    await self.reject(scope, receive, send)
                    return
                body.write(chunk)
                if not message.get("more_body", False):
                    break
            body.seek(0)
            await self.app(scope, self.replay(body, receive, size), send)

    @staticmethod
    def replay(body, receive, size):
        async def next_message():
            nonlocal finished
            if finished:
                return await receive()
            chunk = body.read(64 * 1024)
            finished = body.tell() >= size
            return {"type": "http.request", "body": chunk, "more_body": not finished}

        finished = False
        return next_message
