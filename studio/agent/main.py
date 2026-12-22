"""Agent definition for the scheduled Garmin API monitor.

Deploy with: mistral agents deploy . --name garmin-api-monitor-agent --hardened
(hardened, because Sandbox Proxy acts as the user who starts the session and
uses that user's GitHub connector for the GitHubBinding below).
"""

from pathlib import Path

from mistralai import agents

PROJECT_DIR = Path(__file__).resolve().parent

AGENT_NAME = "garmin-api-monitor-agent"
REPOSITORY = "DjAgge/garminimport"

agent = agents.Agent(
    model="mistral-large-4",
    name=AGENT_NAME,
    instructions=(PROJECT_DIR / "instructions.md").read_text(encoding="utf-8"),
    environment=agents.MistralSandbox(
        # The monitor fetches Garmin pages and PyPI; the GitHubBinding below
        # injects the GitHub token into the sandbox's GitHub traffic, so the
        # sandbox never sees the credential itself.
        network=agents.Network.all(),
        header_bindings=(agents.GitHubBinding(repos=(REPOSITORY,)),),
    ),
    max_iterations=60,
    temperature=0.1,
)
