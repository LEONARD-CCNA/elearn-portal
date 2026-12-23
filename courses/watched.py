"""Which parts of a video someone has watched, as a tidy list of [from, to] seconds."""


def add(spans, start, end):
    """Adds a stretch and joins it to any it touches. Watching one part twice counts once."""
    merged = []
    for a, b in sorted([*spans, [start, end]]):
        if merged and a <= merged[-1][1] + 0.5:  # players report in steps, so half-second gaps are not real
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return merged


def seconds(spans):
    return sum(b - a for a, b in spans)
