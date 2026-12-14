"""Optional per-installation settings. Never commit the live configuration."""
import json
from pathlib import Path
from zoneinfo import ZoneInfo

path = Path(__file__).with_name("mochi.local.json")
settings = json.loads(path.read_text("utf-8")) if path.is_file() else {}
MEMBER_ALIAS = settings.get("member_alias", "").strip().lower()
# None uses the host's local time, including daylight saving transitions.
TIME_ZONE = ZoneInfo(settings["timezone"]) if settings.get("timezone") else None
