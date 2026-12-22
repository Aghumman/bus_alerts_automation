import argparse
import json
import logging
import os
import time

from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
from dotenv import load_dotenv

import requests

load_dotenv()

# SYSTEM CONFIGURATION


TZ = ZoneInfo("America/New_York")

API_URL = "https://bustime.mta.info/api/siri/stop-monitoring.json"

CONFIG_FILE = Path(__file__).with_name("config.json")


def load_config():
    with open(CONFIG_FILE, "r", encoding="utf-8") as file:
        config = json.load(file)

    return config

# WEEKLY MONITORING SCHEDULE


def monitoring_window(config, now):

    today = now.strftime("%A")
    departure_time = config["schedule"].get(today)

    if departure_time is None:
        return None

    departure = datetime.strptime(
        departure_time, "%H:%M"
    ).time()

    start = datetime.combine(
        now.date(), departure, tzinfo=TZ
    )

    end = start + timedelta(
        minutes=config["window_minutes"]
    )

    return start, end

# RETRIEVE REAL-TIME MTA DATA


def fetch_bus_data(config):

    api_key = os.environ["MTA_API_KEY"]

    params = {
        "key": api_key,
        "version": 2,
        "OperatorRef": "MTA",
        "MonitoringRef": config["stop_id"],
        "LineRef": config["line_ref"],
        "MaximumStopVisits": 20
    }

    if config.get("direction_ref") is not None:
        params["DirectionRef"] = config["direction_ref"]

    response = requests.get(
        API_URL,
        params=params,
        timeout=12
    )

    response.raise_for_status()

    return response.json()

# EXTRACT AND FILTER BUS DATA

def as_list(value):

    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def process_bus_data(data, config):

    buses = []

    deliveries = as_list(
        data["Siri"]["ServiceDelivery"]["StopMonitoringDelivery"]
    )

    for delivery in deliveries:

        if delivery.get("ErrorCondition"):
          error = delivery["ErrorCondition"]
          raise ValueError(f"MTA API error: {error}")

        visits = as_list(
            delivery.get("MonitoredStopVisit")
        )

        for visit in visits:

            journey = visit.get(
                "MonitoredVehicleJourney", {}
            )

            call = journey.get("MonitoredCall") or {}

            
            vehicle_id = journey.get("VehicleRef")
            route = journey.get("LineRef")
            direction = journey.get("DirectionRef")

            # Extract the number of stops directly from MonitoredCall
            stops_away = call.get("NumberOfStopsAway")

            # Extract the expected arrival time
            arrival = call.get("ExpectedArrivalTime")


            if route != config["line_ref"]:
                continue

            if (
                config.get("direction_ref") is not None
                and str(direction) != str(config["direction_ref"])
            ):
                continue

            if not vehicle_id or not arrival:
                continue

            if stops_away is None:
                continue

            try:
                eta = datetime.fromisoformat(
                    arrival.replace("Z", "+00:00")
                ).astimezone(TZ)

                stops_away = int(stops_away)

            except (ValueError, TypeError):
                continue

            if stops_away < 0:
                continue

            if eta < datetime.now(TZ):
                continue

            buses.append({
                "vehicle_id": str(vehicle_id),
                "stops": stops_away,
                "eta": eta
            })

    buses.sort(key=lambda bus: bus["eta"])

    # Keep one prediction per vehicle
    unique_buses = {}

    for bus in buses:
        unique_buses.setdefault(
            bus["vehicle_id"], bus
        )

    return list(unique_buses.values())


# SEND NOTIFICATIONS

def send_notification(
    title, message, priority="high", dry_run=False
):

    if dry_run:
        print(f"ALERT: {title}")
        print(message)
        return

    topic = os.environ["NTFY_TOPIC"]

    server = os.environ.get(
        "NTFY_SERVER", "https://ntfy.sh"
    ).rstrip("/")

    headers = {
        "Title": title,
        "Priority": priority
    }

    token = os.environ.get("NTFY_TOKEN")

    if token:
        headers["Authorization"] = f"Bearer {token}"

    response = requests.post(
        f"{server}/{topic}",
        data=message.encode("utf-8"),
        headers=headers,
        timeout=12
    )

    response.raise_for_status()

# BUS ARRIVAL NOTIFICATION LOGIC

def check_arrivals(
    buses, config, monitoring_end,
    notified_buses, delay_sent,
    dry_run=False
):

    for index, bus in enumerate(buses):

        vehicle_id = bus["vehicle_id"]
        stops = bus["stops"]

        if (
            stops <= config["alert_at_stops"]
            and vehicle_id not in notified_buses
        ):

            following_bus = (
                buses[index + 1]
                if index + 1 < len(buses)
                else None
            )

            next_arrival = (
                following_bus["eta"].strftime("%I:%M %p")
                if following_bus
                else "Unavailable"
            )

            message = (
                f"{config['route_label']} is "
                f"{stops} stops away!\n"
                f"Estimated arrival: "
                f"{bus['eta']:%I:%M %p}\n"
                f"Following bus: {next_arrival}"
            )

            try:
                send_notification(
                    "Bus Approaching",
                    message,
                    dry_run=dry_run
                )

                notified_buses.add(vehicle_id)

                logging.info(
                    "Notification sent for %s",
                    vehicle_id
                )

            except requests.RequestException:
                logging.exception(
                    "Notification failed"
                )

    # Check for delayed buses
    if buses and not delay_sent:

        if buses[0]["eta"] > monitoring_end:

            message = (
                f"No {config['route_label']} is currently "
                f"predicted before "
                f"{monitoring_end:%I:%M %p}.\n"
                f"Next bus: {buses[0]['eta']:%I:%M %p}"
            )

            try:
                send_notification(
                    "Bus Delay Alert",
                    message,
                    priority="urgent",
                    dry_run=dry_run
                )

                delay_sent = True

            except requests.RequestException:
                logging.exception(
                    "Delay alert failed"
                )

    return delay_sent


# AUTOMATIC MONITORING LOOP


def get_buses(config, route_name):
    # Load the saved configuration for this route
    route_config = {
        **config,
        **config["routes"][route_name]
    }

    # Retrieve and process MTA predictions
    data = fetch_bus_data(route_config)
    return process_bus_data(data, route_config)


def monitor_buses(config):
    now = datetime.now(TZ)
    window = monitoring_window(config, now)

    if window is None:
        print("No monitoring scheduled today.")
        return

    start, end = window

    if not (start <= now < end):
        print("Outside monitoring window.")
        return

    notified_b41 = set()
    backup_alert_sent = False
    startup_alert_sent = False

    print("Monitoring B41 every 2 seconds...")

    while datetime.now(TZ) < end:

        try:
            now = datetime.now(TZ)

            # 1. Retrieve B41 predictions
            b41_buses = get_buses(config, "B41")

            print(
                f"{now:%I:%M:%S %p} - "
                f"{len(b41_buses)} B41 buses found"
            )

            # Send an initial B41 arrival update
            if b41_buses and not startup_alert_sent:

                next_b41 = b41_buses[0]

                message = (
                    f"Next B41 arrives at "
                    f"{next_b41['eta']:%I:%M %p}. "
                    f"Currently {next_b41['stops']} stops away."
                )

                send_notification(
                    "B41 Arrival Update",
                    message,
                    priority="high"
                )

                startup_alert_sent = True

            # 2. Alert when a B41 is 3 stops away
            for index, bus in enumerate(b41_buses):

                vehicle_id = bus["vehicle_id"]

                if (
                    bus["stops"] <= 3
                    and vehicle_id not in notified_b41
                ):

                    following = (
                        b41_buses[index + 1]
                        if index + 1 < len(b41_buses)
                        else None
                    )

                    next_eta = (
                        following["eta"].strftime("%I:%M %p")
                        if following
                        else "Unavailable"
                    )

                    message = (f"B41 is {bus['stops']} stops away. "
                               f"Estimated arrival: {bus['eta']:%I:%M %p}. "
                               f"The following B41 arrives at {next_eta}."
                               )

                    send_notification("B41 Approaching",
                                      message,
                                      priority="high"
                                      )

                    notified_b41.add(vehicle_id)

            # 3. Check whether a B41 is due
            # within the next 15 minutes
            if b41_buses:

                next_b41 = b41_buses[0]
                threshold = now + timedelta(minutes=15)

                if next_b41["eta"] > threshold:

                    if not backup_alert_sent:

                        # 4. Retrieve B100 predictions
                        b100_buses = get_buses(
                            config, "B100"
                        )

                        if b100_buses:
                            next_b100 = b100_buses[0]
                            b100_eta = (
                                f"{next_b100['eta']:%I:%M %p}"
                            )
                        else:
                            b100_eta = "Unavailable"

                        message = (
                            "No B41 is currently predicted "
                            "within 15 minutes.\n"
                            f"Next B41: "
                            f"{next_b41['eta']:%I:%M %p}\n"
                            f"Next B100: {b100_eta}"
                        )

                        send_notification(
                            "Consider Taking B100",
                            message,
                            priority="high"
                        )

                        backup_alert_sent = True

                else:
                    # B41 is arriving within 15 minutes
                    # Reset the B100 notification tracker
                    backup_alert_sent = False

            else:
                # No B41 predictions available
                logging.warning(
                    "No B41 predictions available. Checking B100..."
                )

                if not backup_alert_sent:

                    b100_buses = get_buses(config, "B100")

                    if b100_buses:
                        next_b100 = b100_buses[0]
                        b100_eta = (
                            f"{next_b100['eta']:%I:%M %p}"
                        )
                    else:
                        b100_eta = "Unavailable"

                    message = (
                        "B41 arrival predictions are currently unavailable. "
                        f"Next B100: {b100_eta}."
                    )

                    send_notification(
                        "B100 Alternative",
                        message,
                        priority="high"
                    )

                    backup_alert_sent = True


        except (
            requests.RequestException,
            KeyError,
            ValueError,
            TypeError
        ) as error:

            logging.error(
                "Monitoring error: %s", error
            )

        # 5. Wait 2 seconds before checking again
        remaining = (
            end - datetime.now(TZ)
        ).total_seconds()

        if remaining > 0:
            time.sleep(min(2, remaining))

    print("Monitoring window ended.")


# 8. SIMULATION / TESTING

def simulate(config):
    # Load B41 configuration
    config = {
        **config,
        **config["routes"]["B41"]
    }

    now = datetime(
        2026, 11, 23, 8, 4, tzinfo=TZ
    )

    end = now + timedelta(minutes=11)

    buses = [
        {
            "vehicle_id": "BUS001",
            "stops": 3,
            "eta": now + timedelta(minutes=5)
        },
        {
            "vehicle_id": "BUS002",
            "stops": 8,
            "eta": now + timedelta(minutes=18)
        }
    ]

    notified_buses = set()
    delay_sent = False

    print("Starting simulated bus monitoring.")

    delay_sent = check_arrivals(
        buses,
        config,
        end,
        notified_buses,
        delay_sent,
        dry_run=True
    )

    print("\nChecking the same buses again...")

    check_arrivals(
        buses,
        config,
        end,
        notified_buses,
        delay_sent,
        dry_run=True
    )

    assert notified_buses == {"BUS001"}

    print("\nSimulation successful!")
    print("Duplicate notification prevented.")


#MAIN PROGRAM

def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--simulate", action="store_true"
    )

    parser.add_argument(
        "--live", action="store_true"
    )

    parser.add_argument(
        "--test-notification", action="store_true"
    )

    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO)

    config = load_config()

    if args.simulate:
        simulate(config)

    elif args.test_notification:
        send_notification(
            "Bus Alarm Test",
            "Your Android notification is working!"
        )

    elif args.live:
        monitor_buses(config)

    else:
        print(
            "Choose --simulate, --live, "
            "or --test-notification"
        )


if __name__ == "__main__":
    main()
