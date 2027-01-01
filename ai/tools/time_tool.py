
from datetime import datetime
from zoneinfo import ZoneInfo


def get_current_time():
    """Return the current date and time in India."""

    now = datetime.now(ZoneInfo("Asia/Kolkata"))

    return {
        "date": now.strftime("%Y-%m-%d"),
        "time": now.strftime("%H:%M:%S"),
        "timezone": "Asia/Kolkata",
    }
