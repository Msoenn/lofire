from __future__ import annotations

import pytest


@pytest.fixture
def clock():
    from tests.helpers import FakeClock

    return FakeClock()


@pytest.fixture
def cfg():
    from tests.helpers import config

    return config()


@pytest.fixture
def core(cfg, clock):
    from lofire_bridge.core import BridgeCore

    return BridgeCore(cfg, clock=clock)
