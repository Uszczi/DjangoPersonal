"""Run the event relay (``just relay``); refuses to start without ``TEMPORAL_ADDRESS``."""

import asyncio

from personal.log_config import configure_logging
from personal.settings import Settings
from personal.wiring import TemporalNotConfigured

from .relay import run

configure_logging()
try:
    asyncio.run(run(Settings()))
except TemporalNotConfigured as error:
    raise SystemExit(str(error)) from error
