"""Reads how long an MP4 video lasts, from the file itself, without any outside program."""

import struct


class NotMp4(ValueError):
    pass


def boxes(f, end):
    """Yields (name, start of its contents, end) for each box up to `end`."""
    while f.tell() + 8 <= end:
        start = f.tell()
        size, name = struct.unpack(">I4s", f.read(8))
        if size == 1:  # a size too big for 32 bits follows
            size = struct.unpack(">Q", f.read(8))[0]
        elif size == 0:  # runs to the end of the file
            size = end - start
        if size < 8 or start + size > end:
            raise NotMp4("The video file is damaged or cut short.")
        yield name, f.tell(), start + size
        f.seek(start + size)


def duration(f):
    """Seconds of video in an open file, or NotMp4."""
    f.seek(0, 2)
    size = f.tell()
    f.seek(4)
    if f.read(4) != b"ftyp":
        f.seek(0)
        raise NotMp4("Upload the video as an MP4 file.")
    f.seek(0)
    try:
        for name, _, end in boxes(f, size):
            if name == b"moov":
                for inner, start, _ in boxes(f, end):
                    if inner == b"mvhd":
                        f.seek(start)
                        version = f.read(4)[0]
                        f.seek(start + (20 if version == 1 else 12))
                        scale, length = struct.unpack(">IQ" if version == 1 else ">II", f.read(12 if version == 1 else 8))
                        if scale and length:
                            return length / scale
    except (struct.error, IndexError) as e:
        raise NotMp4("The video file is damaged or cut short.") from e
    finally:
        f.seek(0)
    raise NotMp4("The video file does not say how long it is.")
