import streamlit as st

YEARS = list(range(2014,2027))

def defaults():
    return dict(years=YEARS.copy(), attack_types=[], severity=[], attack_vectors=[], min_cvss=0.0, sectors=[], countries=[], only_exploit=False, only_exploited=False)

def settings_page(all_data):
    st.title('Настройки анализа')
    current = st.session_state.filters.copy()
    with st.form('filters_form'):
        years = st.multiselect('Годы', YEARS, default=current['years'])
        attacks = st.multiselect('Типы атак', sorted(all_data['attack_type'].dropna().unique()), default=current['attack_types'])
        severity = st.multiselect('Критичность', sorted(all_data['severity'].dropna().unique()), default=current['severity'])
        vectors = st.multiselect('Вектор атаки', sorted(all_data['attack_vector'].dropna().unique()), default=current['attack_vectors'])
        min_cvss = st.slider('Минимальный CVSS', 0.0, 10.0, float(current['min_cvss']), 0.1)
        sectors = st.multiselect('Отрасли-цели', sorted(all_data['target_sector'].dropna().unique()), default=current['sectors'])
        countries = st.multiselect('Страны-атакующие', sorted(all_data['attacker_country'].dropna().unique()), default=current['countries'])
        only_exploit = st.checkbox('Только с доступным эксплойтом (Yes)', value=current['only_exploit'])
        only_exploited = st.checkbox('Только эксплуатированные (Exploited)', value=current['only_exploited'])
        save = st.form_submit_button('Сохранить настройки',use_container_width=True)
    if save:
        st.session_state.filters = dict(years=years,attack_types=attacks,severity=severity,attack_vectors=vectors,min_cvss=min_cvss,sectors=sectors,countries=countries,only_exploit=only_exploit,only_exploited=only_exploited)
        st.success('Настройки сохранены в текущей сессии.')
    if st.button('Сбросить к значениям по умолчанию'):
        st.session_state.filters = defaults()
        st.rerun()
