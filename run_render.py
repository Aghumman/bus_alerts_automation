
import os
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from bus_automation import load_config, monitor_buses

TZ = ZoneInfo("America/New_York")


def main():
    logging.basicConfig(level=logging.INFO)

    config = load_config()

    # Use JSON for now; PostgreSQL can be used later.
    source = os.getenv("SCHEDULE_SOURCE", "json")

    if source == "postgres":
        from database import get_schedule
        config["schedule"] = get_schedule()

    now = datetime.now(TZ)
    today = now.strftime("%A")

    departure = config["schedule"].get(today)

    if not departure:
        print("No departure scheduled today.")
        return

    departure_time = datetime.strptime(
        departure, "%H:%M"
    ).time()

    scheduled_start = datetime.combine(
        now.date(),
        departure_time,
        tzinfo=TZ
    )

    seconds_since_start = (
        now - scheduled_start
    ).total_seconds()

    # Start monitoring only during the first
    # minute of the scheduled departure.
    if not (0 <= seconds_since_start < 60):
        print("Not scheduled to start right now.")
        return

    print("Starting scheduled bus monitoring.")
    monitor_buses(config)


if __name__ == "__main__":
    main()
