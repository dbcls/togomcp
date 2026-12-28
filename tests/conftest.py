import pytest




@pytest.fixture(scope="session")
def live():
    """Run a coroutine for the opt-in live tests, all on ONE event loop.

    The shared SPARQL client's pooled connections belong to the loop that opened them, so
    a new loop per test, class or file fails with "Event loop is closed".
    """
    import asyncio

    with asyncio.Runner() as runner:
        yield runner.run
