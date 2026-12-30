# -*- coding: utf-8 -*-
"""
Tests for tools/budibase_import.py; Call them with this command line:

py.test tools/budibase_import_test.py
"""

import json

import budibase_import


def test_flatten_daily_summary_v2_topics():
    summary = {
        'calendarDate': '2026-11-10',
        'movement': {'steps': {'value': 17556}, 'floorsClimbed': {'value': 12}},
        'calories': {'active': {'value': 552}, 'bmr': {'value': 1731}},
        'heartRate': {'restingValue': 57, 'minValue': 55, 'maxValue': 147},
        'stress': {'avgLevel': 50, 'maxLevel': 71},
        'bodyBattery': {'chargedValue': 22, 'drainedValue': 5},
        'pulseOx': {'averageSpO2': 96},
    }
    flat = budibase_import.flatten_daily_summary(summary)
    assert flat['calendarDate'] == '2026-11-10'
    assert flat['steps'] == 17556
    assert flat['floorsClimbed'] == 12
    assert flat['activeKilocalories'] == 552
    assert flat['bmrKilocalories'] == 1731
    assert flat['restingHeartRateInBeatsPerMinute'] == 57
    assert flat['minHeartRateInBeatsPerMinute'] == 55
    assert flat['maxHeartRateInBeatsPerMinute'] == 147
    assert flat['averageStressLevel'] == 50
    assert flat['maxStressLevel'] == 71
    assert flat['averageSpo2'] == 96
    assert flat['bodyBattery_chargedValue'] == 22
    assert flat['bodyBattery_drainedValue'] == 5


def test_flatten_daily_summary_v1_flat_passthrough():
    summary = {'calendarDate': '2026-10-27', 'steps': 9000, 'activeKilocalories': 400, 'averageSpo2': 97}
    assert budibase_import.flatten_daily_summary(summary) == summary


def test_load_daily_summaries_reads_v2_files(tmp_path, monkeypatch):
    daily = tmp_path / 'health' / 'daily'
    daily.mkdir(parents=True)
    (daily / '2026-11-10_daily_summary.json').write_text(
        json.dumps({'calendarDate': '2026-11-10', 'movement': {'steps': {'value': 17556}}, 'heartRate': {'restingValue': 57}}),
        encoding='utf-8',
    )
    monkeypatch.setattr(budibase_import, 'EXPORT_DIR', str(tmp_path))
    summaries = budibase_import.load_daily_summaries()
    assert summaries == {'2026-11-10': {'calendarDate': '2026-11-10', 'steps': 17556, 'restingHeartRateInBeatsPerMinute': 57}}


def test_flatten_sleep_data_keeps_summary_and_time_series():
    data = {
        'dailySleepDTO': {
            'calendarDate': '2026-11-10',
            'sleepTimeSeconds': 25200,
            'deepSleepSeconds': 3600,
            'sleepNeed': {'rem': 5400},
        },
        'remSleepData': True,
        'sleepLevels': [{'startGMT': '2026-11-09T22:00:00.0', 'activityLevel': 2}],
        'wellnessSpO2SleepSummaryDTO': {'averageSpO2': 96},
        'unavailable': None,
    }

    flat = budibase_import.flatten_sleep_data(data)

    assert flat['sleep_sleepTimeSeconds'] == 25200
    assert flat['sleep_deepSleepSeconds'] == 3600
    assert flat['sleep_sleepNeed_rem'] == 5400
    assert flat['sleep_remSleepData'] is True
    assert json.loads(flat['sleep_sleepLevels']) == data['sleepLevels']
    assert flat['sleep_wellnessSpO2SleepSummaryDTO_averageSpO2'] == 96
    assert 'sleep_calendarDate' not in flat
    assert 'sleep_unavailable' not in flat


def test_load_sleep_entries_uses_dto_date_and_filename_fallback(tmp_path, monkeypatch):
    daily = tmp_path / 'health' / 'daily'
    daily.mkdir(parents=True)
    (daily / '2026-11-10_sleep.json').write_text(
        json.dumps({'dailySleepDTO': {'calendarDate': '2026-11-10', 'sleepTimeSeconds': 25200}}),
        encoding='utf-8',
    )
    (daily / '2026-11-09_sleep.json').write_text(
        json.dumps({'remSleepData': False, 'sleepMovement': []}),
        encoding='utf-8',
    )
    (daily / '2026-11-08_sleep.json').write_text('{}', encoding='utf-8')
    monkeypatch.setattr(budibase_import, 'EXPORT_DIR', str(tmp_path))

    entries = budibase_import.load_sleep_entries()

    assert entries['2026-11-10']['sleep_sleepTimeSeconds'] == 25200
    assert entries['2026-11-09']['sleep_remSleepData'] is False
    assert entries['2026-11-09']['sleep_sleepMovement'] == '[]'
    assert '2026-11-08' not in entries


def test_load_daily_rows_combines_detailed_sleep(tmp_path, monkeypatch):
    daily = tmp_path / 'health' / 'daily'
    daily.mkdir(parents=True)
    (daily / '2026-11-10_daily_summary.json').write_text(
        json.dumps({'calendarDate': '2026-11-10', 'movement': {'steps': {'value': 17556}}}),
        encoding='utf-8',
    )
    (daily / '2026-11-10_sleep.json').write_text(
        json.dumps(
            {
                'dailySleepDTO': {'calendarDate': '2026-11-10', 'remSleepSeconds': 5400},
                'sleepLevels': [{'activityLevel': 3}],
            }
        ),
        encoding='utf-8',
    )
    monkeypatch.setattr(budibase_import, 'EXPORT_DIR', str(tmp_path))

    rows = budibase_import.load_daily_rows()

    assert len(rows) == 1
    assert rows[0]['calendarDate'] == '2026-11-10'
    assert rows[0]['steps'] == 17556
    assert rows[0]['sleep_remSleepSeconds'] == 5400
    assert json.loads(rows[0]['sleep_sleepLevels']) == [{'activityLevel': 3}]
    assert rows[0]['importKey'] == 'daily:2026-11-10'


def test_ensure_table_adds_missing_columns_without_replacing_schema(monkeypatch):
    calls = []
    existing_schema = {'steps': {'type': 'number', 'name': 'steps'}}

    def fake_api(method, path, json_body=None):
        calls.append((method, path, json_body))
        if path == '/tables/search':
            return {'data': [{'_id': 'ta_1', 'name': 'Health Daily', 'schema': existing_schema}]}
        if method == 'PUT' and path == '/tables/ta_1':
            return {'data': {}}
        raise AssertionError(f'unexpected API call: {method} {path}')

    monkeypatch.setattr(budibase_import, 'api', fake_api)
    monkeypatch.setattr(budibase_import, 'DRY_RUN', False)

    table_id = budibase_import.ensure_table(
        'Health Daily',
        [{'steps': 100, 'sleep_deepSleepSeconds': 3600, 'sleep_sleepLevels': '[]'}],
    )

    assert table_id == 'ta_1'
    update = next(call for call in calls if call[0] == 'PUT')
    assert update[2]['name'] == 'Health Daily'
    assert update[2]['schema']['steps'] == existing_schema['steps']
    assert update[2]['schema']['sleep_deepSleepSeconds'] == {'type': 'number', 'name': 'sleep_deepSleepSeconds'}
    assert update[2]['schema']['sleep_sleepLevels'] == {'type': 'string', 'name': 'sleep_sleepLevels'}


def test_import_rows_adds_only_missing_fields_and_posts_new_days(monkeypatch):
    calls = []
    existing = {
        'daily:2026-11-10': {
            '_id': 'ro_1',
            'importKey': 'daily:2026-11-10',
            'calendarDate': '2026-11-10',
            'steps': 100,
            'sleep_remSleepSeconds': None,
        }
    }

    def fake_api(method, path, json_body=None):
        calls.append((method, path, json_body))
        return {'data': {}}

    monkeypatch.setattr(budibase_import, 'ensure_table', lambda table_name, rows: 'ta_1')
    monkeypatch.setattr(budibase_import, 'existing_import_rows', lambda table_id: existing)
    monkeypatch.setattr(budibase_import, 'api', fake_api)
    monkeypatch.setattr(budibase_import, 'DRY_RUN', False)
    rows = [
        {
            'importKey': 'daily:2026-11-10',
            'calendarDate': '2026-11-10',
            'steps': 200,
            'sleep_deepSleepSeconds': 3600,
            'sleep_remSleepSeconds': 5400,
        },
        {'importKey': 'daily:2026-11-11', 'calendarDate': '2026-11-11', 'steps': 300},
    ]

    budibase_import.import_rows('Health Daily', rows)

    assert calls == [
        ('POST', '/tables/ta_1/rows', rows[1]),
        ('PUT', '/tables/ta_1/rows/ro_1', {'sleep_deepSleepSeconds': 3600, 'sleep_remSleepSeconds': 5400}),
    ]
