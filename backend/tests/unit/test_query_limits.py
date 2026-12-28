from inciso.answering.api.limits import SWEEP_THRESHOLD, ConcurrencyLimit, RateLimiter


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_lets_through_up_to_the_limit_and_then_says_how_long_to_wait() -> None:
    clock = FakeClock()
    limiter = RateLimiter(2, 600, clock)

    assert limiter.acquire("1.2.3.4") is None
    clock.now += 100
    assert limiter.acquire("1.2.3.4") is None
    clock.now += 50

    assert limiter.acquire("1.2.3.4") == 450


def test_the_window_slides_and_frees_a_place() -> None:
    clock = FakeClock()
    limiter = RateLimiter(1, 600, clock)
    limiter.acquire("1.2.3.4")

    clock.now += 599.5
    assert limiter.acquire("1.2.3.4") == 1
    clock.now += 0.5

    assert limiter.acquire("1.2.3.4") is None


def test_a_rejected_query_does_not_count() -> None:
    clock = FakeClock()
    limiter = RateLimiter(1, 600, clock)
    limiter.acquire("1.2.3.4")
    clock.now += 300
    limiter.acquire("1.2.3.4")

    clock.now += 300

    assert limiter.acquire("1.2.3.4") is None


def test_each_client_has_its_own_limit() -> None:
    limiter = RateLimiter(1, 600, FakeClock())
    limiter.acquire("1.2.3.4")

    assert limiter.acquire("5.6.7.8") is None
    assert limiter.acquire("1.2.3.4") is not None


def test_forgets_the_clients_without_recent_queries() -> None:
    clock = FakeClock()
    limiter = RateLimiter(1, 600, clock)
    for n in range(SWEEP_THRESHOLD):
        limiter.acquire(f"cliente-{n}")
    clock.now += 600

    limiter.acquire("nuevo")

    assert limiter.tracked_clients() == 1


def test_the_concurrency_limit_rejects_when_full_and_frees_on_release() -> None:
    limit = ConcurrencyLimit(2)

    assert limit.try_acquire()
    assert limit.try_acquire()
    assert not limit.try_acquire()
    limit.release()

    assert limit.try_acquire()
    assert limit.active == 2
