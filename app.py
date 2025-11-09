import streamlit as st
import pandas as pd
import sqlite3
import datetime as dt
from dateutil.relativedelta import relativedelta
from pathlib import Path
import os, shutil
import plotly.express as px
import plotly.graph_objects as go

DB_PATH = "finance.db"
BACKUP_DIR = "backups"
Path(BACKUP_DIR).mkdir(exist_ok=True)

# -------------------- DB Utils --------------------
def conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.execute("PRAGMA foreign_keys = ON;")
    return c

def init_db():
    c = conn(); cur = c.cursor()

    # Settings
    cur.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);")

    # Categories (Category/Subcategory/Kind)
    cur.execute(
        "CREATE TABLE IF NOT EXISTS categories ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "category TEXT NOT NULL,"
        "subcategory TEXT NOT NULL,"
        "kind TEXT NOT NULL CHECK(kind IN ('income','expense')),"
        "UNIQUE(category, subcategory, kind)"
        ");"
    )

    # Transactions
    cur.execute(
        "CREATE TABLE IF NOT EXISTS transactions ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "date TEXT NOT NULL,"
        "description TEXT NOT NULL,"
        "value REAL NOT NULL,"
        "kind TEXT NOT NULL CHECK(kind IN ('income','expense')),"
        "category_id INTEGER NOT NULL,"
        "expense_type TEXT,"
        "recurrence_id INTEGER,"
        "created_at TEXT NOT NULL DEFAULT (datetime('now')),"
        "FOREIGN KEY(category_id) REFERENCES categories(id) ON DELETE RESTRICT"
        ");"
    )

    # Recurrences (fixed expenses)
    cur.execute(
        "CREATE TABLE IF NOT EXISTS recurrences ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT,"
        "name TEXT NOT NULL,"
        "value REAL NOT NULL,"
        "due_day INTEGER NOT NULL CHECK(due_day BETWEEN 1 AND 31),"
        "category_id INTEGER NOT NULL,"
        "active INTEGER NOT NULL DEFAULT 1,"
        "created_at TEXT NOT NULL DEFAULT (datetime('now')),"
        "FOREIGN KEY(category_id) REFERENCES categories(id) ON DELETE RESTRICT"
        ");"
    )
    c.commit()

    # Seed
    cnt = cur.execute("SELECT COUNT(1) FROM categories;").fetchone()[0]
    if cnt == 0:
        cur.executemany(
            "INSERT INTO categories (category, subcategory, kind) VALUES (?,?,?)",
            [
                # Incomes
                ("Trabalho","Salário","income"),
                ("Trabalho","Freela","income"),
                ("Outros","Recebimentos","income"),
                # Expenses - Casa
                ("Casa","Aluguel","expense"),
                ("Casa","Energia","expense"),
                ("Casa","Água","expense"),
                ("Casa","Internet","expense"),
                # Expenses - Pessoal
                ("Pessoal","Pensão","expense"),
                ("Pessoal","Saúde","expense"),
                ("Pessoal","Educação","expense"),
                # Expenses - Consumo
                ("Consumo","Mercado","expense"),
                ("Consumo","Ifood/Delivery","expense"),
                ("Consumo","Compras Online","expense"),
                # Expenses - Transporte
                ("Transporte","Uber","expense"),
                ("Transporte","Combustível","expense"),
                # Expenses - Assinaturas
                ("Assinaturas","Streaming","expense"),
                ("Assinaturas","Softwares","expense"),
                # Expenses - Impostos
                ("Impostos","MEI","expense"),
                # Financeiro (opcional para lançar fatura)
                ("Financeiro","Fatura Cartão","expense"),
            ]
        )
        c.commit()

    if not cur.execute("SELECT 1 FROM settings WHERE key='goal_growth_pct'").fetchone():
        cur.execute("INSERT INTO settings (key,value) VALUES ('goal_growth_pct','50')")
        c.commit()

    c.close()

def weekly_backup():
    today = dt.date.today().isoformat()
    c = conn(); cur = c.cursor()
    row = cur.execute("SELECT value FROM settings WHERE key='last_backup_date'").fetchone()
    last = row[0] if row else None
    need = (not last) or ((dt.date.fromisoformat(today) - dt.date.fromisoformat(last)).days >= 7 if last else True)
    if need and os.path.exists(DB_PATH):
        shutil.copyfile(DB_PATH, os.path.join(BACKUP_DIR, f"bkp_{today}.db"))
        cur.execute("INSERT OR REPLACE INTO settings (key,value) VALUES ('last_backup_date',?)",(today,))
        c.commit()
    c.close()

# -------------------- Helpers --------------------
def money(v):
    try:
        return f"R$ {v:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')
    except:
        return "R$ 0,00"

def hide_chrome():
    st.markdown('''
    <style>
    .stDeployButton, [data-testid="stDecoration"], #MainMenu, footer {visibility:hidden!important;height:0!important;}
    .kpi {background:#1a1a23;border-radius:16px;padding:16px;border:1px solid rgba(255,255,255,.06);box-shadow:0 2px 14px rgba(0,0,0,.25)}
    .kpi .lbl{color:#b9b9c9;font-size:.9rem;margin-bottom:6px}
    .kpi .val{font-size:1.5rem;font-weight:800}
    .fab{position:fixed;right:24px;bottom:24px;background:linear-gradient(135deg,#7b2cff,#b17dff);color:#fff;border-radius:999px;padding:12px 18px;font-weight:700;box-shadow:0 6px 20px rgba(123,44,255,.35);cursor:pointer;z-index:9}
    </style>
    ''', unsafe_allow_html=True)

def kpi(label, value):
    st.markdown(f"<div class='kpi'><div class='lbl'>{label}</div><div class='val'>{value}</div></div>", unsafe_allow_html=True)

def period_selector():
    st.sidebar.subheader("🎯 Período")
    today = dt.date.today()
    start = st.sidebar.date_input("Início", value=dt.date(today.year, today.month, 1))
    end = st.sidebar.date_input("Fim", value=today)
    if start > end:
        st.sidebar.warning("Período inválido. Ajustei fim = início.")
        end = start
    return start, end

def get_categories(kind):
    c = conn()
    df = pd.read_sql_query(
        "SELECT id, category || ' > ' || subcategory AS full FROM categories WHERE kind=? ORDER BY category, subcategory",
        c, params=(kind,)
    )
    c.close()
    return df

# -------------------- Pages --------------------
def page_dashboard():
    hide_chrome()
    st.markdown("### Vegas Finance — Dashboard")
    st.markdown("---")
    start, end = period_selector()

    c = conn()
    df = pd.read_sql_query(
        "SELECT t.id, t.date, t.description, t.value, t.kind, t.expense_type, cat.category, cat.subcategory "
        "FROM transactions t JOIN categories cat ON cat.id = t.category_id "
        "WHERE date(t.date) BETWEEN ? AND ? ORDER BY date(t.date)",
        c, params=(start.isoformat(), end.isoformat())
    )
    c.close()

    if df.empty:
        st.info("Sem lançamentos no período.")
        return

    receitas = df[df.kind=="income"]["value"].sum()
    despesas = df[df.kind=="expense"]["value"].sum()
    saldo = receitas - despesas

    c1, c2, c3 = st.columns(3)
    with c1: kpi("Receitas", money(receitas))
    with c2: kpi("Despesas", money(despesas))
    with c3: kpi("Saldo do período", money(saldo))

    # Despesas por tipo (fixa x variável)
    exp = df[df.kind=="expense"].copy()
    if not exp.empty:
        exp["tipo"] = exp["expense_type"].fillna("variável")
        by_type = exp.groupby("tipo")["value"].sum().reset_index()
        fig = px.pie(by_type, names="tipo", values="value", hole=0.5, title="Despesas por Tipo")
        fig.update_layout(height=320, margin=dict(l=10,r=10,t=40,b=10))
        st.plotly_chart(fig, use_container_width=True)

    # Por categoria (despesas / receitas)
    colA, colB = st.columns(2)

    if not exp.empty:
        exp["catfull"] = exp["category"] + " > " + exp["subcategory"]
        top_exp = exp.groupby("catfull")["value"].sum().reset_index().sort_values("value", ascending=False)
        with colA:
            figE = px.pie(top_exp, names="catfull", values="value", hole=0.4, title="Gastos por Categoria")
            figE.update_layout(height=360, margin=dict(l=10,r=10,t=40,b=10))
            st.plotly_chart(figE, use_container_width=True)
            st.markdown("**Top 5 despesas**")
            st.dataframe(top_exp.head(5).rename(columns={"catfull":"Categoria","value":"Total (R$)"}), use_container_width=True)

    inc = df[df.kind=="income"].copy()
    if not inc.empty:
        inc["catfull"] = inc["category"] + " > " + inc["subcategory"]
        by_inc = inc.groupby("catfull")["value"].sum().reset_index().sort_values("value", ascending=False)
        with colB:
            figI = px.pie(by_inc, names="catfull", values="value", hole=0.4, title="Receitas por Categoria")
            figI.update_layout(height=360, margin=dict(l=10,r=10,t=40,b=10))
            st.plotly_chart(figI, use_container_width=True)
            st.markdown("**Top recebimentos**")
            st.dataframe(by_inc.head(5).rename(columns={"catfull":"Categoria","value":"Total (R$)"}), use_container_width=True)

    # Evolução diária
    df["date"] = pd.to_datetime(df["date"]).dt.date
    daily = df.groupby(["date","kind"])["value"].sum().reset_index()
    pivot = daily.pivot(index="date", columns="kind", values="value").fillna(0)
    pivot["saldo_acum"] = (pivot.get("income",0) - pivot.get("expense",0)).cumsum()
    figL = go.Figure()
    if "income" in pivot: figL.add_trace(go.Scatter(x=pivot.index, y=pivot["income"], name="Receitas", mode="lines+markers"))
    if "expense" in pivot: figL.add_trace(go.Scatter(x=pivot.index, y=pivot["expense"], name="Despesas", mode="lines+markers"))
    figL.add_trace(go.Scatter(x=pivot.index, y=pivot["saldo_acum"], name="Saldo Acumulado", mode="lines"))
    figL.update_layout(title="Evolução diária", height=360, margin=dict(l=10,r=10,t=40,b=10))
    st.plotly_chart(figL, use_container_width=True)

    st.markdown("<a class='fab' href='#lancar'>+ Novo lançamento</a>", unsafe_allow_html=True)

def page_lancamentos():
    hide_chrome()
    st.markdown("### Lançamentos")
    st.markdown("---")
    st.markdown("<div id='lancar'></div>", unsafe_allow_html=True)

    col = st.columns(4)
    date = col[0].date_input("Data", value=dt.date.today())
    kind = col[1].radio("Tipo", ["Entrada","Despesa"], horizontal=True)
    desc = col[2].text_input("Descrição")
    value = col[3].number_input("Valor (R$)", min_value=0.0, step=0.01, format="%.2f")

    if kind == "Entrada":
        cats = get_categories("income")
        cat_label = st.selectbox("Categoria / Subcategoria (Receita)", cats["full"].tolist())
        expense_type = None
        kind_db = "income"
    else:
        cats = get_categories("expense")
        cat_label = st.selectbox("Categoria / Subcategoria (Despesa)", cats["full"].tolist())
        et = st.radio("Tipo de Despesa", ["Fixa","Variável"], horizontal=True)
        expense_type = "fixed" if et == "Fixa" else "variable"
        kind_db = "expense"

    cat_id = None
    if not cats.empty:
        row = cats[cats["full"]==cat_label]
        if not row.empty: cat_id = int(row["id"].iloc[0])

    if st.button("Salvar lançamento"):
        if not desc or value <= 0 or cat_id is None:
            st.warning("Preencha descrição, valor e categoria.")
        else:
            c = conn()
            c.execute(
                "INSERT INTO transactions (date, description, value, kind, category_id, expense_type, recurrence_id) VALUES (?,?,?,?,?,?,NULL)",
                (date.isoformat(), desc, float(value), kind_db, cat_id, expense_type)
            )
            c.commit(); c.close()
            st.success("Lançamento salvo!")

    st.divider()
    st.subheader("Lançamentos no período")
    start, end = period_selector()
    c = conn()
    df = pd.read_sql_query(
        "SELECT t.id, t.date, t.description, t.value, t.kind, t.expense_type, (cat.category || ' > ' || cat.subcategory) AS categoria "
        "FROM transactions t JOIN categories cat ON cat.id = t.category_id "
        "WHERE date(t.date) BETWEEN ? AND ? ORDER BY date(t.date) DESC, t.id DESC",
        c, params=(start.isoformat(), end.isoformat())
    )
    c.close()
    if not df.empty:
        df['Valor (R$)'] = df['value'].apply(money)
        df['Tipo'] = df['kind'].map({'income':'Entrada','expense':'Despesa'})
        df['Despesa (tipo)'] = df['expense_type'].map({'fixed':'Fixa','variable':'Variável', None:'-'})
        df = df.rename(columns={'date':'Data','description':'Descrição','categoria':'Categoria'})
        df = df[['Data','Descrição','Categoria','Tipo','Despesa (tipo)','Valor (R$)']]
    st.dataframe(df if not df.empty else pd.DataFrame(), use_container_width=True)

def page_recorrencias():
    hide_chrome()
    st.markdown("### Contas Fixas / Recorrências")
    st.markdown("---")

    with st.expander("➕ Nova recorrência"):
        name = st.text_input("Nome (ex.: Aluguel, Internet, MEI)")
        col = st.columns(3)
        value = col[0].number_input("Valor (R$)", min_value=0.0, step=0.01, format="%.2f")
        due_day = col[1].number_input("Dia de vencimento (1–31)", min_value=1, max_value=31, value=5)
        cats = get_categories("expense")
        cat_label = col[2].selectbox("Categoria / Subcategoria", cats["full"].tolist())

        if st.button("Salvar recorrência"):
            if not name or value <= 0 or cats.empty:
                st.warning("Preencha nome, valor e categoria.")
            else:
                cat_id = int(cats[cats["full"]==cat_label]["id"].iloc[0])
                c = conn()
                c.execute("INSERT INTO recurrences (name, value, due_day, category_id, active) VALUES (?,?,?,?,1)",
                          (name, float(value), int(due_day), cat_id))
                c.commit(); c.close()
                st.success("Recorrência salva!")

    st.subheader("Recorrências ativas")
    c = conn()
    recs = pd.read_sql_query(
        "SELECT r.id, r.name, r.value, r.due_day, r.active, (cat.category||' > '||cat.subcategory) AS categoria "
        "FROM recurrences r JOIN categories cat ON cat.id = r.category_id WHERE r.active=1 ORDER BY r.due_day", c
    )
    c.close()
    st.dataframe(recs, use_container_width=True)

    st.divider()
    st.subheader("Baixar contas do mês (marcar como pago)")
    today = dt.date.today()
    month = st.selectbox("Mês de referência", options=list(range(1,13)), index=today.month-1)
    year = st.number_input("Ano", value=today.year, step=1)
    ref_first = dt.date(int(year), int(month), 1)
    ref_last = (ref_first + relativedelta(months=+1)) - dt.timedelta(days=1)

    c = conn()
    recs = pd.read_sql_query(
        "SELECT r.id, r.name, r.value, r.due_day, (cat.category||' > '||cat.subcategory) AS categoria "
        "FROM recurrences r JOIN categories cat ON cat.id = r.category_id WHERE r.active=1 ORDER BY r.due_day", c
    )
    tx = pd.read_sql_query(
        "SELECT id, date, value, kind, recurrence_id FROM transactions WHERE date(date) BETWEEN ? AND ? AND kind='expense'",
        c, params=(ref_first.isoformat(), ref_last.isoformat())
    )

    def is_paid(rec_id):
        if tx.empty: return False
        return any(tx["recurrence_id"] == rec_id)

    for _, row in recs.iterrows():
        paid = is_paid(int(row["id"]))
        cols = st.columns(5)
        cols[0].write(f"**{row['name']}**")
        cols[1].write(f"Venc.: {int(row['due_day']):02d}/{int(month):02d}")
        cols[2].write(row["categoria"])
        cols[3].write(money(row["value"]))
        if not paid:
            if cols[4].button("Marcar como pago", key=f"pay_{row['id']}_{month}_{year}"):
                pay_date = dt.date(int(year), int(month), min(int(row["due_day"]), 28))
                c2 = conn()
                c2.execute(
                    "INSERT INTO transactions (date, description, value, kind, category_id, expense_type, recurrence_id) "
                    "SELECT ?, ?, ?, 'expense', r.category_id, 'fixed', r.id FROM recurrences r WHERE r.id=?",
                    (pay_date.isoformat(), f"[REC] {row['name']} ({int(month):02d}/{int(year)})", float(row["value"]), int(row["id"]))
                )
                c2.commit(); c2.close()
                st.success(f"{row['name']} lançado como pago em {pay_date.strftime('%d/%m/%Y')}.")
        else:
            cols[4].write("✅ Pago")

    c.close()

def page_relatorios():
    hide_chrome()
    st.markdown("### Relatórios")
    st.markdown("---")
    start, end = period_selector()

    c = conn()
    df = pd.read_sql_query(
        "SELECT t.date, t.description, t.value, t.kind, t.expense_type, (cat.category || ' > ' || cat.subcategory) as categoria "
        "FROM transactions t JOIN categories cat ON cat.id = t.category_id "
        "WHERE date(t.date) BETWEEN ? AND ? ORDER BY date(t.date)",
        c, params=(start.isoformat(), end.isoformat())
    )
    c.close()

    if df.empty:
        st.info("Sem dados no período.")
        return

    df["date"] = pd.to_datetime(df["date"]).dt.date
    daily = df.groupby(["date","kind"])["value"].sum().reset_index()
    piv = daily.pivot(index="date", columns="kind", values="value").fillna(0)
    piv["saldo"] = (piv.get("income",0) - piv.get("expense",0)).cumsum()
    fig = go.Figure()
    if "income" in piv: fig.add_trace(go.Scatter(x=piv.index, y=piv["income"], name="Receitas"))
    if "expense" in piv: fig.add_trace(go.Scatter(x=piv.index, y=piv["expense"], name="Despesas"))
    fig.add_trace(go.Scatter(x=piv.index, y=piv["saldo"], name="Saldo acumulado"))
    fig.update_layout(height=380, margin=dict(l=10,r=10,t=10,b=10))
    st.plotly_chart(fig, use_container_width=True)

    st.markdown("#### Sumário por Categoria")
    by_cat = df.groupby(["categoria","kind"])["value"].sum().reset_index()
    by_cat["Tipo"] = by_cat["kind"].map({"income":"Entrada","expense":"Despesa"})
    pivot = by_cat.pivot_table(index="categoria", columns="Tipo", values="value", aggfunc="sum", fill_value=0)
    st.dataframe(pivot, use_container_width=True)

def page_config():
    hide_chrome()
    st.markdown("### Configurações")
    st.markdown("---")

    st.subheader("Categorias & Subcategorias")
    with st.expander("➕ Nova categoria/subcategoria"):
        kind = st.radio("Tipo", ["Entrada","Despesa"], horizontal=True)
        kind_db = "income" if kind=="Entrada" else "expense"
        col = st.columns(2)
        cat = col[0].text_input("Categoria (ex.: Casa, Transporte, Trabalho)")
        sub = col[1].text_input("Subcategoria (ex.: Energia, Uber, Salário)")
        if st.button("Salvar categoria"):
            if not cat or not sub:
                st.warning("Informe categoria e subcategoria.")
            else:
                c = conn()
                import sqlite3 as _sqlite
                try:
                    c.execute("INSERT INTO categories (category, subcategory, kind) VALUES (?,?,?)",(cat.strip(), sub.strip(), kind_db))
                    c.commit(); st.success("Categoria criada!")
                except _sqlite.IntegrityError:
                    st.warning("Essa combinação já existe.")
                finally:
                    c.close()

    c = conn()
    cats = pd.read_sql_query(
        "SELECT id, kind, category || ' > ' || subcategory AS Categoria FROM categories ORDER BY kind, category, subcategory", c
    )
    c.close()
    if not cats.empty:
        cats["Tipo"] = cats["kind"].map({"income":"Entrada","expense":"Despesa"})
        st.dataframe(cats[["Categoria","Tipo"]], use_container_width=True)

# -------------------- Bootstrap --------------------
st.set_page_config(page_title="Vegas Finance", layout="wide")
init_db()
weekly_backup()

with st.sidebar:
    st.markdown("## Vegas Finance")
    st.caption("Tema Vegas Hub • Local")

page = st.sidebar.radio("Navegação", ["🏠 Dashboard", "🧾 Lançamentos", "🔁 Recorrências", "📈 Relatórios", "⚙️ Configurações"])

if page.startswith("🏠"):
    page_dashboard()
elif page.startswith("🧾"):
    page_lancamentos()
elif page.startswith("🔁"):
    page_recorrencias()
elif page.startswith("📈"):
    page_relatorios()
else:
    page_config()
