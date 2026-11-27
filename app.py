
from flask import Flask, request, redirect, render_template_string
from database import DAYS, get_schedule, update_schedule

app = Flask(__name__)

HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Bus Alarm Schedule</title>
</head>
<body>

<h2>Bus Alarm Schedule</h2>

<form method="POST">

    {% for day in days %}
        <p>
            <label>{{ day }}</label>
            <input
                type="time"
                name="{{ day }}"
                value="{{ schedule[day] or '' }}"
            >
        </p>
    {% endfor %}

    <p>Leave blank to disable a day.</p>

    <button type="submit">Save Schedule</button>

</form>

</body>
</html>
"""


@app.route("/", methods=["GET", "POST"])
def home():
    if request.method == "POST":
        new_schedule = {
            day: request.form.get(day) or None
            for day in DAYS
        }

        update_schedule(new_schedule)
        return redirect("/")

    return render_template_string(
        HTML,
        days=DAYS,
        schedule=get_schedule()
    )


if __name__ == "__main__":
    app.run(debug=False)
