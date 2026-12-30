# Changelog for the Garmin Connect Exporter

This changelog is inspired by [Keep a Changelog](https://keepachangelog.com/en/1.0.0/).

The entries below "Unreleased" (and everything up to 4.1.0) document the changes of this fork
([DjAgge/garminimport](https://github.com/DjAgge/garminimport), developed with the help of an AI coding
agent); the older entries are the history of the upstream repository
[pe-st/garmin-connect-export](https://github.com/pe-st/garmin-connect-export).


## Unreleased

- changed: login to Garmin Connect now uses the modern SSO/OAuth flow with
  browser TLS imitation via [curl_cffi](https://github.com/lexiforest/curl_cffi)
  (new runtime dependency, `pip install curl_cffi`)
- added: support for accounts with multi-factor authentication (MFA); the
  script prompts for the MFA code when Garmin requires one
- added: new option `--health DAYS` to export the daily health data (steps,
  stress, intensity minutes, hydration, sleep score, HRV, weight, daily
  summary, sleep data, body battery) of the last DAYS days as JSON files
- added: import detailed daily sleep data into the Budibase daily rows as
  `sleep_` fields; Garmin time series such as sleep levels and movement are
  preserved as JSON strings; missing columns and fields are added to existing
  tables and rows without overwriting current values, including when using
  explicit table IDs and dual-write targets
- changed: known sleep duration fields are now imported as **decimal hours** in
  `...Hours` columns instead of seconds; the raw JSON export remains unchanged
  and existing `...Seconds` columns in Budibase are retained
- changed: the Python application workflow now also runs for pushes to
  `develop` and pull requests targeting `develop`, in addition to the existing
  `master` and `feature/**` triggers
- changed: error messages for failed login or export requests now include
  Garmin's response body for easier diagnosis
- fixed: fetch the daily summary from Garmin's `usersummary-service/v2/dailysummaries`
  range endpoint — since 2026-10-28 the old per-day v1 endpoint no longer returns the
  flat fields, which left the daily rows in the Budibase import empty;
  `tools/budibase_import.py` now flattens the topic-grouped v2 values and maps the
  well-known fields back to the flat v1 column names
- added: `tools/api_monitor.py` to detect Garmin API changes early: it probes the public
  SSO/property endpoints and — with the cached `--tokenfile` tokens — the connectapi
  endpoints used by the export, checks the JSON response structure against the samples
  in `json/`, and on a detected change (wrong status, HTML instead of JSON, missing
  keys, failed login) exits non-zero and opens a deduplicated GitHub issue
  (`GITHUB_TOKEN`/`GITHUB_REPOSITORY`) or posts the JSON report to
  `MONITOR_WEBHOOK_URL`; it runs before every export on the NAS (`tools/run_daily.sh`)
  and weekly in CI for the public endpoints (`.github/workflows/api-monitor.yml`)
- added: documentation/news monitoring to `tools/api_monitor.py` (`--probe-set docs`): the Garmin
  developer portal and the Garmin Connect Developer Program pages (overview, Activity API, Health
  API, Personal API incl. Swagger/OpenAPI docs, Health SDKs) are hashed and compared against the
  checked-in baseline `tools/docs_baseline.json`, so announced API/documentation changes are
  detected before they break the export; after reviewing a change, run
  `python3 tools/api_monitor.py --probe-set docs --update-docs-baseline` and commit the new baseline;
  the weekly CI workflow now runs `--probe-set public,docs` and the daily NAS run (`all`) includes
  the docs probes too
- changed: the `activity_types`/`event_types` .properties probes of `tools/api_monitor.py` moved
  from the public to the authenticated probe set — without a login session Garmin answers those
  URLs with the sign-in HTML page (HTTP 200), while the export fetches them with the session
  (`gcexport.py`) and still receives the properties file; the weekly public CI run therefore no
  longer flags them
- fixed: the Docker image now also copies `json/` into `/app`, so `tools/api_monitor.py` can
  check the response structure against the sample responses inside the container (previously the
  monitor crashed with a FileNotFoundError in the container, e.g. on `/app/json/activities-list.json`);
  a missing sample file no longer crashes the monitor and only reduces the check to the probe's
  explicit required keys
- added: `tools/budibase_import.py` supports explicit table IDs and an optional direct
  dual-write to a published production app (`BUDIBASE_TABLE_ID`, `BUDIBASE_PROD_APP_ID`
  and `BUDIBASE_PROD_TABLE_ID`), avoiding ambiguous table-name lookups without requiring
  an app publish
- fixed: `tools/budibase_import.py` now exits with an error instead of finishing
  "successfully" without creating a table when the export contains no health rows
  (no `calendarDate` found in the health JSONs); the log now states the target app
  (development vs. published) and the table ID, and warns when `BUDIBASE_APP_ID` is a
  published `app_...` ID, because the table is then created in the published app only
  and is not visible in the builder — use the `app_dev_...` ID from the builder URL
- fixed: `tools/budibase_import.py` now also converts `weight_boneMass` and
  `weight_muscleMass` from grams to kilograms (like `weight_weight` and
  `weight_weightDelta`), so all body mass columns are stored in kg
- fixed: two false positives of `tools/api_monitor.py`: the `activity-list` probe now only requires
  the keys gcexport.py actually reads from a list element (the sample response has ~170 additional
  optional keys that a plain running activity does not have), and `weight-range` accepts any JSON
  answer (a list when weight data exists, an object when there is none); the .properties probes
  now say in their detail that Garmin serves the sign-in page for the /modern assets without a web
  session (the export then falls back to the raw type keys)
- changed: documentation baseline `tools/docs_baseline.json` updated for the revised Garmin Connect
  Personal API FAQ page (`gc-personal-faq`, detected by the weekly monitor on 2026-12-21): Garmin
  added six new FAQ entries (private cloud storage of API key and data, derived performance metrics
  and training recommendations, processing via third-party AI APIs, data retention, rate limits,
  attributes/activities not included in responses); reviewed as no breaking API change, so no
  export code change was needed
- added: `studio/` with a scheduled Garmin API monitor on Mistral Studio (agent + workflow, daily
  schedule): the agent runs `tools/api_monitor.py --probe-set public,docs` in a sandbox, reviews
  detected changes itself and opens baseline PRs or issues; merging is only possible through the
  deterministic `studio/agent/scripts/merge_guard.py` (exclusively `tools/docs_baseline.json` /
  `CHANGELOG.md` PRs with green checks), everything else stays for review; runs parallel to the
  CI monitor until stable
- fixed: the scheduled Studio monitor now derives its default job ID with the deterministic
  `workflow.now()` instead of `date.today()`; the previous call was rejected by the workflow
  sandbox for empty schedule inputs, leaving the first scheduled run stuck and skipping later runs
- changed: removed the legacy daily NAS monitor invocation and weekly GitHub Actions workflow after
  the scheduled Studio monitor became stable; `tools/api_monitor.py` remains in use by the Studio agent
  (`public,docs`) and for manual authenticated checks, eliminating duplicate reports and the NAS
  `.properties` HTML warnings


## Unreleased

- added: new option `--tokenfile` (default `~/.gcexport_tokens.json`) for
  caching the OAuth tokens; later runs skip the SSO login and thus the MFA
  prompt, an expired access token is renewed from the OAuth1 token
- added: `Dockerfile`, `docker-compose.yml` and `tools/run_daily.sh` for a
  daily scheduled export on a NAS
- added: `tools/budibase_import.py` to push the exported health data into
  a self-hosted Budibase instance: one combined row per calendar day
  (daily summary, stress, intensity minutes, hydration, sleep score, HRV
  and at most one weight measurement per day), auto-created table,
  duplicate-free rows via an importKey


## 4.6.2 - 2026-01-13

- fixed: Change URLs for `activity_types.properties` and `event_types.properties`
  to fix #125 [Activity types page don't exist anymore](https://github.com/pe-st/garmin-connect-export/issues/125) 
  ([Pull Request #126](https://github.com/pe-st/garmin-connect-export/pull/126) by @SebKuzminsky)
- changed: replace local `FixedOffset` with Python 3.x standard `datetime.timezone`


## 4.6.1 - 2025-07-20

- added: Add Dockerfile and usage examples to README
  ([Pull Request #121](https://github.com/pe-st/garmin-connect-export/pull/121) by @nareddyt) 


## 4.6.0 - 2025-04-21

- changed: return error code in case of exception
  ([Pull Request #117](https://github.com/pe-st/garmin-connect-export/pull/117) by @tymmej) 
- changed: retry gpx download
  ([Pull Request #118](https://github.com/pe-st/garmin-connect-export/pull/118) by @tymmej) 


## 4.5.0 - 2024-12-18

- changed: minimum Python version is now 3.10 (as the garth library requires 3.10)
- changed: add filtering by human-readable activity type
  ([Pull Request #114](https://github.com/pe-st/garmin-connect-export/pull/114) by @RReverser) 
- fixed: login with OAuth token works again (#115)


## 4.4.0 - 2024-07-12

- changed: allow session directory to work on first go
  ([Pull Request #108](https://github.com/pe-st/garmin-connect-export/pull/108) by @rjl6789) 
- fixed: processing of old activities with missing activity name (#113) or elevation correction flag (#112)


## 4.3.0 - 2024-03-02

- added: option `-ss` to store OAuth token between sessions
  ([Pull Request #99](https://github.com/pe-st/garmin-connect-export/pull/99) by @embear) 
- added: typeId filtering (option `-tf`)
  ([Pull Request #72](https://github.com/pe-st/garmin-connect-export/pull/72) by @joetimmerman) 


## 4.2.0 - 2023-10-08

- fixed: Use [garth](https://github.com/matin/garth) for OAuth to fix #95
  [Did not find the display name in the profile page](https://github.com/pe-st/garmin-connect-export/issues/95) 
  ([Pull Request #96](https://github.com/pe-st/garmin-connect-export/pull/96) by @SimonBaars with @geraudloup and @app4g)
- added: date filter flags `--start_date` and `--end_date`
  ([Pull Request #73](https://github.com/pe-st/garmin-connect-export/pull/73) by @bxsx)


## 4.1.0 - 2023-07-22

- changed: updated the list of parent activities (`PARENT_TYPE_ID`) to the new set Garmin is now using
- changed: minimum Python version is now 3.8 (as Python 3.7 had its end-of-life on 2023-06-27)


## 4.0.0 - 2022-10-06

- added: new option `--logpath` (BREAKING change, you might need `--logpath=.` for the old behaviour)
  ([Pull Request #74](https://github.com/pe-st/garmin-connect-export/pull/74) by @cristian5th and @bxsx)
- removed: Python 2 leftovers
  ([Pull Request #73](https://github.com/pe-st/garmin-connect-export/pull/73) by @bxsx)
- added: configurations for flake8, pylint and black (including the needed improvements of the code for them)
- changed: GitHub Actions now execute also flake8, pylint and black tasks


## 3.3.0 - 2021-12-26

- added: support for time spent in HR zones (feature request)
  ([Issue #68](https://github.com/pe-st/garmin-connect-export/issues/68)
- fixed: adapt display name parsing because of changed Garmin Connect behaviour
  ([Pull Request #69](https://github.com/pe-st/garmin-connect-export/pull/69) by @hannesweisbach)
- added: GitHub Action to execute the tests automatically


## 3.2.1 - 2021-08-15

- fixed: make the display name parsing work also for email addresses
  ([Issue #65](https://github.com/pe-st/garmin-connect-export/issues/65)


## 3.2.0 - 2021-07-18

- changed: [Python 2.x is not supported anymore](https://github.com/pe-st/garmin-connect-export/issues/64)
- changed: the `--verbose` option now also saves some intermediate responses from Garmin
- changed: Improve logging for HTTP connection requests
- fixed: handle the case where an original file has a different extension than `.fit`
  ([Pull Request #61](https://github.com/pe-st/garmin-connect-export/pull/61) by @cristian5th)
- fixed: don't write a record to the CSV file for already downloaded activities
  ([Issue #34](https://github.com/pe-st/garmin-connect-export/issues/34),
  [Pull Request #62](https://github.com/pe-st/garmin-connect-export/pull/62) by @cristian5th)


## 3.1.0 - 2021-06-03

- added: export of the parts of multi-sport activities
- added: `--exclude` option to exclude activities from the download
  ([Pull Request #58](https://github.com/pe-st/garmin-connect-export/pull/58) by @chs8691)


## 3.0.3 - 2021-02-24

- fixed: `HTTP Error 402: Payment Required` (started appearing 2021-02-23)
  ([Pull Request #55](https://github.com/pe-st/garmin-connect-export/pull/55) by @reto)
- changed: [detached from kjkjava's repo](https://github.com/pe-st/garmin-connect-export/issues/53)

  
## 3.0.2 - 2020-11-15

- fixed: unzipped filename was changed by Garmin, breaking redownload check (issue #48)


## 3.0.1 - 2020-05-23

- fixed: `--subdir` was broken in 3.0.0 by the migration to Python 3 (reported by @jamorris, issue #37)
- changed: moved unit tests for `resolve_path` from **unittest** framework to **pytest**


## 3.0.0 - 2020-05-16

- added: support for Python 3, thanks to @telemaxx and @bartskowron
- added: file `CONTRIBUTING.md` and moved some parts of `README.md` into it
- changed: with Windows the script now uses backslashes as path separator
- changed: default Git branch is now `master` (the old `develop` branch is kept for the time being)
- fixed: `-fp` option for `original` format


## 2.3.3 - 2020-01-30

- fixed: skipping existing `.fit` files didn't work (reported by @fellrnr, issue #25)


## 2.3.2 - 2019-08-25

- added: parent activity type "Winter Sports"


## 2.3.1 - 2019-08-18

- added: new command line switch `--subdir` / `-s` (courtesy of Christian Schulzendorff @chs8691):
  Exported activity files now can be saved in subdirectories, optionally grouped by year (and/or month) of the activity start time. Usually this is used together with the parameter `directory`, which is the root directory for DIR. `--subdir` supports the two placeholders `{YYYY}` and `{MM}` which can be used within DIR. Examples:
  ```
  --directory downloads --subdir {YYYY} --> downloads/2019/
  --directory downloads --subdir {YYYY}/{MM} --> downloads/2019/03/
  --directory downloads --subdir myTcxFiles/{YYYY} -f tcx --> downloads/myTcxFiles/2019/
  --directory downloads --subdir activities{YYYY}/GPX -f gpx --> downloads/activities2019/GPX/
  ```
  Note that only the activity files go into the subdirectory, the CSV and other files remain in the main directory
- added: new command line switch `--start_activity_no` / `-sa` (courtesy of Josef K @jkall):
  This is a minor fix to allow user to restart downloading where it crashed. Example:

  First download:
  ```
  $ python gcexport.py --count all ~/Downloads/garmin
  Garmin Connect activity (657/2098) [activity_id] ...
  ...some error...
  ```
  Second run:
  ```
  $ python gcexport.py --count all --start_activity_no 657 ~/Downloads/garmin
  ...
  Skipping Garmin Connect activity (656/2098) [activity_id]
  Garmin Connect activity (657/2098) [activity_id]
  ```


## 2.3.0 - 2019-04-18

- changed: the HTTP request to login to Garmin Connect (the old one didn't work anymore)


## 2.2.1 - 2019-03-30

- added: new command line switch `--fileprefix` / `-fp` (courtesy of Christian Schulzendorff @chs8691):
  A downloaded activity file can now have a date/time prefix, e.g. "20190301-065831-activity_3424910202.tcx". This works for all export types (tcx, gpx, json and original).
  Existing downloaded files will not be touched. If downloaded twice, once with and once without the parameter, two files will be created.


## 2.2.0 - 2018-11-09

- added: new exported fields
    - `vo2max` the VO2 Max (maximum volume of oxygen, cardiovascular fitness indicator)
    - `aerobicEffect` aerobic training effect (value between 0 and 5)
    - `anaerobicEffect` anaerobic training effect (value between 0 and 5)
    - `averageRunCadence` average number of steps per minute. Excludes time spent standing
    - `maxRunCadence` maximum number of steps per minute
    - `strideLength` average length of the stride from one footfall to the next (in meters)
    - `steps` number of steps
    - `privacy` who can see your activity
    - `fileFormat` the format of the original upload (fit, gpx or tcx)
    - `locationName` location determined by Garmin
    - `gear` the gear used (only tested for shoes); nickname if set, the brand/model otherwise
    - `elevationCorrected` flag telling if the elevation correction is applied
- changed: new default CSV template with different CSV output;
  to get the old CSV format use `-t csv_header_moderation.properties`
- added: Python version to the log file
- changed: improved exception logging


## 2.1.5 - 2018-09-24

- added: command line switches `-v` (verbosity) and `--desc` (description)


## 2.1.4 - 2018-09-21

- added: command line switches `-e` and `-a` to pass the CSV output to an external programm
  (merged from @moderation's commit from 2018-09-09)


## 2.1.3 - 2018-09-17

- added: CHANGELOG.md file
- changed: improved detection if device information is unknown or missing
  (i.e. they once were known, but the information got lost somehow)
- changed: the default CSV template (csv_header_default.properties) makes no difference
  anymore between corrected and uncorrected elevation
- changed: the URL_GC_ACTIVITY_DETAIL endpoint isn't called anymore when the chosen
  CSV template doesn't contain the `sampleCount` column


## 2.1.2 - 2018-09-11

- added: switch `-ot` to set file time to activity time (original
  [Pull Request](https://github.com/kjkjava/garmin-connect-export/pull/8) by @tobiaslj)


## 2.1.1 - 2018-09-10

- added: Python module `logging` to write log files
- changed: console output is less verbose
- changed: remove most Pylint warning


## 2.1.0 - 2018-09-08

- added: CSV templates (csv_header_default.properties and csv_header_running.properties)
  to make the CSV output configurable


## 2.0.3 - 2018-08-30

- changed: Fix regex for displayName to allow dots (original
  [Pull Request](https://github.com/moderation/garmin-connect-export/pull/19) by @chmoelders)


## 2.0.2 - 2018-08-24

- changed: use the User Stats to discover the number of activities
  (the old `activity-search-service-1.2` endpoint doesn't work anymore)


## 2.0.1 - 2018-06-15

- added: first unit tests
- changed: refactor into a Python module having a `main` function and using
  the `if __name__ == "__main__":` incantation
- changed: fixed some Pylint issues
- changed: note about using the user name or email address for logging in
- changed: fixed user name prompt (reported by
  [@TheKiteRunning](https://github.com/pe-st/garmin-connect-export/issues/6))


## 2.0.0 - 2018-04-17 - pe-st | branch develop

- changed: aligned with the current state of the **moderation** fork, but still using Python 2 for now
- changed: fixed distance and elapsedDuration parsing
  ([Pull Request](https://github.com/pe-st/garmin-connect-export/pull/3) by @lindback)


## 2018-04-06 - pe-st | branch develop

- changed: login ticket is now extracted from HTML response (the cookie doesn't contain the ticket anymore)


## 2018-03-10..2018-04-10 - pe-st | branch develop

- changed: various tunings to the CSV output


## 2018-03-10 - pe-st | branch develop

- added: using `activitylist-service` to get the list of activities
- changed: using **moderation**'s master as base using newer Garmin endpoints
  (`activity-search-service-1.2`)


## 2017-06-14 - pe-st | branch develop

- added: JSON export format
  ([Pull Request](https://github.com/kjkjava/garmin-connect-export/pull/6) by @yohcop)
- changed: use newer endpoints for GPX/TCX downloads (`modern/.../download-service`)
  ([Pull Request](https://github.com/kjkjava/garmin-connect-export/pull/30) by @julienr)
- changed: don't abort for HTTP status 204 (empty GPX file)


## 2015-12-23 - kjkjava | branch master

- last commit in original repo of **kjkjava**
- using `activity-search-service-1.0` for the list and `activity-service-1.1` for GPX/TCX exports
