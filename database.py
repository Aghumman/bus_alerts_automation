
import os
import psycopg
from datetime import datetime
from dotenv import load_dotenv

load_dotenv()

DAYS = [
    "Monday", "Tuesday", "Wednesday",
    "Thursday", "Friday", "Saturday", "Sunday"
]


def get_connection():
    return psycopg.connect(os.environ["DATABASE_URL"])


def get_schedule():
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT day_of_week, departure_time
                FROM departure_schedule
            """)
            rows = cursor.fetchall()

    stored = {
        day: value.strftime("%H:%M") if value else None
        for day, value in rows
    }

    return {day: stored.get(day) for day in DAYS}


def update_schedule(new_schedule):
    # Validate all times before updating anything
    for day in DAYS:
        value = new_schedule.get(day)

        if value:
            datetime.strptime(value, "%H:%M")

    with get_connection() as conn:
        with conn.cursor() as cursor:
            for day in DAYS:
                cursor.execute("""
                    INSERT INTO departure_schedule
                        (day_of_week, departure_time)
                    VALUES (%s, %s)
                    ON CONFLICT (day_of_week)
                    DO UPDATE SET
                        departure_time = EXCLUDED.departure_time
                """, (day, new_schedule.get(day)))
