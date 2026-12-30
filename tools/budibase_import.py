#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
File: tools/budibase_import.py

Description:    Imports the health data exported by gcexport.py --health into
                the internal database of a self-hosted Budibase instance via
                its REST API (v1).

                The importer is deliberately kept separate from gcexport.py:
                it reads the JSON files produced by an export run and can be
                run afterwards (see tools/run_daily.sh), so the export
                itself stays independent of any database.

                Everything is combined into ONE row per calendar day in one
                table: the daily summary (steps, calories, resting heart
                rate, body battery, ...) plus the range statistics (stress,
                intensity minutes, hydration, sleep score, HRV), detailed
                sleep data and at most ONE weight measurement per day (the
                last one of the day). Range fields are prefixed with their
                source (e.g. "stress_"), sleep fields with "sleep_" and weight
                fields with "weight_". Known sleep durations are converted from
                seconds to decimal hours and renamed from "...Seconds" to
                "...Hours". Sleep time series are stored as JSON strings because
                there is only one row per calendar day.

Configuration via environment variables:

    BUDIBASE_URL          base URL of the Budibase instance, e.g.
                          http://budibase:8080 or https://bb.example.com
    BUDIBASE_API_KEY      API key of the Budibase user (user menu → API key)
    BUDIBASE_APP_ID       ID of the primary Budibase app, usually the
                          development app (app_dev_...) from the builder URL
    BUDIBASE_TABLE        table name for the daily rows (default "Health Daily")
    BUDIBASE_TABLE_ID     optional exact table ID in the primary app; recommended
                          when duplicate table names can exist
    BUDIBASE_PROD_APP_ID  optional published app ID (app_...) for a second,
                          direct import into production
    BUDIBASE_PROD_TABLE_ID
                          exact table ID in the production app; required together
                          with BUDIBASE_PROD_APP_ID and BUDIBASE_TABLE_ID for
                          dual-write imports
    EXPORT_DIR            gcexport output directory containing health/
    DRY_RUN               set to 1 to only print what would be imported

For dual-write, both table IDs are mandatory so rows cannot accidentally be
imported into a same-named duplicate table. No app publish is performed.

The table is created automatically if it does not exist yet (columns are
inferred from the JSON data), and missing columns are added to existing tables.
Rows are identified by an 'importKey' column so that repeated daily runs never
create duplicates; only fields missing or null in an existing row are added.
"""

import json
import logging
import os
import sys
from glob import glob

try:
    from curl_cffi import requests as http
except ImportError:  # pragma: no cover
    sys.exit('curl_cffi is required (pip install curl_cffi)')

BUDIBASE_URL = os.environ.get('BUDIBASE_URL', '').rstrip('/')
BUDIBASE_API_KEY = os.environ.get('BUDIBASE_API_KEY', '')
APP_ID = os.environ.get('BUDIBASE_APP_ID', '')
TABLE = os.environ.get('BUDIBASE_TABLE', 'Health Daily')
TABLE_ID = os.environ.get('BUDIBASE_TABLE_ID', '')
PROD_APP_ID = os.environ.get('BUDIBASE_PROD_APP_ID', '')
PROD_TABLE_ID = os.environ.get('BUDIBASE_PROD_TABLE_ID', '')
EXPORT_DIR = os.environ.get('EXPORT_DIR', '.')
DRY_RUN = os.environ.get('DRY_RUN', '') == '1'

SCALAR_TYPES = (str, int, float, bool)

# range JSONs of the export, with the prefix their fields get in the daily row
RANGE_FILES = {
    'stress_': 'stress.json',
    'im_': 'intensity_minutes.json',
    'hydration_': 'hydration.json',
    'sleepScore_': 'sleep_score.json',
    'hrv_': 'hrv.json',
}


class BudibaseException(Exception):
    pass


def api(method, path, json_body=None, app_id=None):
    """Call the Budibase v1 REST API and return the parsed JSON response."""
    target_app_id = app_id or APP_ID
    resp = http.request(
        method,
        f'{BUDIBASE_URL}/api/public/v1{path}',
        headers={'x-budibase-api-key': BUDIBASE_API_KEY, 'x-budibase-app-id': target_app_id},
        json=json_body,
    )
    if resp.status_code not in (200, 201):
        raise BudibaseException(f'{method} {path} failed: {resp.status_code} {resp.text}')
    return resp.json() if resp.text else {}


def schema_for_rows(rows):
    """Infer a Budibase schema from the fields present in *rows*."""
    schema = {}
    for row in rows:
        for key, value in row.items():
            if key not in schema:
                if isinstance(value, bool):
                    schema[key] = {'type': 'boolean', 'name': key}
                elif isinstance(value, (int, float)):
                    schema[key] = {'type': 'number', 'name': key}
                else:
                    schema[key] = {'type': 'string', 'name': key}
    return schema


def _update_table_schema(table, table_name, table_id, schema, app_id):
    """Add fields missing from *schema* to an existing table."""
    existing_schema = table.get('schema')
    if not isinstance(existing_schema, dict):
        raise BudibaseException(f'Could not read the schema of Budibase table {table_id}')
    missing = {key: value for key, value in schema.items() if key not in existing_schema}
    if missing:
        updated_schema = {**existing_schema, **missing}
        body = {'name': table.get('name', table_name), 'schema': updated_schema}
        if table.get('primaryDisplay'):
            body['primaryDisplay'] = table['primaryDisplay']
        logging.info('Adding %d columns to Budibase table %s (id %s, app %s)', len(missing), table_name, table_id, app_id)
        api('PUT', f'/tables/{table_id}', body, app_id=app_id)
    return table_id


def ensure_table(table_name, rows, app_id=None, table_id=None):
    """Return the target table ID, creating the table or adding missing columns."""
    if DRY_RUN:
        return table_id or f'dry-run-{table_name}'
    target_app_id = app_id or APP_ID
    schema = schema_for_rows(rows)
    if table_id:
        table = api('GET', f'/tables/{table_id}', app_id=target_app_id).get('data', {})
        return _update_table_schema(table, table_name, table_id, schema, target_app_id)

    result = api('POST', '/tables/search', {'name': table_name}, app_id=target_app_id)
    for table in result.get('data', []):
        if table['name'] != table_name:
            continue
        target_table_id = table['_id']
        if table.get('schema') is None:
            details = api('GET', f'/tables/{target_table_id}', app_id=target_app_id).get('data', {})
            table.update(details)
        return _update_table_schema(table, table_name, target_table_id, schema, target_app_id)

    logging.info('Creating Budibase table %s with %d columns in app %s', table_name, len(schema), target_app_id)
    return api('POST', '/tables', {'name': table_name, 'schema': schema}, app_id=target_app_id)['data']['_id']


def existing_import_rows(table_id, app_id=None):
    """Return existing rows keyed by their 'importKey' value."""
    rows = {}
    search_after = None
    while True:
        body = {'query': {}, 'limit': 1000}
        if search_after:
            body['bookmark'] = search_after
        result = api('POST', f'/tables/{table_id}/rows/search', body, app_id=app_id)
        for row in result.get('data', []):
            if 'importKey' in row:
                rows[row['importKey']] = row
        if not result.get('hasNextPage'):
            return rows
        search_after = result.get('bookmark')


def existing_import_keys(table_id, app_id=None):
    """Return the set of 'importKey' values already present in the table."""
    return set(existing_import_rows(table_id, app_id))


def import_rows(table_name, rows, app_id=None, table_id=None):
    """Import new rows and add fields missing from existing daily rows."""
    if not rows:
        logging.info('No rows to import into %s', table_name)
        return
    target_app_id = app_id or APP_ID
    target_table_id = ensure_table(table_name, rows, target_app_id, table_id)
    existing = existing_import_rows(target_table_id, target_app_id) if not DRY_RUN else {}
    new_rows = []
    updates = []
    for row in rows:
        existing_row = existing.get(row['importKey'])
        if existing_row is None:
            new_rows.append(row)
            continue
        missing = {key: value for key, value in row.items() if key not in existing_row or existing_row[key] is None}
        if missing and existing_row.get('_id'):
            updates.append((existing_row['_id'], missing))
    logging.info(
        'Importing %d new rows and updating %d existing rows into table %s (id %s, app %s)',
        len(new_rows),
        len(updates),
        table_name,
        target_table_id,
        target_app_id,
    )
    for row in new_rows:
        if DRY_RUN:
            logging.info('Dry run, would import: %s', row['importKey'])
        else:
            api('POST', f'/tables/{target_table_id}/rows', row, app_id=target_app_id)
    for row_id, fields in updates:
        api('PUT', f'/tables/{target_table_id}/rows/{row_id}', fields, app_id=target_app_id)


def add_prefixed_scalars(target, prefix, data):
    """Add the scalar fields of *data* to *target*, prefixed with *prefix*."""
    for key, value in data.items():
        if key == 'calendarDate':
            continue
        if isinstance(value, SCALAR_TYPES):
            target[f'{prefix}{key}'] = value
        elif isinstance(value, dict):
            add_prefixed_scalars(target, prefix, value)


# Since 2026-10-28 Garmin serves the daily summary only through the v2 range
# endpoint (usersummary-service/v2/dailysummaries), which groups the values by
# topic, e.g. movement.steps.value or heartRate.restingValue. Map the
# well-known ones back to the flat v1 field names so the existing table columns
# keep being filled; everything else is flattened as <topic>_<field>.
V2_SUMMARY_FIELD_MAP = {
    ('movement', 'steps'): 'steps',
    ('movement', 'steps', 'value'): 'steps',
    ('movement', 'distance'): 'distanceInMeters',
    ('movement', 'distance', 'value'): 'distanceInMeters',
    ('movement', 'floorsClimbed'): 'floorsClimbed',
    ('movement', 'floorsClimbed', 'value'): 'floorsClimbed',
    ('movement', 'activeSeconds'): 'activeSeconds',
    ('movement', 'activeSeconds', 'value'): 'activeSeconds',
    ('movement', 'highlyActiveSeconds'): 'highlyActiveSeconds',
    ('movement', 'highlyActiveSeconds', 'value'): 'highlyActiveSeconds',
    ('calories', 'active'): 'activeKilocalories',
    ('calories', 'active', 'value'): 'activeKilocalories',
    ('calories', 'activeKilocalories'): 'activeKilocalories',
    ('calories', 'activeKilocalories', 'value'): 'activeKilocalories',
    ('calories', 'bmr'): 'bmrKilocalories',
    ('calories', 'bmr', 'value'): 'bmrKilocalories',
    ('calories', 'total'): 'totalKilocalories',
    ('calories', 'total', 'value'): 'totalKilocalories',
    ('calories', 'consumed'): 'consumedCalories',
    ('calories', 'consumed', 'value'): 'consumedCalories',
    ('heartRate', 'restingValue'): 'restingHeartRateInBeatsPerMinute',
    ('heartRate', 'minValue'): 'minHeartRateInBeatsPerMinute',
    ('heartRate', 'maxValue'): 'maxHeartRateInBeatsPerMinute',
    ('heartRate', 'averageValue'): 'averageHeartRateInBeatsPerMinute',
    ('stress', 'avgLevel'): 'averageStressLevel',
    ('stress', 'maxLevel'): 'maxStressLevel',
    ('pulseOx', 'averageSpO2'): 'averageSpo2',
    ('intensityMinutes', 'moderate'): 'moderateIntensityMinutes',
    ('intensityMinutes', 'vigorous'): 'vigorousIntensityMinutes',
    ('hydration', 'valueInML'): 'hydrationValueInML',
}


def flatten_daily_summary(summary, path=()):
    """
    Flatten one daily summary into scalar fields: flat v1 summaries pass
    through unchanged, topic-grouped v2 summaries become <topic>_<field>
    (with the well-known fields mapped back to their flat v1 names).
    """
    flat = {}
    for key, value in summary.items():
        if isinstance(value, dict):
            flat.update(flatten_daily_summary(value, path + (key,)))
        elif isinstance(value, SCALAR_TYPES):
            full_path = path + (key,)
            flat[V2_SUMMARY_FIELD_MAP.get(full_path, '_'.join(full_path))] = value
    return flat


def load_daily_summaries():
    """
    Read the per-day daily summary JSONs; returns {calendarDate: flat scalars}.
    """
    summaries = {}
    for filename in sorted(glob(os.path.join(EXPORT_DIR, 'health', 'daily', '*_daily_summary.json'))):
        with open(filename, encoding='utf-8') as summary_json:
            summary = json.load(summary_json)
        day = summary.get('calendarDate')
        if not day:
            continue
        summaries[day] = flatten_daily_summary(summary)
    return summaries


SLEEP_DURATION_FIELD_MAP = {
    'sleepTimeSeconds': 'sleepTimeHours',
    'napTimeSeconds': 'napTimeHours',
    'deepSleepSeconds': 'deepSleepHours',
    'lightSleepSeconds': 'lightSleepHours',
    'remSleepSeconds': 'remSleepHours',
    'awakeSleepSeconds': 'awakeSleepHours',
    'unmeasurableSleepSeconds': 'unmeasurableSleepHours',
    'unmeasurableSeconds': 'unmeasurableSleepHours',
}


def flatten_sleep_data(data, path=()):
    """Flatten sleep data, converting known durations to hours and time series to JSON strings."""
    flat = {}
    for key, value in data.items():
        if key == 'calendarDate':
            continue
        if not path and key == 'dailySleepDTO' and isinstance(value, dict):
            flat.update(flatten_sleep_data(value, path))
            continue
        full_path = path + (key,)
        column = 'sleep_' + '_'.join(full_path)
        if isinstance(value, dict):
            flat.update(flatten_sleep_data(value, full_path))
        elif isinstance(value, list):
            flat[column] = json.dumps(value, separators=(',', ':'), sort_keys=True)
        elif isinstance(value, SCALAR_TYPES):
            if not path and key in SLEEP_DURATION_FIELD_MAP and isinstance(value, (int, float)) and not isinstance(value, bool):
                column = 'sleep_' + SLEEP_DURATION_FIELD_MAP[key]
                value = value / 3600
            flat[column] = value
    return flat


def load_sleep_entries():
    """Read the per-day detailed sleep JSONs; returns {calendarDate: fields}."""
    entries = {}
    for filename in sorted(glob(os.path.join(EXPORT_DIR, 'health', 'daily', '*_sleep.json'))):
        with open(filename, encoding='utf-8') as sleep_json:
            data = json.load(sleep_json)
        if not isinstance(data, dict) or not data:
            continue
        daily_sleep = data.get('dailySleepDTO')
        if not isinstance(daily_sleep, dict):
            daily_sleep = {}
        day = daily_sleep.get('calendarDate') or data.get('calendarDate')
        if not day:
            day = os.path.basename(filename)[: -len('_sleep.json')]
        fields = flatten_sleep_data(data)
        if day and fields:
            entries[day] = fields
    return entries


def _range_files(filename):
    """
    Yield every copy of a range JSON: the archived ones first (oldest first,
    named <filename>.<timestamp>.json by run_daily.sh), then the current
    file. Callers merge per calendarDate as they read, so newer copies
    overwrite older entries for the same day.
    """
    archived = sorted(glob(os.path.join(EXPORT_DIR, 'health', 'archive', f'{filename}.*.json')))
    current = os.path.join(EXPORT_DIR, 'health', filename)
    for path in archived:
        yield path
    if os.path.isfile(current):
        yield current


def load_range_entries(prefix, filename):
    """
    Read a range JSON (a list of per-day entries, or a dict with such a list)
    and return {calendarDate: prefixed scalar fields}. Archived copies from
    earlier export runs are merged in, so history that the daily runs no
    longer fetch (HEALTH_DAYS) is not lost.
    """
    entries = {}
    for path in _range_files(filename):
        with open(path, encoding='utf-8') as range_json:
            data = json.load(range_json)
        if isinstance(data, dict):
            data = data.get('hrvSummaries') or []
        for item in data:
            day = item.get('calendarDate')
            if not day:
                continue
            entry = {}
            add_prefixed_scalars(entry, prefix, item)
            entries[day] = entry
    return entries


# Garmin supplies the body mass fields in grams; store them in kilograms
WEIGHT_GRAM_FIELDS = {'weight_weight', 'weight_weightDelta', 'weight_boneMass', 'weight_muscleMass'}


def load_weight_per_day():
    """
    Read the weight range JSON and return {calendarDate: prefixed fields} with
    at most ONE measurement per day: the last one of that day. Archived copies
    from earlier export runs are merged in so the weight history survives
    daily runs with a small HEALTH_DAYS window.
    """
    latest = {}
    for path in _range_files('weight.json'):
        with open(path, encoding='utf-8') as weight_json:
            weight_data = json.load(weight_json)
        for summary in weight_data.get('dailyWeightSummaries', []):
            for measurement in summary.get('allWeightMetrics', []):
                day = measurement.get('calendarDate') or measurement.get('date')
                if not day:
                    continue
                stamp = measurement.get('datetimeUtc') or measurement.get('time') or ''
                if day not in latest or stamp >= latest[day][0]:
                    latest[day] = (stamp, measurement)
    entries = {}
    for day, (_, measurement) in latest.items():
        entry = {}
        add_prefixed_scalars(entry, 'weight_', measurement)
        for key in WEIGHT_GRAM_FIELDS:
            if key in entry and isinstance(entry[key], (int, float)):
                entry[key] = entry[key] / 1000
        entries[day] = entry
    return entries


def load_daily_rows():
    """Combine all health sources into one flat row per calendar day."""
    days = {}
    sources = [load_daily_summaries()]
    for prefix, filename in RANGE_FILES.items():
        sources.append(load_range_entries(prefix, filename))
    sources.append(load_sleep_entries())
    sources.append(load_weight_per_day())

    for source in sources:
        for day, fields in source.items():
            days.setdefault(day, {}).update(fields)
    for day, row in days.items():
        row.setdefault('calendarDate', day)
        row['importKey'] = f'daily:{day}'
    return [days[day] for day in sorted(days)]


def app_kind(app_id):
    """'development' for app_dev_... IDs (the app shown in the builder), otherwise 'published'."""
    return 'development' if app_id.startswith('app_dev_') else 'published'


def get_import_targets():
    """Return the configured (app ID, table ID) import targets."""
    if not PROD_APP_ID and not PROD_TABLE_ID:
        return [(APP_ID, TABLE_ID)]
    if not TABLE_ID or not PROD_APP_ID or not PROD_TABLE_ID:
        sys.exit('Dual-write requires BUDIBASE_TABLE_ID, BUDIBASE_PROD_APP_ID and BUDIBASE_PROD_TABLE_ID')
    if PROD_APP_ID == APP_ID:
        sys.exit('BUDIBASE_PROD_APP_ID must differ from BUDIBASE_APP_ID')
    return [(APP_ID, TABLE_ID), (PROD_APP_ID, PROD_TABLE_ID)]


def main():
    logging.basicConfig(level=logging.INFO, format='[%(levelname)s] %(message)s')
    if not BUDIBASE_URL or not BUDIBASE_API_KEY:
        sys.exit('BUDIBASE_URL and BUDIBASE_API_KEY must be set')
    if not APP_ID:
        sys.exit('BUDIBASE_APP_ID must be set (from the builder URL, /builder/workspace/<id>/)')
    targets = get_import_targets()
    if not os.path.isdir(os.path.join(EXPORT_DIR, 'health')):
        sys.exit(f'No health data found in {EXPORT_DIR!r} (run gcexport.py --health first)')

    rows = load_daily_rows()
    if not rows:
        sys.exit(
            f'No health rows with a calendarDate found under {os.path.join(EXPORT_DIR, "health")!r} '
            '(looked for daily/*_daily_summary.json, daily/*_sleep.json and the range JSONs); '
            'no table was created in Budibase'
        )
    logging.info('Found %d day(s) of health data', len(rows))
    for app_id, table_id in targets:
        logging.info('Importing into Budibase app %s (%s app)', app_id, app_kind(app_id))
        if not table_id:
            logging.warning(
                'No explicit table ID configured for app %s; name lookup is ambiguous when duplicate table names exist',
                app_id,
            )
        import_rows(TABLE, rows, app_id=app_id, table_id=table_id)
    logging.info('Budibase import finished')


if __name__ == '__main__':
    main()
