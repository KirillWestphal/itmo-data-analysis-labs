"""Создаёт в локальном Superset датасеты, чарты и дашборд (работа №4).

Запуск (после `docker compose up -d` в этой папке):
    python3 build_dashboard.py
Логин и пароль администратора берутся из файла .env рядом со скриптом.
Повторный запуск удаляет прежние дашборд и чарты с теми же именами
и создаёт их заново.
"""
import json
from pathlib import Path

import requests

BASE = 'http://127.0.0.1:8088'
ENV = dict(line.split('=', 1) for line in
           (Path(__file__).with_name('.env')).read_text().split('\n')
           if '=' in line and not line.startswith('#'))
TITLE = 'Сегментация потребителей леденцов: три метода кластеризации'
ALGO_DEFAULT = 'Иерархический (ward)'
COLORS = {  # единые цвета сегментов, как в тетрадках работ №2–3 (tab10)
    '1 Лечебный': '#1f77b4',
    '2 Свежесть': '#ff7f0e',
    '3 Фокус': '#2ca02c',
    '4 Сладкоежки': '#d62728',
    '5 Шум': '#7f7f7f',
}

s = requests.Session()


def api(method, path, **kw):
    """Запрос к REST API Superset с проверкой ответа."""
    r = s.request(method, BASE + path, **kw)
    if r.status_code >= 400:
        raise RuntimeError(f'{method} {path}: {r.status_code} {r.text[:500]}')
    return r.json() if r.text else {}


def login():
    token = api('POST', '/api/v1/security/login', json={
        'username': ENV['SUPERSET_ADMIN_USER'],
        'password': ENV['SUPERSET_ADMIN_PASSWORD'],
        'provider': 'db', 'refresh': True})['access_token']
    s.headers['Authorization'] = f'Bearer {token}'
    csrf = api('GET', '/api/v1/security/csrf_token/')['result']
    s.headers['X-CSRFToken'] = csrf
    s.headers['Referer'] = BASE


def find(resource, col, value):
    q = json.dumps({'filters': [{'col': col, 'opr': 'eq', 'value': value}]})
    res = api('GET', f'/api/v1/{resource}/', params={'q': q})['result']
    return [r['id'] for r in res]


def database():
    ids = find('database', 'database_name', 'Леденцы')
    if ids:
        return ids[0]
    return api('POST', '/api/v1/database/', json={
        'database_name': 'Леденцы',
        'sqlalchemy_uri': ('postgresql://candies:'
                           f"{ENV['POSTGRES_PASSWORD']}@db:5432/candies"),
        'expose_in_sqllab': True})['id']


def dataset(db_id, table):
    ids = find('dataset', 'table_name', table)
    if ids:  # датасет уже есть: обновляем список столбцов из базы
        api('PUT', f'/api/v1/dataset/{ids[0]}/refresh')
        return ids[0]
    return api('POST', '/api/v1/dataset/', json={
        'database': db_id, 'schema': 'public', 'table_name': table})['id']


def m(sql, label):
    """Метрика в виде SQL-выражения."""
    return {'expressionType': 'SQL', 'sqlExpression': sql, 'label': label,
            'optionName': 'metric_' + str(abs(hash(label)))}


def chart(name, ds, viz, **params):
    for cid in find('chart', 'slice_name', name):
        api('DELETE', f'/api/v1/chart/{cid}')
    form = {'viz_type': viz, 'datasource': f'{ds}__table',
            'adhoc_filters': [], 'row_limit': 10000,
            'color_scheme': 'supersetColors', 'label_colors': COLORS}
    form.update(params)
    return api('POST', '/api/v1/chart/', json={
        'slice_name': name, 'viz_type': viz, 'datasource_id': ds,
        'datasource_type': 'table', 'params': json.dumps(form)})['id']


def bar(name, ds, x, metrics, groupby=(), stack=False, norm=False, **kw):
    params = dict(x_axis=x, metrics=metrics, groupby=list(groupby),
                  orientation='vertical', show_legend=True,
                  show_value=True, x_axis_sort_asc=True,
                  x_axis_sort_series='name', x_axis_title_margin=30,
                  y_axis_title_margin=40, rich_tooltip=True,
                  truncateXAxis=True, xAxisLabelRotation=0)
    if stack:
        params['stack'] = 'Stack'
    if norm:
        params['contributionMode'] = 'row'
        params['y_axis_format'] = '.0%'
    params.update(kw)
    return chart(name, ds, 'echarts_timeseries_bar', **params)


def build():
    login()
    db = database()
    ds = {t: dataset(db, t) for t in
          ['respondents', 'features_long', 'answers', 'metrics',
           'param_search']}

    c = {}
    # --- вкладка «Данные» ---
    c['n_resp'] = chart('1.1 Анкет', ds['answers'], 'big_number_total',
                        metric=m('COUNT(DISTINCT id)', 'анкет'),
                        subheader='анкет (респондентов)',
                        y_axis_format='SMART_NUMBER')
    c['n_feat'] = chart('1.2 Признаков', ds['answers'], 'big_number_total',
                        metric=m('COUNT(DISTINCT "признак")', 'признаков'),
                        subheader='признаков, шкала 2–5',
                        y_axis_format='SMART_NUMBER')
    c['answers'] = bar('1.3 Распределение ответов по признакам',
                       ds['answers'], 'признак',
                       [m('COUNT(*)', 'доля анкет')],
                       groupby=['значение'], stack=True, norm=True,
                       show_value=False, xAxisLabelRotation=45,
                       sort_series_type='name', sort_series_ascending=True)
    c['stats'] = chart('1.4 Описательные статистики признаков',
                       ds['answers'], 'table', query_mode='aggregate',
                       groupby=['признак'],
                       metrics=[m('ROUND(AVG("значение"), 2)', 'среднее'),
                                m('ROUND(STDDEV("значение"), 2)',
                                  'ст. отклонение'),
                                m('MIN("значение")', 'минимум'),
                                m('MAX("значение")', 'максимум')],
                       order_by_cols=[], server_pagination=False,
                       table_timestamp_format='smart_date')

    # --- вкладка «Результаты кластеризации» ---
    c['sizes'] = bar('2.1 Размеры кластеров', ds['respondents'], 'алгоритм',
                     [m('COUNT(*)', 'анкет')], groupby=['сегмент'],
                     sort_series_type='name', sort_series_ascending=True,
                     legendType='plain', legendOrientation='bottom')
    c['pca'] = chart('2.2 Анкеты на главных компонентах (ГК1–ГК3)',
                     ds['respondents'], 'bubble_v2', entity='ГК1',
                     series='сегмент', x=m('MAX("ГК1")', 'x: ГК1'),
                     y=m('MAX("ГК3")', 'y: ГК3'), size=m('COUNT(*)', 'анкет'),
                     max_bubble_size='35', x_axis_label='ГК1 (50% разброса)',
                     y_axis_label='ГК3 (15% разброса)', show_legend=True,
                     xAxisFormat='SMART_NUMBER', yAxisFormat='SMART_NUMBER',
                     opacity=0.6, legendType='plain', x_axis_title_margin=30,
                     y_axis_title_margin=30)
    c['search_sil'] = chart('2.3 Подбор параметров: силуэт',
                            ds['param_search'], 'echarts_timeseries_line',
                            x_axis='значение',
                            metrics=[m('AVG("силуэт")', 'силуэт')],
                            groupby=['параметр'], markerEnabled=True,
                            markerSize=6, show_legend=True,
                            x_axis_sort_asc=True, rich_tooltip=True,
                            y_axis_format='.2f',
                            x_axis_title='значение параметра',
                            x_axis_title_margin=30)
    c['search_k'] = chart('2.4 Подбор параметров: число кластеров и шум',
                          ds['param_search'], 'echarts_timeseries_line',
                          x_axis='значение',
                          metrics=[m('AVG("кластеров")', 'кластеров'),
                                   m('AVG("доля шума проц")', 'шум, проц.')],
                          groupby=['параметр'], markerEnabled=True,
                          markerSize=6, show_legend=True,
                          x_axis_sort_asc=True, rich_tooltip=True,
                          x_axis_title='значение параметра',
                          x_axis_title_margin=30)

    # --- вкладка «Сравнение алгоритмов» ---
    c['metrics'] = chart('3.1 Сравнительная таблица алгоритмов',
                         ds['metrics'], 'table', query_mode='aggregate',
                         groupby=['алгоритм', 'параметры'],
                         metrics=[m('MAX("кластеров")', 'кластеров'),
                                  m('MAX("доля шума проц")', 'шум, проц.'),
                                  m('MAX("силуэт")', 'силуэт'),
                                  m('MAX("Дэвис-Болдин")', 'Дэвис-Болдин'),
                                  m('MAX("Калински-Харабаш")',
                                    'Калински-Харабаш')],
                         order_by_cols=[], server_pagination=False,
                         show_cell_bars=False)
    c['quality'] = bar('3.2 Силуэт и индекс Дэвиса–Болдина',
                       ds['metrics'], 'алгоритм',
                       [m('MAX("силуэт")', 'силуэт (больше - лучше)'),
                        m('MAX("Дэвис-Болдин")',
                          'Дэвис-Болдин (меньше - лучше)')],
                       y_axis_format='.3f')
    c['distr'] = bar('3.3 Распределение объектов по кластерам',
                     ds['respondents'], 'алгоритм', [m('COUNT(*)', 'анкет')],
                     groupby=['сегмент'], stack=True,
                     sort_series_type='name', sort_series_ascending=True)

    # --- вкладка «Интерпретация» ---
    c['heat'] = chart('4.1 Профили кластеров: средние признаков',
                      ds['features_long'], 'heatmap_v2', x_axis='сегмент',
                      groupby='признак',
                      metric=m('ROUND(AVG("значение"), 2)', 'среднее'),
                      linear_color_scheme='oranges',
                      normalize_across='heatmap', value_bounds=[2, 5],
                      show_values=True, show_legend=True, left_margin='auto',
                      bottom_margin='auto', sort_x_axis='alpha_asc',
                      sort_y_axis='alpha_desc', y_axis_format='.2f',
                      xscale_interval=1, yscale_interval=1)
    c['compare'] = bar('4.2 Сравнение кластеров по признакам',
                       ds['features_long'], 'признак',
                       [m('ROUND(AVG("значение"), 2)', 'среднее')],
                       groupby=['сегмент'], show_value=False,
                       xAxisLabelRotation=45, y_axis_bounds=[1, 5],
                       sort_series_type='name', sort_series_ascending=True)
    return ds, c


TEXTS = Path(__file__).with_name('texts')  # тексты блоков дашборда
MD = {p.stem: p.read_text() for p in TEXTS.glob('*.md')}


def layout(c):
    pos = {'DASHBOARD_VERSION_KEY': 'v2',
           'ROOT_ID': {'type': 'ROOT', 'id': 'ROOT_ID',
                       'children': ['TABS-main']},
           'HEADER_ID': {'id': 'HEADER_ID', 'type': 'HEADER',
                         'meta': {'text': TITLE}},
           'TABS-main': {'type': 'TABS', 'id': 'TABS-main', 'children': [],
                         'parents': ['ROOT_ID'], 'meta': {}}}
    tabs = [
        ('TAB-data', 'Данные', [
            [('chart', 'n_resp', 2, 30), ('chart', 'n_feat', 2, 30),
             ('md', 'data', 8, 30)],
            [('chart', 'answers', 7, 70), ('chart', 'stats', 5, 70)]]),
        ('TAB-clusters', 'Результаты кластеризации', [
            [('chart', 'sizes', 3, 65), ('chart', 'pca', 5, 65),
             ('md', 'params', 4, 65)],
            [('chart', 'search_sil', 6, 50), ('chart', 'search_k', 6, 50)]]),
        ('TAB-compare', 'Сравнение алгоритмов', [
            [('chart', 'metrics', 12, 25)],
            [('chart', 'quality', 4, 60), ('chart', 'distr', 4, 60),
             ('md', 'compare', 4, 60)]]),
        ('TAB-interp', 'Интерпретация', [
            [('chart', 'heat', 8, 70), ('md', 'interp', 4, 70)],
            [('chart', 'compare', 12, 55)]]),
        ('TAB-concl', 'Выводы', [[('md', 'concl', 12, 70)]]),
    ]
    tab_of = {}
    for tab_id, tab_name, rows in tabs:
        pos['TABS-main']['children'].append(tab_id)
        tab_par = ['ROOT_ID', 'TABS-main', tab_id]
        pos[tab_id] = {'type': 'TAB', 'id': tab_id, 'children': [],
                       'parents': ['ROOT_ID', 'TABS-main'],
                       'meta': {'text': tab_name,
                                'defaultText': 'Вкладка'}}
        for r, row in enumerate(rows):
            row_id = f'ROW-{tab_id}-{r}'
            pos[tab_id]['children'].append(row_id)
            pos[row_id] = {'type': 'ROW', 'id': row_id, 'children': [],
                           'parents': tab_par,
                           'meta': {'background': 'BACKGROUND_TRANSPARENT'}}
            for kind, key, width, height in row:
                el_id = f'{kind.upper()}-{key}'
                pos[row_id]['children'].append(el_id)
                meta = {'width': width, 'height': height}
                if kind == 'chart':
                    meta.update(chartId=c[key], uuid=None)
                    tab_of[c[key]] = tab_id
                    el_type = 'CHART'
                else:
                    meta['code'] = MD[key].strip()
                    el_type = 'MARKDOWN'
                pos[el_id] = {'type': el_type, 'id': el_id, 'children': [],
                              'parents': tab_par + [row_id], 'meta': meta}
    return pos, tab_of


def native_filters(ds, c, tab_of):
    def in_tabs(*tabs):
        return [cid for cid, t in tab_of.items() if t in tabs]

    def f(fid, name, ds_id, col, charts, multi, default=None):
        mask = {'filterState': {}, 'extraFormData': {}}
        if default:
            mask = {'filterState': {'value': [default]},
                    'extraFormData': {'filters': [
                        {'col': col, 'op': 'IN', 'val': [default]}]}}
        return {
            'id': fid, 'name': name, 'filterType': 'filter_select',
            'type': 'NATIVE_FILTER', 'description': '',
            'targets': [{'datasetId': ds_id, 'column': {'name': col}}],
            'defaultDataMask': mask, 'cascadeParentIds': [],
            'controlValues': {'enableEmptyFilter': bool(default),
                              'defaultToFirstItem': False,
                              'multiSelect': multi,
                              'searchAllOptions': False,
                              'inverseSelection': False},
            'scope': {'rootPath': ['ROOT_ID'],
                      'excluded': [x for x in c.values() if x not in charts]},
            'chartsInScope': charts,
            'tabsInScope': sorted({tab_of[x] for x in charts}),
        }

    algo_charts = in_tabs('TAB-clusters', 'TAB-interp')
    seg_charts = [x for x in algo_charts
                  if x not in (c['search_sil'], c['search_k'])]
    feat_charts = in_tabs('TAB-data', 'TAB-interp')
    feat_charts = [x for x in feat_charts if x not in
                   (c['n_resp'], c['n_feat'])]
    return [
        f('NATIVE_FILTER-algo', 'Алгоритм', ds['respondents'], 'алгоритм',
          algo_charts, False, ALGO_DEFAULT),
        f('NATIVE_FILTER-seg', 'Сегмент', ds['respondents'], 'сегмент',
          seg_charts, True),
        f('NATIVE_FILTER-feat', 'Признак', ds['features_long'], 'признак',
          feat_charts, True),
    ]


def dashboard(ds, c):
    for did in find('dashboard', 'dashboard_title', TITLE):
        api('DELETE', f'/api/v1/dashboard/{did}')
    pos, tab_of = layout(c)
    meta = {'native_filter_configuration': native_filters(ds, c, tab_of),
            'label_colors': COLORS, 'color_scheme': 'supersetColors',
            'refresh_frequency': 0, 'cross_filters_enabled': False,
            'chart_configuration': {}, 'shared_label_colors': {},
            'timed_refresh_immune_slices': [], 'expanded_slices': {},
            'default_filters': '{}'}
    did = api('POST', '/api/v1/dashboard/', json={
        'dashboard_title': TITLE, 'slug': 'candies-clustering',
        'published': True, 'position_json': json.dumps(pos),
        'json_metadata': json.dumps(meta)})['id']
    for cid in c.values():
        api('PUT', f'/api/v1/chart/{cid}', json={'dashboards': [did]})
    return did


if __name__ == '__main__':
    datasets, charts = build()
    dash = dashboard(datasets, charts)
    print('Датасеты:', datasets)
    print('Чарты:', charts)
    print(f'Дашборд: {BASE}/superset/dashboard/candies-clustering/',
          f'(id {dash})')
