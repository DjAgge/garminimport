# -*- coding: utf-8 -*-
"""
Tests for tools/budibase_import.py; Call them with this command line:

py.test tools/budibase_import_test.py
"""

import json

import pytest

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


@pytest.fixture
def export_dir(tmp_path):
    """A fake gcexport --health output directory with one day of health data."""
    health = tmp_path / 'health'
    daily = health / 'daily'
    daily.mkdir(parents=True)
    (daily / '2026-11-18_daily_summary.json').write_text(
        json.dumps(
            {
                'calendarDate': '2026-11-18',
                'movement': {'steps': {'value': 12345}},
                'heartRate': {'restingValue': 55},
            }
        ),
        encoding='utf-8',
    )
    (health / 'stress.json').write_text(json.dumps([{'calendarDate': '2026-11-18', 'avgStressLevel': 42}]), encoding='utf-8')
    (health / 'hrv.json').write_text(
        json.dumps({'hrvSummaries': [{'calendarDate': '2026-11-18', 'lastNightAvg': 38}]}), encoding='utf-8'
    )
    (health / 'weight.json').write_text(
        json.dumps(
            {
                'dailyWeightSummaries': [
                    {
                        'calendarDate': '2026-11-18',
                        'allWeightMetrics': [
                            {
                                'calendarDate': '2026-11-18',
                                'datetimeUtc': '2026-11-18T06:00:00',
                                'weight': 75000,
                                'boneMass': 3200,
                                'muscleMass': 35000,
                            },
                        ],
                    }
                ]
            }
        ),
        encoding='utf-8',
    )
    return tmp_path


def test_app_kind():
    assert budibase_import.app_kind('app_dev_abc123') == 'development'
    assert budibase_import.app_kind('app_abc123') == 'published'


def test_load_daily_rows_combines_all_sources(export_dir, monkeypatch):
    monkeypatch.setattr(budibase_import, 'EXPORT_DIR', str(export_dir))
    rows = budibase_import.load_daily_rows()
    assert len(rows) == 1
    row = rows[0]
    assert row['calendarDate'] == '2026-11-18'
    assert row['steps'] == 12345
    assert row['restingHeartRateInBeatsPerMinute'] == 55
    assert row['stress_avgStressLevel'] == 42
    assert row['hrv_lastNightAvg'] == 38
    assert row['weight_weight'] == 75.0
    assert row['weight_boneMass'] == 3.2
    assert row['weight_muscleMass'] == 35.0
    assert row['importKey'] == 'daily:2026-11-18'


def test_import_rows_creates_table_and_posts_rows(export_dir, monkeypatch):
    calls = []
    tables = {}

    def fake_api(method, path, json_body=None, app_id=None):
        calls.append((method, path))
        if path == '/tables/search':
            return {'data': [t for t in tables.values() if t['name'] == json_body['name']]}
        if method == 'POST' and path == '/tables':
            table = {'_id': 'ta_1', 'name': json_body['name'], 'schema': json_body['schema']}
            tables[table['_id']] = table
            return {'data': table}
        if path == '/tables/ta_1/rows/search':
            return {'data': [], 'hasNextPage': False}
        if method == 'POST' and path == '/tables/ta_1/rows':
            return {'data': {'_id': 'ro_1', **json_body}}
        raise AssertionError(f'unexpected API call: {method} {path}')

    monkeypatch.setattr(budibase_import, 'api', fake_api)
    monkeypatch.setattr(budibase_import, 'EXPORT_DIR', str(export_dir))
    monkeypatch.setattr(budibase_import, 'DRY_RUN', False)
    budibase_import.import_rows('Health Daily', budibase_import.load_daily_rows())
    assert ('POST', '/tables') in calls
    assert ('POST', '/tables/ta_1/rows/search') in calls
    assert ('POST', '/tables/ta_1/rows') in calls


def test_import_rows_uses_explicit_app_and_table_id(export_dir, monkeypatch):
    calls = []
    monkeypatch.setattr(budibase_import, 'EXPORT_DIR', str(export_dir))
    rows = budibase_import.load_daily_rows()
    schema = budibase_import.schema_for_rows(rows)

    def fake_api(method, path, json_body=None, app_id=None):
        calls.append((method, path, app_id))
        if method == 'GET' and path == '/tables/ta_explicit':
            return {'data': {'_id': 'ta_explicit', 'name': 'Health Daily', 'schema': schema}}
        if path == '/tables/ta_explicit/rows/search':
            return {'data': [], 'hasNextPage': False}
        if method == 'POST' and path == '/tables/ta_explicit/rows':
            return {'data': {'_id': 'ro_1', **json_body}}
        raise AssertionError(f'unexpected API call: {method} {path}')

    monkeypatch.setattr(budibase_import, 'api', fake_api)
    monkeypatch.setattr(budibase_import, 'DRY_RUN', False)
    budibase_import.import_rows('Health Daily', rows, app_id='app_prod', table_id='ta_explicit')
    assert calls == [
        ('GET', '/tables/ta_explicit', 'app_prod'),
        ('POST', '/tables/ta_explicit/rows/search', 'app_prod'),
        ('POST', '/tables/ta_explicit/rows', 'app_prod'),
    ]


@pytest.mark.parametrize(
    'table_id,prod_app_id,prod_table_id',
    [
        ('', 'app_prod', 'ta_prod'),
        ('ta_dev', 'app_prod', ''),
        ('ta_dev', '', 'ta_prod'),
    ],
)
def test_dual_write_requires_explicit_targets(monkeypatch, table_id, prod_app_id, prod_table_id):
    monkeypatch.setattr(budibase_import, 'APP_ID', 'app_dev_xyz')
    monkeypatch.setattr(budibase_import, 'TABLE_ID', table_id)
    monkeypatch.setattr(budibase_import, 'PROD_APP_ID', prod_app_id)
    monkeypatch.setattr(budibase_import, 'PROD_TABLE_ID', prod_table_id)
    with pytest.raises(SystemExit, match='Dual-write requires'):
        budibase_import.get_import_targets()


def test_main_imports_to_dev_and_prod(export_dir, monkeypatch):
    calls = []

    def fake_import(table_name, rows, app_id=None, table_id=None):
        calls.append((table_name, app_id, table_id))

    monkeypatch.setattr(budibase_import, 'BUDIBASE_URL', 'http://budibase:10000')
    monkeypatch.setattr(budibase_import, 'BUDIBASE_API_KEY', 'key')
    monkeypatch.setattr(budibase_import, 'APP_ID', 'app_dev_xyz')
    monkeypatch.setattr(budibase_import, 'TABLE_ID', 'ta_dev')
    monkeypatch.setattr(budibase_import, 'PROD_APP_ID', 'app_xyz')
    monkeypatch.setattr(budibase_import, 'PROD_TABLE_ID', 'ta_prod')
    monkeypatch.setattr(budibase_import, 'EXPORT_DIR', str(export_dir))
    monkeypatch.setattr(budibase_import, 'import_rows', fake_import)
    budibase_import.main()
    assert calls == [
        ('Health Daily', 'app_dev_xyz', 'ta_dev'),
        ('Health Daily', 'app_xyz', 'ta_prod'),
    ]


def test_main_exits_loudly_when_no_health_rows(tmp_path, monkeypatch):
    (tmp_path / 'health').mkdir()
    monkeypatch.setattr(budibase_import, 'EXPORT_DIR', str(tmp_path))
    monkeypatch.setattr(budibase_import, 'BUDIBASE_URL', 'http://budibase:10000')
    monkeypatch.setattr(budibase_import, 'BUDIBASE_API_KEY', 'key')
    monkeypatch.setattr(budibase_import, 'APP_ID', 'app_dev_xyz')
    with pytest.raises(SystemExit):
        budibase_import.main()


def test_flatten_sleep_data_converts_durations_and_keeps_time_series():
    data = {
        'dailySleepDTO': {
            'calendarDate': '2026-11-10',
            'sleepTimeSeconds': 25200,
            'napTimeSeconds': 1800,
            'deepSleepSeconds': 3600,
            'lightSleepSeconds': 18000,
            'remSleepSeconds': 5400,
            'awakeSleepSeconds': 1800,
            'unmeasurableSleepSeconds': 0,
            'sleepNeed': {'rem': 5400},
        },
        'remSleepData': True,
        'sleepLevels': [{'startGMT': '2026-11-09T22:00:00.0', 'activityLevel': 2}],
        'wellnessSpO2SleepSummaryDTO': {'averageSpO2': 96},
        'unavailable': None,
    }

    flat = budibase_import.flatten_sleep_data(data)

    assert flat['sleep_sleepTimeHours'] == 7.0
    assert flat['sleep_napTimeHours'] == 0.5
    assert flat['sleep_deepSleepHours'] == 1.0
    assert flat['sleep_lightSleepHours'] == 5.0
    assert flat['sleep_remSleepHours'] == 1.5
    assert flat['sleep_awakeSleepHours'] == 0.5
    assert flat['sleep_unmeasurableSleepHours'] == 0.0
    assert flat['sleep_sleepNeed_rem'] == 5400
    assert flat['sleep_remSleepData'] is True
    assert json.loads(flat['sleep_sleepLevels']) == data['sleepLevels']
    assert flat['sleep_wellnessSpO2SleepSummaryDTO_averageSpO2'] == 96
    assert 'sleep_sleepTimeSeconds' not in flat
    assert 'sleep_deepSleepSeconds' not in flat
    assert 'sleep_calendarDate' not in flat
    assert 'sleep_unavailable' not in flat


def test_flatten_sleep_data_supports_unmeasurable_seconds_alias():
    flat = budibase_import.flatten_sleep_data({'unmeasurableSeconds': 3600})

    assert flat == {'sleep_unmeasurableSleepHours': 1.0}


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

    assert entries['2026-11-10']['sleep_sleepTimeHours'] == 7.0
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
    assert rows[0]['sleep_remSleepHours'] == 1.5
    assert json.loads(rows[0]['sleep_sleepLevels']) == [{'activityLevel': 3}]
    assert rows[0]['importKey'] == 'daily:2026-11-10'


def test_ensure_table_adds_missing_columns_without_replacing_schema(monkeypatch):
    calls = []
    existing_schema = {'steps': {'type': 'number', 'name': 'steps'}}

    def fake_api(method, path, json_body=None, app_id=None):
        calls.append((method, path, json_body, app_id))
        if path == '/tables/search':
            return {'data': [{'_id': 'ta_1', 'name': 'Health Daily', 'schema': existing_schema}]}
        if method == 'PUT' and path == '/tables/ta_1':
            return {'data': {}}
        raise AssertionError(f'unexpected API call: {method} {path}')

    monkeypatch.setattr(budibase_import, 'api', fake_api)
    monkeypatch.setattr(budibase_import, 'DRY_RUN', False)

    table_id = budibase_import.ensure_table(
        'Health Daily',
        [{'steps': 100, 'sleep_deepSleepHours': 1.0, 'sleep_sleepLevels': '[]'}],
        app_id='app_dev',
    )

    assert table_id == 'ta_1'
    update = next(call for call in calls if call[0] == 'PUT')
    assert update[2]['name'] == 'Health Daily'
    assert update[2]['schema']['steps'] == existing_schema['steps']
    assert update[2]['schema']['sleep_deepSleepHours'] == {'type': 'number', 'name': 'sleep_deepSleepHours'}
    assert update[2]['schema']['sleep_sleepLevels'] == {'type': 'string', 'name': 'sleep_sleepLevels'}
    assert update[3] == 'app_dev'


def test_ensure_table_uses_explicit_id_and_app_for_schema_update(monkeypatch):
    calls = []

    def fake_api(method, path, json_body=None, app_id=None):
        calls.append((method, path, app_id, json_body))
        if method == 'GET' and path == '/tables/ta_prod':
            return {
                'data': {
                    '_id': 'ta_prod',
                    'name': 'Health Daily',
                    'schema': {'steps': {'type': 'number', 'name': 'steps'}},
                }
            }
        if method == 'PUT' and path == '/tables/ta_prod':
            return {'data': {}}
        raise AssertionError(f'unexpected API call: {method} {path}')

    monkeypatch.setattr(budibase_import, 'api', fake_api)
    monkeypatch.setattr(budibase_import, 'DRY_RUN', False)

    table_id = budibase_import.ensure_table(
        'Health Daily',
        [{'steps': 100, 'sleep_deepSleepHours': 1.0}],
        app_id='app_prod',
        table_id='ta_prod',
    )

    assert table_id == 'ta_prod'
    assert calls[0][:3] == ('GET', '/tables/ta_prod', 'app_prod')
    update = next(call for call in calls if call[0] == 'PUT')
    assert update[1:3] == ('/tables/ta_prod', 'app_prod')
    assert update[3]['schema']['sleep_deepSleepHours'] == {'type': 'number', 'name': 'sleep_deepSleepHours'}
    assert not any(call[1] == '/tables/search' for call in calls)


def test_import_rows_adds_only_missing_fields_and_posts_new_days(monkeypatch):
    calls = []
    targets = []
    existing = {
        'daily:2026-11-10': {
            '_id': 'ro_1',
            'importKey': 'daily:2026-11-10',
            'calendarDate': '2026-11-10',
            'steps': 100,
            'sleep_remSleepHours': None,
        }
    }

    def fake_ensure_table(table_name, rows, app_id=None, table_id=None):
        targets.append(('ensure', app_id, table_id))
        return table_id

    def fake_existing_import_rows(table_id, app_id=None):
        targets.append(('existing', app_id, table_id))
        return existing

    def fake_api(method, path, json_body=None, app_id=None):
        calls.append((method, path, app_id, json_body))
        return {'data': {}}

    monkeypatch.setattr(budibase_import, 'ensure_table', fake_ensure_table)
    monkeypatch.setattr(budibase_import, 'existing_import_rows', fake_existing_import_rows)
    monkeypatch.setattr(budibase_import, 'api', fake_api)
    monkeypatch.setattr(budibase_import, 'DRY_RUN', False)
    rows = [
        {
            'importKey': 'daily:2026-11-10',
            'calendarDate': '2026-11-10',
            'steps': 200,
            'sleep_deepSleepHours': 1.0,
            'sleep_remSleepHours': 1.5,
        },
        {'importKey': 'daily:2026-11-11', 'calendarDate': '2026-11-11', 'steps': 300},
    ]

    budibase_import.import_rows('Health Daily', rows, app_id='app_prod', table_id='ta_1')

    assert targets == [('ensure', 'app_prod', 'ta_1'), ('existing', 'app_prod', 'ta_1')]
    assert calls == [
        ('POST', '/tables/ta_1/rows', 'app_prod', rows[1]),
        (
            'PUT',
            '/tables/ta_1/rows/ro_1',
            'app_prod',
            {'sleep_deepSleepHours': 1.0, 'sleep_remSleepHours': 1.5},
        ),
    ]
