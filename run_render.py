
import os
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from bus_automation import (
    load_config,
    monitor_buses,
    monitoring_window
)

TZ = ZoneInfo("America/New_York")


def main():
    logging.basicConfig(level=logging.INFO)

    config = load_config()

    # Retrieve schedule from PostgreSQL
    if os.getenv("SCHEDULE_SOURCE") == "postgres":
        from database import get_schedule
        config["schedule"] = get_schedule()

    now = datetime.now(TZ)
    window = monitoring_window(config, now)

    if window is None:
        print("No monitoring scheduled today.")
        return

    start, end = window

    seconds_since_start = (now - start).total_seconds()

    # Allow Render to start up to 3 minutes late
    if not (0 <= seconds_since_start < 180):
        print("Not scheduled to start right now.")
        return

    if now >= end:
        print("Monitoring window has ended.")
        return

    print("Starting scheduled bus monitoring.")
    monitor_buses(config)


if __name__ == "__main__":
    main()
