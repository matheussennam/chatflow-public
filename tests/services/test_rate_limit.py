from app.core.ratelimit import InMemoryRateLimiter


def test_allows_within_limit():
    lim = InMemoryRateLimiter(window_seconds=10, max_events=3)
    assert lim.allow("u1") is True
    assert lim.allow("u1") is True
    assert lim.allow("u1") is True


def test_blocks_over_limit():
    lim = InMemoryRateLimiter(window_seconds=10, max_events=2)
    assert lim.allow("u1") is True
    assert lim.allow("u1") is True
    assert lim.allow("u1") is False


def test_separate_keys():
    lim = InMemoryRateLimiter(window_seconds=10, max_events=1)
    assert lim.allow("a") is True
    assert lim.allow("b") is True
    assert lim.allow("a") is False
    assert lim.allow("b") is False
