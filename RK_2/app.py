import streamlit as st
from auth import auth_page
from analytics import dashboard,load_data
from settings import settings_page,defaults,YEARS

st.set_page_config(page_title='CVE Analyzer',layout='wide')
if 'user' not in st.session_state:
    st.session_state.user = None
if 'filters' not in st.session_state:
    st.session_state.filters = defaults()
if not st.session_state.user:
    auth_page()
    st.stop()
with st.sidebar:
    st.header('CVE Analyzer')
    st.write(f'Пользователь: **{st.session_state.user}**')
    page = st.radio('Навигация',['Аналитика','Настройки'])
    if st.button('Выйти из аккаунта'):
        st.session_state.user = None
        st.session_state.filters = defaults()
        st.rerun()
if page == 'Аналитика':
    dashboard()
else:
    data,warnings = load_data(tuple(YEARS))
    for warning in warnings: st.warning(warning)
    if data.empty: st.error('Нет доступных данных для настройки фильтров.')
    else: settings_page(data)
