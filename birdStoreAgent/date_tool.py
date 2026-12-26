from datetime import datetime
from zoneinfo import ZoneInfo


def get_current_date(timezone: str = "Europe/London") -> dict[str, str]:
  """Returns the current local date, day of the week, and time for store-hours checks."""
  tz = ZoneInfo(timezone)
  now = datetime.now(tz)
  return {
      "date_iso": now.date().isoformat(),
      "day_of_week": now.strftime("%A"),
      "time_24h": now.strftime("%H:%M"),
      "timezone": tz.key,
  }