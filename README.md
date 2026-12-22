# Bus Alerts Automation

A Python automation system that monitors real-time NYC bus arrivals and sends notifications to an Android phone. The project uses the MTA Bus Time API, Flask, PostgreSQL, and Render.

## Features

- Monitors **B41** (preferred route) and **B100** (alternative route).
- Sends an initial notification with the next B41's ETA.
- Sends another alert when B41 is three or fewer stops away.
- Checks B100 when B41 is more than 15 minutes away or predictions are unavailable.
- Prevents duplicate proximity notifications.
- Allows users to edit their weekly departure schedule through a Flask webpage.
- Runs automatically through a Render Cron Job.

## Project Structure

| File | Purpose |
|---|---|
| `bus_automation.py` | Retrieves MTA data, processes predictions, and sends notifications |
| `run_render.py` | Reads the schedule and starts monitoring on Render |
| `app.py` | Flask webpage for managing the weekly schedule |
| `database.py` | PostgreSQL connection and schedule management |
| `config.json` | Route information, stop IDs, and monitoring settings |
| `requirements.txt` | Python dependencies |

## How It Works

1. Render triggers the Cron Job according to its UTC schedule.
2. `run_render.py` retrieves the weekly departure schedule from PostgreSQL.
3. `bus_automation.py` monitors B41 during a 15-minute window.
4. The program processes MTA predictions and determines whether to send a B41 or B100 alert.
5. ntfy delivers the notification to an Android phone.

The program uses New York local time for departures and aims to poll the MTA API every two seconds, plus request processing time.

## Technologies

Python, Flask, PostgreSQL, MTA Bus Time API, requests, ntfy, Render, and Conda.

## Local Setup

```bash
git clone https://github.com/Aghumman/bus_alerts_automation.git
cd bus_alerts_automation

conda create -n bus_alarm python=3.11
conda activate bus_alarm
pip install -r requirements.txt
```

Create a `.env` file:

```env
MTA_API_KEY=your_api_key
NTFY_TOPIC=your_ntfy_topic
DATABASE_URL=your_postgresql_connection_url
```

Configure your bus routes and stop IDs in `config.json`. 

## Running Locally

**Simulation:**
```bash
python bus_automation.py --simulate
```

**Live monitoring using JSON:**
```bash
python bus_automation.py --live
```

**Test ntfy notification:**
```bash
python bus_automation.py --test-notification
```

**Database-driven monitoring:**
```bash
SCHEDULE_SOURCE=postgres python run_render.py
```

Monitoring only starts within the configured scheduling window.

## Render Deployment

The system is deployed using **three Render resources** connected to the same GitHub repository.

### 1. PostgreSQL Database

The hosted database stores the weekly departure schedule.

Database table:

```sql
CREATE TABLE IF NOT EXISTS departure_schedule (
    day_of_week VARCHAR(10) PRIMARY KEY,
    departure_time TIME
);
```

Both the Web Service and Cron Job connect through the `DATABASE_URL` environment variable.

For Render services in the same region, use the **Internal Database URL**. For local connections from a Mac, use the External Database URL.

### 2. Flask Web Service

Hosts the webpage used to view and update departure times.

| Setting | Configuration |
|---|---|
| Service Type | Web Service |
| Runtime | Python 3 |
| Branch | `main` |
| Region | Virginia (US East) |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `gunicorn app:app` |
| Environment Variable | `DATABASE_URL` |

Deployed webpage:

https://bus-alerts-automation.onrender.com

The Flask application uses `database.py` to read and update PostgreSQL records. Changes to the schedule are saved directly to the database without requiring a Git commit or redeployment.

### 3. Render Cron Job

Automatically launches the bus monitoring script.

| Setting | Configuration |
|---|---|
| Service Type | Cron Job |
| Runtime | Python 3 |
| Branch | `main` |
| Region | Virginia (US East) |
| Build Command | `pip install -r requirements.txt` |
| Command | `python run_render.py` |
| Compute | 0.5 CPU / 512 MB RAM |

**Required environment variables:**

| Variable | Purpose |
|---|---|
| `MTA_API_KEY` | Authentication for MTA Bus Time |
| `NTFY_TOPIC` | ntfy notification destination |
| `DATABASE_URL` | Hosted PostgreSQL connection |
| `SCHEDULE_SOURCE=postgres` | Enables database-driven scheduling |

**Scheduling behavior:**

- Render triggers Cron Jobs using UTC.
- `run_render.py` retrieves the latest weekly departure times from PostgreSQL.
- The script compares the schedule against `America/New_York`.
- If the current time is within the permitted startup window, monitoring begins.
- `bus_automation.py` monitors for up to 15 minutes and then exits.
- The Cron Job must be configured to trigger near potential departure times. Database changes do not automatically update Render's cron expression.

The deployed Cron Job has been tested successfully and sends notifications to Android through ntfy. An approximately one-minute startup delay has been observed.

## Current Status

**Working:** Flask schedule editor, PostgreSQL integration, Render scheduling, MTA API monitoring, and ntfy notifications.

**Future improvements:** Reliable spoken notifications, webpage authentication, notification history, improved scheduling flexibility, and duplicate-run protection.
