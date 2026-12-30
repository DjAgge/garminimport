# Scheduled Garmin API monitor on Mistral Studio

Runs the Garmin API monitor (`tools/api_monitor.py --probe-set public,docs`)
daily on Mistral Studio instead of GitHub Actions: an agent reviews detected
changes itself and reacts (baseline PR or issue). Pattern: Mistral's
[private repository cleanup agent](https://docs.mistral.ai/studio/agents/examples/private-repository-cleanup-agent).

## Architecture

```
Schedule (daily 06:00 UTC)
  → workflow "garmin-monitor-daily"   (studio/client, managed workflow deployment)
      → session of agent "garmin-api-monitor-agent"  (studio/agent, managed agent deployment)
          → MistralSandbox: clone DjAgge/garminimport, run tools/api_monitor.py,
            investigate changes, open PR/issue via the GitHubBinding
```

- **Identity:** the schedule runs as the deployment (no OBO). Following the
  reference example, the workflow activity authenticates with a **user API
  key** from the workspace secret `SCHEDULED_AGENT_API_KEY`; Sandbox Proxy
  then uses *that user's* GitHub connector for the agent's `GitHubBinding`.
  The agent deployment must therefore be **hardened**.
- **Merge boundary (deterministic):** the agent may merge only through
  `studio/agent/scripts/merge_guard.py`, which merges exclusively PRs that
  change `tools/docs_baseline.json` and/or `CHANGELOG.md`, are not drafts,
  are mergeable and have all CI checks green. Everything else stays open for
  the repository owner. The guard fails closed.

## Prerequisites (once, in Mistral Studio)

1. **Plan:** managed deployments need pay-as-you-go or Enterprise.
2. **Roles:** the deploying user needs a workspace role with Workflows access
   (e.g. Developer) and `cloud_user` (for the MistralSandbox).
3. **GitHub:** the Mistral GitHub App is installed on `DjAgge/garminimport`
   and GitHub is connected in Studio; the connecting account can clone, push
   branches and open PRs on the repository.
4. **Workspace secret `SCHEDULED_AGENT_API_KEY`:** a *user* API key whose user
   has the GitHub connector configured (the existing user-scope GitHub
   credential is sufficient; no separate workspace GitHub credential needed).

## Deploy

```bash
# 1. Agent (from studio/agent, after committing and pushing):
cd studio/agent
mistral agents deploy . --name garmin-api-monitor-agent --hardened

# 2. Workflow worker: create a managed workflow deployment from this
#    repository (branch master), dockerfile path studio/client/Dockerfile,
#    and bind the workspace secret SCHEDULED_AGENT_API_KEY to the
#    environment variable of the same name.

# 3. Run both once manually and check the report ("NO CHANGE" expected),
#    then create the daily schedule (cron "0 6 * * *", UTC, overlap skip,
#    catchup window 1 h) for workflow "garmin-monitor-daily".
```

The former weekly GitHub Actions workflow and the monitor invocation in
`tools/run_daily.sh` were removed after stable Studio runs. `tools/api_monitor.py`
remains required by the agent. The schedule covers `public,docs`; authenticated
`auth` probes are manual only.

## Local development

```bash
cd studio/agent && uv sync && uv run pytest          # merge guard unit tests
cd studio/client && uv sync && uv run pytest         # task classification tests
# Manual end-to-end run against the deployed agent (needs MISTRAL_API_KEY):
cd studio/client && uv run python run_monitor.py --job my-test
```
