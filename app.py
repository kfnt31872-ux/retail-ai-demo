from pathlib import Path
import streamlit as st

st.set_page_config(page_title="Retail AI", page_icon="🟢", layout="centered")
st.html(Path(__file__).with_name("retail.css"))
s = st.session_state
roles = {"customer": "Покупатель", "employee": "Сотрудник", "manager": "Руководитель"}
from rag import Catalog, reply, LEVEL, plain_source

@st.cache_resource
def catalog(revision):
    return Catalog()

examples = ["Сколько действуют бонусы?", "Какие требования безопасности при работе с АКБ?",
            "Как проходит бюджетирование ЦП в начале квартала?"]

def image(name):
    from base64 import b64encode
    data = b64encode(Path(__file__).with_name(name + ".svg").read_bytes()).decode()
    return f'<img alt="" src="data:image/svg+xml;base64,{data}">'


brand = f"""<div class="brand">{image("logo")}Retail<span>AI</span></div>"""
basket = f"""{image("basket")}"""


def hero(title, subtitle):
    st.html(f'<div class="hero"><strong>{title}</strong><small>{subtitle}</small>{basket}</div>')


if "user" not in s:
    with st.container(horizontal_alignment="center"):
        with st.container(width=490, key="entry"):
            st.html(brand)
            hero("Вход в помощник", "Ответы на вопросы о покупках и работе магазина")
            st.caption("Демоверсия · Используйте учебные данные для входа")
            with st.form("login", border=False):
                login = st.text_input("Логин", placeholder="Введите логин").strip()
                password = st.text_input("Пароль", type="password")
                if st.form_submit_button("Войти", type="primary", width="stretch"):
                    # Public demo only. Never use these credentials for real data.
                    if login in roles and password == "demo":
                        s.user, s.history = login, []
                        st.rerun()
                    else:
                        st.error("Проверьте логин и пароль.")
            with st.expander("Как войти в демоверсию?"):
                for name, role in roles.items():
                    st.write(f"{role} — `{name}`")
                st.write("Общий учебный пароль — `demo`")
    st.stop()

with st.container(horizontal=True, vertical_alignment="center"):
    st.html(brand)
    st.space("stretch")
    st.badge(roles[s.user], color="green")
    if st.button("Выйти"):
        s.clear()
        st.rerun()
cat=catalog("quality-2")
role=s.user
st.caption("Учебный корпус · 1 244 документа · Не вводите персональные данные")
if cat.vectors is None:
    st.info("Сейчас доступен поиск по словам.")
if "source" in st.query_params:
    ref=st.query_params["source"]
    if cat.allowed(role,ref):
        title,body=cat.read(role,ref)
        st.subheader(title)
        st.caption("Фрагмент · "+ref)
        st.text(plain_source(body))
    else:
        st.warning("Источник недоступен.")
    if st.button("Вернуться в чат"):
        st.query_params.clear()
        st.rerun()
    st.stop()
@st.cache_resource(show_spinner=False)
def prepare_models():
    from models import prepare
    return prepare()

if cat.vectors is not None:
    try:
        with st.spinner("Готовлю помощника к работе. При первом запуске это может занять несколько минут…"):
            prepare_models()
    except Exception:
        st.error("Помощник пока не готов. Попробуйте ещё раз через минуту.")
        if st.button("Повторить загрузку"):
            st.rerun()
        st.stop()

if s.get("session_role")!=role:
    s.session_role=role
    s.history=[]
    s.pop("pending",None)
if not s.history and not s.get("pending"):
    hero("Чем могу помочь?", "Выберите вопрос или напишите свой.")
    with st.container(key="questions"):
        for i,icon in enumerate(["assignment_return","point_of_sale","fact_check"][:LEVEL[role]+1]):
            if st.button(examples[i],icon=f":material/{icon}:",width="stretch"):
                s.pending=examples[i]
                st.rerun()
if question:=s.pop("pending",None):
    with st.spinner("Вопрос принят. Проверяю источники…"):
        prior=s.history[-1] if s.history else None
        kind,answer,refs=reply(cat,role,question,prior,examples)
        s.history.append((question,answer,refs,kind))
for n,(question,answer,refs,kind) in enumerate(s.history):
    if not all(cat.allowed(role,k) for k in refs):
        continue
    with st.chat_message("user",avatar=":material/person:"):
        st.text(question)
    with st.chat_message("assistant",avatar=":material/auto_awesome:"):
        if kind=="refuse":
            st.html(f"""<div class="notice">{image("notice")}
            <div><strong>Нет подтверждённого ответа</strong>
            <small>Попробуйте задать вопрос иначе или выберите готовый пример.</small></div></div>""")
            if n==len(s.history)-1 and st.button("Вернуться к примерам", icon=":material/replay:", type="primary", key=f"reset{n}"):
                s.history=[]
                for key in list(s):
                    if key.startswith("vote"):
                        del s[key]
                st.rerun()
        else:
            st.text(answer)
            for ref in refs:
                title,excerpt=cat.read(role,ref)
                with st.expander(title,icon=":material/description:"):
                    section=cat.section(role,ref)
                    if section: st.caption(section)
                    st.text(plain_source(excerpt))
                    if st.toggle("Показать документ в пределах доступа",key=f"doc-{n}-{ref}"):
                        if cat.allowed(role,ref):
                            for piece in cat.document(role,ref):
                                st.text(plain_source(piece))
                        else:
                            st.warning("Источник недоступен.")
            if kind=="answer":
                st.caption("Ответ был полезен?")
                if st.feedback("thumbs", key=f"vote{n}") is not None:
                    st.caption("Спасибо! Оценка сохранена до выхода.")
q=st.chat_input("Задайте вопрос…",max_chars=5000)
if q and q.strip():
    s.pending=q.strip()
    st.rerun()
