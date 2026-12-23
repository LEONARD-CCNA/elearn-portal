"""Sends part of a file, which is what lets a player skip around in a video and carry on after a break."""

import re

from django.http import HttpResponse, StreamingHttpResponse

CHUNK = 256 * 1024


def chunks(file, start, length):
    with file:
        file.seek(start)
        while length > 0:
            data = file.read(min(CHUNK, length))
            if not data:
                return
            length -= len(data)
            yield data


def serve_range(request, field, content_type="video/mp4"):
    size = field.size
    start, end, status = 0, size - 1, 200
    match = re.fullmatch(r"bytes=(\d*)-(\d*)", request.headers.get("Range", ""))
    if match and any(match.groups()):
        first, last = match.groups()
        if first:
            start = int(first)
            end = min(int(last), size - 1) if last else size - 1
        else:  # "bytes=-500" asks for the last 500
            start = max(size - int(last), 0)
        if start > end or start >= size:
            return HttpResponse(status=416, headers={"Content-Range": f"bytes */{size}"})
        status = 206
    length = end - start + 1
    body = b"" if request.method == "HEAD" else chunks(field.storage.open(field.name, "rb"), start, length)
    response = (HttpResponse if request.method == "HEAD" else StreamingHttpResponse)(body, status=status, content_type=content_type)
    response["Accept-Ranges"] = "bytes"
    response["Content-Length"] = length
    response["Cache-Control"] = "private, max-age=3600"
    if status == 206:
        response["Content-Range"] = f"bytes {start}-{end}/{size}"
    return response
