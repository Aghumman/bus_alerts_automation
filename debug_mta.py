
import os
import json
import requests

from dotenv import load_dotenv
from bus_automation import load_config, as_list

# =====================================
# 1. LOAD CONFIGURATION
# =====================================

load_dotenv()

config = load_config()

API_URL = "https://bustime.mta.info/api/siri/stop-monitoring.json"

# =====================================
# 2. REQUEST LIVE MTA DATA
# =====================================

params = {
    "key": os.environ["MTA_API_KEY"],
    "version": 2,
    "OperatorRef": "MTA",
    "MonitoringRef": config["stop_id"],
    "MaximumStopVisits": 20
}

response = requests.get(
    API_URL,
    params=params,
    timeout=15
)

response.raise_for_status()

data = response.json()

# =====================================
# 3. EXTRACT API RESPONSE
# =====================================

deliveries = as_list(
    data.get("Siri", {})
        .get("ServiceDelivery", {})
        .get("StopMonitoringDelivery")
)

print("Configured route:", config["line_ref"])
print("Configured stop:", config["stop_id"])
print("Configured direction:", config["direction_ref"])

print("\nNumber of deliveries:", len(deliveries))

# =====================================
# 4. INSPECT BUS DATA
# =====================================

total = 0

for delivery in deliveries:

    error = delivery.get("ErrorCondition")

    if error:
        print("\nMTA API Error:", error)

    visits = as_list(
        delivery.get("MonitoredStopVisit")
    )

    for visit in visits:

        journey = visit.get(
            "MonitoredVehicleJourney", {}
        )

        call = journey.get("MonitoredCall") or {}

        distances = (
            (call.get("Extensions") or {})
            .get("Distances") or {}
        )

        total += 1

        print("\n========================")
        print("BUS", total)
        print("========================")

        print("Route:", journey.get("LineRef"))
        print("Direction:", journey.get("DirectionRef"))
        print("Vehicle ID:", journey.get("VehicleRef"))
        print("Stops away:", distances.get("StopsFromCall"))
        print("ETA:", call.get("ExpectedArrivalTime"))

        # Print the complete MonitoredCall object
        # to locate the StopsFromCall field.

        print("\nMONITORED CALL STRUCTURE:")

        print(
            json.dumps(
                call,
                indent=2
            )
        )

# =====================================
# 5. SUMMARY
# =====================================

print("\n========================")
print("DEBUGGING SUMMARY")
print("========================")

print("Total buses returned:", total)
print("Configured route:", config["line_ref"])
print("Configured stop:", config["stop_id"])

if total == 0:
    print("No bus predictions returned by the API.")
else:
    print("API returned bus predictions successfully.")

print("\nDebugging completed.")
