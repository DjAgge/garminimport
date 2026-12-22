"""Pure helpers of the monitor task: prompt building and report classification.

Deliberately free of third-party imports, so the repository's root pytest
suite (plain `pytest` with only requirements.txt installed) can test them.
"""

from __future__ import annotations

import re
from datetime import date

AGENT_NAME = "garmin-api-monitor-agent"
REPOSITORY = "DjAgge/garminimport"

MAX_TURNS = 4
TURN_TIMEOUT_SECONDS = 45 * 60

CONTINUE_PROMPT = (
    "Continue the monitor run. When you are done, answer with NO CHANGE or with the full "
    "URL(s) of the pull request(s) and/or issue(s) you created, plus a short summary."
)

_URL_RE = re.compile(r"https://github\.com/DjAgge/garminimport/(?:pull|issues)/\d+")


def build_prompt(today: str | None = None) -> str:
    """The task prompt for one monitor run."""
    return (
        f"Run the daily Garmin API monitor for {REPOSITORY} as described in your instructions. "
        f"Today is {today or date.today().isoformat()} (UTC). Use the probe sets public,docs. "
        "If nothing changed, answer with NO CHANGE and stop. Otherwise investigate, react "
        "according to your decision rules and answer with the resulting pull request or issue "
        "URL(s)."
    )


def is_no_change(text: str) -> bool:
    """True when the agent reports that nothing was detected."""
    return "NO CHANGE" in text


def extract_action_urls(text: str) -> list[str]:
    """The pull request / issue URLs of this repository mentioned in the reply."""
    return list(dict.fromkeys(_URL_RE.findall(text)))
