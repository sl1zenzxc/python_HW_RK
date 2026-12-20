from pathlib import Path
import pandas as pd
import plotly.express as px
import streamlit as st

DATA_DIR = Path(__file__).parent / 'data'
REQUIRED = ['cve_id','date','attack_type','vendor','product','cvss_score','severity','attack_vector','attacker_country','target_sector','affected_hosts','status','exploit_available']

@st.cache_data(show_spinner='Загрузка CSV...')
def load_data(years):
    frames, warnings = [], []
    for year in years:
        path = DATA_DIR / f'cyberattacks_cve_{year}.csv'
        if not path.is_file():
            warnings.append(f'Отсутствует файл: {path.name}')
            continue
        try:
            df = pd.read_csv(path)
            missing = set(REQUIRED)-set(df.columns)
            if missing:
                warnings.append(f'{path.name}: отсутствуют столбцы {", ".join(sorted(missing))}')
                continue
            df['date'] = pd.to_datetime(df['date'], errors='coerce')
            df['cvss_score'] = pd.to_numeric(df['cvss_score'],errors='coerce')
            df['affected_hosts'] = pd.to_numeric(df['affected_hosts'],errors='coerce').fillna(0)
            df['year'] = year
            frames.append(df)
        except (OSError,UnicodeError,pd.errors.ParserError,ValueError) as e:
            warnings.append(f'Ошибка чтения {path.name}: {e}')
    return (pd.concat(frames,ignore_index=True) if frames else pd.DataFrame(columns=REQUIRED+['year']),warnings)

def filter_data(df, f):
    if df.empty or not f['years']: return df.iloc[0:0].copy()
    result = df.loc[df['year'].isin(f['years'])].copy()
    for key,col in [('attack_types','attack_type'),('severity','severity'),('attack_vectors','attack_vector'),('sectors','target_sector'),('countries','attacker_country')]:
        if f[key]: result = result.loc[result[col].isin(f[key])]
    result = result.loc[result['cvss_score'] >= f['min_cvss']]
    if f['only_exploit']: result = result.loc[result['exploit_available'].astype(str).str.casefold()=='yes']
    if f['only_exploited']: result = result.loc[result['status'].astype(str).str.casefold()=='exploited']
    return result

def dashboard():
    st.title('Аналитика CVE-инцидентов')
    f = st.session_state.filters
    df,warnings = load_data(tuple(f['years']))
    for warning in warnings: st.warning(warning)
    if df.empty:
        st.info('Нет данных за выбранные годы. Проверьте файлы и настройки.')
        return
    result = filter_data(df,f)
    with st.expander('Активные фильтры',expanded=False):
        st.json(f)
    if result.empty:
        st.info('По выбранным фильтрам записей не найдено. Измените настройки.')
        return
    a,b,c,d = st.columns(4)
    a.metric('Инцидентов',f'{len(result):,}'.replace(',',' '))
    b.metric('Средний CVSS',f'{result.cvss_score.mean():.2f}')
    c.metric('Critical',int(result.severity.astype(str).str.casefold().eq('critical').sum()))
    d.metric('Затронуто узлов',f'{int(result.affected_hosts.sum()):,}'.replace(',',' '))
    st.subheader('Визуализации')
    left,right = st.columns(2)
    with left:
        timeline = result.dropna(subset=['date']).copy()
        timeline['month'] = timeline['date'].dt.to_period('M').dt.to_timestamp()
        monthly = timeline.groupby('month').size().reset_index(name='count')
        st.plotly_chart(px.line(monthly,x='month',y='count',markers=True,title='Динамика по месяцам',labels={'month':'Месяц','count':'Инцидентов'}),use_container_width=True)
        vendors = result['vendor'].fillna('Неизвестно').value_counts().head(10).sort_values().reset_index()
        vendors.columns = ['vendor','count']
        st.plotly_chart(px.bar(vendors,x='count',y='vendor',orientation='h',title='Топ-10 вендоров',labels={'count':'Инцидентов','vendor':'Вендор'}),use_container_width=True)
    with right:
        attacks = result['attack_type'].fillna('Неизвестно').value_counts().reset_index()
        attacks.columns = ['attack_type','count']
        st.plotly_chart(px.bar(attacks,x='attack_type',y='count',title='Типы атак',labels={'attack_type':'Тип атаки','count':'Инцидентов'}),use_container_width=True)
        heat = pd.crosstab(result['attack_type'].fillna('Неизвестно'),result['target_sector'].fillna('Неизвестно'))
        st.plotly_chart(px.imshow(heat,aspect='auto',color_continuous_scale='Blues',title='Тип атаки × отрасль',labels={'x':'Отрасль','y':'Тип атаки','color':'Число'}),use_container_width=True)
    st.subheader('Таблица инцидентов')
    search = st.text_input('Поиск по CVE, вендору, продукту или типу атаки')
    shown = result
    if search.strip():
        cols = ['cve_id','vendor','product','attack_type']
        mask = result[cols].fillna('').astype(str).apply(lambda col: col.str.contains(search.strip(),case=False,regex=False)).any(axis=1)
        shown = result.loc[mask]
    st.caption(f'Показано строк: {len(shown):,}'.replace(',',' '))
    st.dataframe(shown,use_container_width=True,hide_index=True)
    st.download_button('Скачать CSV',data=shown.to_csv(index=False).encode('utf-8-sig'),file_name='cve_filtered.csv',mime='text/csv')
