import hashlib
import hmac
import os
import re
import sqlite3
from pathlib import Path
import streamlit as st

DB_PATH = Path(__file__).parent / 'users.db'

def connection():
    db = sqlite3.connect(DB_PATH)
    db.execute('CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, email TEXT UNIQUE NOT NULL, salt BLOB NOT NULL, password_hash BLOB NOT NULL)')
    db.commit()
    return db

def password_hash(password, salt):
    return hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 260000)

def register(username, email, password, confirmation):
    username, email = username.strip(), email.strip().lower()
    if not re.fullmatch(r'[\w.-]{3,32}', username):
        return 'Логин: 3–32 символа (буквы, цифры, _, ., -).'
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email):
        return 'Некорректный e-mail.'
    if len(password) < 8:
        return 'Пароль должен содержать минимум 8 символов.'
    if password != confirmation:
        return 'Пароли не совпадают.'
    salt = os.urandom(16)
    with connection() as db:
        try:
            db.execute('INSERT INTO users(username,email,salt,password_hash) VALUES (?,?,?,?)', (username,email,salt,password_hash(password,salt)))
        except sqlite3.IntegrityError:
            return 'Логин или e-mail уже занят.'
    return None

def login(username, password):
    with connection() as db:
        row = db.execute('SELECT username,salt,password_hash FROM users WHERE username=?', (username.strip(),)).fetchone()
    if row and hmac.compare_digest(password_hash(password,row[1]),row[2]):
        return row[0]
    return None

def auth_page():
    st.title('CVE Analyzer — вход')
    tab_login, tab_register = st.tabs(['Вход', 'Регистрация'])
    with tab_login:
        with st.form('login_form'):
            username = st.text_input('Логин')
            password = st.text_input('Пароль', type='password')
            submitted = st.form_submit_button('Войти', use_container_width=True)
        if submitted:
            user = login(username,password)
            if user:
                st.session_state.user = user
                st.rerun()
            else:
                st.error('Неверный логин или пароль.')
    with tab_register:
        with st.form('register_form'):
            username = st.text_input('Новый логин')
            email = st.text_input('E-mail')
            password = st.text_input('Новый пароль',type='password')
            confirm = st.text_input('Повторите пароль',type='password')
            submitted = st.form_submit_button('Зарегистрироваться',use_container_width=True)
        if submitted:
            error = register(username,email,password,confirm)
            if error: st.error(error)
            else: st.success('Аккаунт создан. Теперь войдите во вкладке «Вход».')
