import pytest

import parsing


@pytest.fixture(autouse=True)
async def reset_runtime_state():
    await parsing.reset_runtime_state()
    yield
    await parsing.reset_runtime_state()
