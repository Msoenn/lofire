"""Console entry point for lofire-bridge."""

from __future__ import annotations

import logging
import sys

from .config import Config
from .mqtt_service import BridgeService


def main() -> int:
    try:
        config = Config.from_env()
    except ValueError as exc:
        print(f"lofire-bridge: configuration error: {exc}", file=sys.stderr)
        return 2

    logging.basicConfig(
        level=getattr(logging, config.log_level, logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        BridgeService(config).run()
    except Exception:
        logging.getLogger(__name__).exception("Bridge stopped unexpectedly")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
