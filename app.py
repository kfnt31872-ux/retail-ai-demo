from pathlib import Path
import streamlit as st

st.set_page_config(page_title="Retail AI", page_icon="🟢", layout="centered")
st.html(Path(__file__).with_name("retail.css"))
s = st.session_state
roles = {"customer": "Покупатель", "employee": "Сотрудник", "manager": "Руководитель"}
examples = [
    ("Как вернуть товар?", ("возврат", "вернуть товар"),
     "Обратитесь к сотруднику магазина. Назовите товар и дату покупки. Если сохранился чек, покажите его сотруднику.",
     "Возврат товара", "Для оформления возврата покупатель обращается к сотруднику, сообщает название товара и дату покупки и при наличии предъявляет чек."),
    ("Как закрыть кассовую смену?", ("закрыть кассовую смену", "закрытие смены"),
     "Сверьте итоговые суммы, сформируйте отчёт о закрытии смены и передайте его старшему сотруднику.",
     "Закрытие кассовой смены", "Кассир сверяет итоги, формирует отчёт о закрытии смены и передаёт отчёт старшему сотруднику."),
    ("Как согласовать списание товара?", ("списание товара", "согласование списания"),
     "Проверьте причину списания и количество товара. Если данные совпадают с актом, подтвердите заявку в журнале.",
     "Согласование списания", "Руководитель сверяет причину и количество с актом и при совпадении подтверждает заявку в журнале."),
]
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
st.caption("Демоверсия · Ответы подготовлены заранее. Источники вымышлены.")
allowed = examples[:list(roles).index(s.user)+1]
if not s.history:
    hero("Чем могу помочь?", "В демоверсии лучше начать с готового вопроса.")
    icons = ["assignment_return", "point_of_sale", "fact_check"]
    with st.container(key="questions"):
        for item, icon in zip(allowed, icons):
            if st.button(item[0], icon=f":material/{icon}:", width="stretch"):
                s.history.append(item[0])
                st.rerun()
for n, question in enumerate(s.history):
    with st.chat_message("user", avatar=":material/person:"):
        st.text(question)
    with st.chat_message("assistant", avatar=":material/auto_awesome:"):
        found = [e for e in allowed if question.casefold().strip(" ?!.") in
                 (e[0].casefold().rstrip("?"), *e[1])]
        if len(found)==1:
            _, _, answer, title, excerpt = found[0]
            st.write(answer)
            with st.expander("Учебный источник · " + title, icon=":material/description:"):
                st.write(excerpt)
            st.caption("Ответ был полезен?")
            vote = st.feedback("thumbs", key=f"vote{n}")
            if vote is not None:
                st.caption("Спасибо! Оценка сохранена до выхода.")
        else:
            st.html(f"""<div class="notice">{image("notice")}
            <div><strong>Нет подтверждённого ответа</strong>
            <small>Попробуйте задать вопрос иначе или выберите готовый пример.</small></div></div>""")
            if n==len(s.history)-1 and st.button("Вернуться к примерам", icon=":material/replay:", type="primary", key=f"reset{n}"):
                s.history=[]
                for key in list(s):
                    if key.startswith("vote"):
                        del s[key]
                st.rerun()
q = st.chat_input("Задайте вопрос…", max_chars=5000)
if q and q.strip():
    s.history.append(q.strip())
    st.rerun()
