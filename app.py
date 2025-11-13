# app.py
# ======================================================================
# DASHBOARD DE VENDAS — versão “sem PyArrow” (funciona com CSV/Excel)
# Requisitos: streamlit, pandas, plotly, openpyxl, python-dateutil
# ======================================================================

import io
from datetime import date
import pandas as pd
import plotly.express as px
import streamlit as st

# ------------------------ Config da página -----------------------------
st.set_page_config(page_title="Dashboard de Vendas", layout="wide")
st.title("💼 Dashboard de Vendas")
st.caption("Versão compatível com CSV/XLSX, evita PyArrow (sem st.dataframe/st.table).")

# ------------------------ Upload --------------------------------------
st.sidebar.header("Filtros")
st.sidebar.info("Faça upload do arquivo: **CSV** ou **Excel (.xlsx/.xls)**")
file = st.sidebar.file_uploader("Selecione o arquivo", type=["csv", "xlsx", "xls"], label_visibility="collapsed")

if not file:
    st.stop()

# ------------------------ Leitura -------------------------------------
def read_any(file) -> pd.DataFrame:
    name = getattr(file, "name", "").lower()
    if name.endswith(".csv"):
        return pd.read_csv(file)
    else:
        return pd.read_excel(file)

raw = read_any(file)

# ------------------------ Normalização de colunas ----------------------
def normalize_text(s: str) -> str:
    if not isinstance(s, str):
        s = str(s)
    s = s.strip().lower()
    rep = {
        "ç": "c", "ã": "a", "â": "a", "á": "a", "à": "a",
        "é": "e", "ê": "e", "í": "i", "ó": "o", "ô": "o",
        "ú": "u", "ü": "u"
    }
    for k, v in rep.items():
        s = s.replace(k, v)
    s = s.replace(" ", "_")
    return s

ALIASES = {
    "data_da_venda": "data_venda", "data_venda": "data_venda", "data": "data_venda",
    "produto": "produto",
    "cliente": "cliente",
    "vendedor": "vendedor",
    "regiao": "regiao", "região": "regiao",
    "quantidade": "qtd",
    "preco_unitario_(r$)": "preco_unit",
    "preco_unitario": "preco_unit",
    "preco_(r$)": "preco_unit",
    "total_venda_(r$)": "total",
    "total_venda": "total",
    "valor_total": "total",
    "forma_de_pagamento": "pagamento", "pagamento": "pagamento"
}

def rename_columns(df: pd.DataFrame) -> pd.DataFrame:
    norm = {c: normalize_text(c) for c in df.columns}
    df = df.rename(columns=norm)
    new_cols = {}
    for c in df.columns:
        new_cols[c] = ALIASES.get(c, c)
    return df.rename(columns=new_cols)

df = rename_columns(raw).copy()

# ------------------------ Tipagem e campos calculados ------------------
if "data_venda" in df.columns:
    df["data_venda"] = pd.to_datetime(df["data_venda"], errors="coerce")
else:
    df["data_venda"] = pd.Timestamp.today().normalize()

if "qtd" in df.columns:
    df["qtd"] = pd.to_numeric(df["qtd"], errors="coerce").fillna(0)
else:
    df["qtd"] = 1

if "preco_unit" in df.columns:
    df["preco_unit"] = pd.to_numeric(df["preco_unit"], errors="coerce").fillna(0)
else:
    df["preco_unit"] = 0.0

if "total" not in df.columns or df["total"].isna().all():
    df["total"] = (df["qtd"] * df["preco_unit"]).astype(float)
else:
    df["total"] = pd.to_numeric(df["total"], errors="coerce").fillna(df["qtd"] * df["preco_unit"])

for col in ["produto", "cliente", "vendedor", "regiao", "pagamento"]:
    if col not in df.columns:
        df[col] = "Não informado"
    df[col] = df[col].astype(str)

# ------------------------ Filtros (sem pagamento na lateral) ----------
min_date = pd.to_datetime(df["data_venda"]).min().date()
max_date = pd.to_datetime(df["data_venda"]).max().date()

period = st.sidebar.date_input("Período", value=(min_date, max_date), format="YYYY/MM/DD")
if isinstance(period, tuple):
    p_start, p_end = period if len(period) == 2 else (period[0], period[0])
    if p_end is None:
        p_end = p_start
else:
    p_start = period
    p_end = period
if p_start > p_end:
    p_start, p_end = p_end, p_start

prod_opts = sorted(df["produto"].unique())
cli_opts  = sorted(df["cliente"].unique())
vend_opts = sorted(df["vendedor"].unique())
reg_opts  = sorted(df["regiao"].unique())

sel_prod = st.sidebar.multiselect("Produto", prod_opts)
sel_cli  = st.sidebar.multiselect("Cliente", cli_opts)
sel_vend = st.sidebar.multiselect("Vendedor", vend_opts)
sel_reg  = st.sidebar.multiselect("Região", reg_opts)

mask = (
    (df["data_venda"].dt.date >= p_start) &
    (df["data_venda"].dt.date <= p_end)
)
if sel_prod:
    mask &= df["produto"].isin(sel_prod)
if sel_cli:
    mask &= df["cliente"].isin(sel_cli)
if sel_vend:
    mask &= df["vendedor"].isin(sel_vend)
if sel_reg:
    mask &= df["regiao"].isin(sel_reg)

df_f = df.loc[mask].copy()

with st.expander("🔎 Prévia dos dados (10 primeiras linhas)"):
    st.text(df_f.head(10).to_string(index=False))

# ------------------------ Download da base filtrada -------------------
buff = io.StringIO()
df_f.to_csv(buff, index=False)
st.download_button(
    "⬇️ Baixar base filtrada (CSV)",
    data=buff.getvalue(),
    file_name="base_filtrada.csv",
    mime="text/csv",
)

# ------------------------ KPIs ----------------------------------------
col1, col2, col3 = st.columns(3)
total = float(df_f["total"].sum())
qtd_vendas = int(len(df_f))
ticket = (total / qtd_vendas) if qtd_vendas else 0.0

col1.metric("Faturamento (R$)", f"R$ {total:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))
col2.metric("Qtde. de Vendas", f"{qtd_vendas}")
col3.metric("Ticket Médio (R$)", f"R$ {ticket:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."))

st.markdown("---")

# ------------------------ Gráfico: Forma de Pagamento ------------------
st.subheader("💳 Participação por Forma de Pagamento")
pag = df_f.groupby("pagamento", as_index=False)["total"].sum().sort_values("total", ascending=False)
fig_pie = px.pie(pag, names="pagamento", values="total", hole=0.45)
fig_pie.update_traces(textposition="inside", textinfo="percent+label")
st.plotly_chart(fig_pie, use_container_width=True)

st.markdown("---")

# ------------------------ Produtos: barra (Top N) ----------------------
st.subheader("📦 Faturamento por Produto (Top 10)")
prod = df_f.groupby("produto", as_index=False)["total"].sum().sort_values("total", ascending=False).head(10)
fig_bar_prod = px.bar(prod, x="produto", y="total", text="total")
fig_bar_prod.update_layout(xaxis_title="", yaxis_title="Faturamento (R$)")
fig_bar_prod.update_traces(texttemplate="R$ %{text:,.0f}", textposition="outside")
st.plotly_chart(fig_bar_prod, use_container_width=True)

# ------------------------ Clientes: Top N ------------------------------
st.subheader("🧑‍🤝‍🧑 Top Clientes (por Faturamento)")
cli = df_f.groupby("cliente", as_index=False)["total"].sum().sort_values("total", ascending=False).head(10)
fig_bar_cli = px.bar(cli, x="cliente", y="total", text="total")
fig_bar_cli.update_layout(xaxis_title="", yaxis_title="Faturamento (R$)")
fig_bar_cli.update_traces(texttemplate="R$ %{text:,.0f}", textposition="outside")
st.plotly_chart(fig_bar_cli, use_container_width=True)

# ------------------------ Vendedores: Top N ------------------------------
st.subheader("🧍‍♂️ Faturamento por Vendedor (Top 10)")
vend = (
    df_f.groupby("vendedor", as_index=False)["total"]
    .sum()
    .sort_values("total", ascending=False)
    .head(10)
)
fig_bar_vend = px.bar(vend, x="vendedor", y="total", text="total")
fig_bar_vend.update_layout(xaxis_title="", yaxis_title="Faturamento (R$)")
fig_bar_vend.update_traces(texttemplate="R$ %{text:,.0f}", textposition="outside")
st.plotly_chart(fig_bar_vend, use_container_width=True)

# ------------------------ Tabelas de apoio (versão bonita) ------------------
with st.expander("📑 Tabelas de apoio"):
    st.subheader("📦 Top Produtos (10)")
    prod_md = (
        "| 🏷️ Produto | 💰 Faturamento (R$) |\n"
        "|:--|--:|\n" +
        "\n".join(
            f"| {row['produto']} | R$ {row['total']:,.2f} |"
            for _, row in prod.iterrows()
        )
    )
    st.markdown(prod_md)

    st.markdown("---")

    st.subheader("🧑‍🤝‍🧑 Top Clientes (10)")
    cli_md = (
        "| 👤 Cliente | 💰 Faturamento (R$) |\n"
        "|:--|--:|\n" +
        "\n".join(
            f"| {row['cliente']} | R$ {row['total']:,.2f} |"
            for _, row in cli.iterrows()
        )
    )
    st.markdown(cli_md)
