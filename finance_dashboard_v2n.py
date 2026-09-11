import io
import json
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st


BASE_DIR = Path(__file__).parent
CSV_DIR = BASE_DIR / "csv_exports"
DEFAULT_MOV_CSV = CSV_DIR / "Gastos totais.xlsx - Mov_sem_internas.csv"
DEFAULT_PAYSLIP_CSV = CSV_DIR / "Gastos totais.xlsx - Payslip.csv"
XP_ACCOUNT_BRL = 245_000.00
ISA_BALANCE_GBP = 10_000.00
REVOLUT_BALANCE_GBP = 10_000.00
GBP_BRL_FALLBACK = 6.90
WEALTH_TRACKING_START = pd.Timestamp("2026-09-01")
SUGGESTED_FIXED_CATEGORIES = [
    "Aluguel",
    "Academia",
    "Celular",
    "Internet",
    "Home Box",
    "TV",
]


st.set_page_config(page_title="Financas pessoais v2", page_icon="GBP", layout="wide")


def money(value: float | int | None) -> str:
    if value is None or pd.isna(value):
        return "n/a"
    return f"GBP {value:,.0f}"


def percent(value: float | int | None) -> str:
    if value is None or pd.isna(value) or np.isinf(value):
        return "n/a"
    return f"{value:.1f}%"


def money_brl(value: float | int | None) -> str:
    if value is None or pd.isna(value):
        return "n/a"
    return f"R$ {value:,.0f}"


@st.cache_data(ttl=3600)
def load_gbp_brl_rate() -> tuple[float, str, bool]:
    try:
        with urlopen(
            "https://api.frankfurter.dev/v1/latest?base=GBP&symbols=BRL", timeout=5
        ) as response:
            payload = json.load(response)
        return float(payload["rates"]["BRL"]), str(payload["date"]), False
    except Exception:
        return GBP_BRL_FALLBACK, "cotacao de fallback", True


@st.cache_data
def load_csv_files(mov_bytes: bytes, payslip_bytes: bytes) -> tuple[pd.DataFrame, pd.DataFrame]:
    return pd.read_csv(io.BytesIO(mov_bytes)), pd.read_csv(io.BytesIO(payslip_bytes))


def clean_movements(raw: pd.DataFrame) -> pd.DataFrame:
    required_columns = {"Date", "Amount", "Categoria", "Description", "Source"}
    missing_columns = required_columns.difference(raw.columns)
    if missing_columns:
        raise ValueError(f"CSV de gastos sem colunas: {', '.join(sorted(missing_columns))}")

    movements = raw.copy()
    movements["Date"] = pd.to_datetime(movements["Date"], errors="coerce")
    movements["Amount"] = pd.to_numeric(movements["Amount"], errors="coerce")
    if "Direction" in movements.columns:
        movements = movements[movements["Direction"].astype(str).str.upper().eq("DEBIT")]

    movements = movements.dropna(subset=["Date", "Amount"]).copy()
    movements["Gasto"] = movements["Amount"].abs()
    movements["Month"] = movements["Date"].dt.to_period("M").dt.to_timestamp()
    for column in ["Categoria", "Description", "Source", "TxnType"]:
        if column not in movements:
            movements[column] = "Nao informado"
        movements[column] = movements[column].fillna("Nao informado").astype(str)
    return movements.sort_values("Date").reset_index(drop=True)


def clean_payslips(raw: pd.DataFrame) -> pd.DataFrame:
    if "Date" not in raw.columns:
        raise ValueError("CSV de payslip sem coluna Date")

    payslips = raw.copy()
    payslips["Date"] = pd.to_datetime(payslips["Date"], errors="coerce")
    payslips = payslips.dropna(subset=["Date"]).copy()
    for column in [
        "NetPay", "GrossPay", "PAYE", "NIC", "Bonus", "Relocation",
        "PensionSalarySacrifice", "PensionBonusSacrifice", "TotalPensionSacrifice",
        "YTDPension", "YTDPensionBonus", "YTDPensionMatch",
    ]:
        if column not in payslips:
            payslips[column] = 0.0
        payslips[column] = pd.to_numeric(payslips[column], errors="coerce").fillna(0.0)
    derived_pension = payslips["PensionSalarySacrifice"].abs() + payslips["PensionBonusSacrifice"].abs()
    reported_pension = payslips["TotalPensionSacrifice"].abs()
    payslips["EmployeePensionContribution"] = reported_pension.where(
        reported_pension.gt(0), derived_pension
    )
    payslips["EmployerPensionMatch"] = payslips["PensionSalarySacrifice"].abs()
    payslips["PensionContribution"] = (
        payslips["EmployeePensionContribution"] + payslips["EmployerPensionMatch"]
    )
    payslips["Month"] = payslips["Date"].dt.to_period("M").dt.to_timestamp()
    return payslips.sort_values("Date").reset_index(drop=True)


def month_name(month: pd.Timestamp) -> str:
    return month.strftime("%b %Y")


def build_monthly_data(movements: pd.DataFrame, payslips: pd.DataFrame) -> pd.DataFrame:
    spend = movements.groupby("Month", as_index=False)["Gasto"].sum().rename(columns={"Gasto": "Gastos"})
    income = payslips.groupby("Month", as_index=False)[
        ["NetPay", "GrossPay", "PAYE", "NIC", "Bonus", "Relocation", "PensionContribution"]
    ].sum()
    monthly = spend.merge(income, on="Month", how="outer").sort_values("Month")
    numeric_columns = [column for column in monthly.columns if column != "Month"]
    monthly[numeric_columns] = monthly[numeric_columns].fillna(0.0)
    monthly["Saldo"] = monthly["NetPay"] - monthly["Gastos"]
    monthly["TaxaPoupanca"] = np.where(
        monthly["NetPay"] > 0, monthly["Saldo"] / monthly["NetPay"] * 100, np.nan
    )
    return monthly


def build_comparison_periods(
    monthly: pd.DataFrame,
    selected_months: list[pd.Timestamp],
    comparison_start: pd.Timestamp,
) -> pd.DataFrame:
    """Builds equal-length consecutive blocks for an apples-to-apples comparison."""
    period_length = len(selected_months)
    first_month = comparison_start
    last_month = monthly["Month"].max()
    complete_months = pd.date_range(first_month, last_month, freq="MS")
    monthly_complete = (
        pd.DataFrame({"Month": complete_months})
        .merge(monthly, on="Month", how="left")
        .fillna(0.0)
    )

    selected_start = min(selected_months)
    selected_end = max(selected_months)
    rows = []
    for start_index in range(0, len(monthly_complete) - period_length + 1, period_length):
        block = monthly_complete.iloc[start_index : start_index + period_length]
        block_start = block["Month"].iloc[0]
        block_end = block["Month"].iloc[-1]
        if block_start <= selected_end and block_end >= selected_start:
            continue
        rows.append(
            {
                "Inicio": block_start,
                "Fim": block_end,
                "Periodo": f"{month_name(block_start)} - {month_name(block_end)}",
                "Gastos": block["Gastos"].sum(),
                "NetPay": block["NetPay"].sum(),
                "Saldo": block["Saldo"].sum(),
                "Selecionado": False,
            }
        )

    selected_block = monthly_complete[monthly_complete["Month"].isin(selected_months)]
    rows.append(
        {
            "Inicio": selected_start,
            "Fim": selected_end,
            "Periodo": f"{month_name(selected_start)} - {month_name(selected_end)}",
            "Gastos": selected_block["Gastos"].sum(),
            "NetPay": selected_block["NetPay"].sum(),
            "Saldo": selected_block["Saldo"].sum(),
            "Selecionado": True,
        }
    )
    comparison = pd.DataFrame(rows)
    comparison["TaxaPoupanca"] = np.where(
        comparison["NetPay"] > 0, comparison["Saldo"] / comparison["NetPay"] * 100, np.nan
    )
    return comparison.sort_values("Inicio").reset_index(drop=True)


def selected_period_label(selected_months: list[pd.Timestamp]) -> str:
    if len(selected_months) == 1:
        return month_name(selected_months[0])
    return f"{month_name(selected_months[0])} a {month_name(selected_months[-1])}"


def render_period_position(comparison: pd.DataFrame) -> None:
    selected = comparison.loc[comparison["Selecionado"]].iloc[0]
    ranked = comparison["Gastos"].rank(method="min", ascending=False)
    rank = int(ranked.loc[selected.name])
    total = len(comparison)
    average_spend = comparison.loc[~comparison["Selecionado"], "Gastos"].mean()
    comparison_basis = average_spend if pd.notna(average_spend) else selected["Gastos"]
    variation = (selected["Gastos"] / comparison_basis - 1) * 100 if comparison_basis else np.nan

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Gastos no periodo", money(selected["Gastos"]))
    c2.metric("Net pay no periodo", money(selected["NetPay"]))
    c3.metric("Saldo", money(selected["Saldo"]))
    c4.metric("Posicao de gasto", f"{rank} de {total}", delta=percent(variation))


def build_category_periods(
    movements: pd.DataFrame, comparison: pd.DataFrame, category: str
) -> pd.DataFrame:
    rows = []
    category_movements = movements[movements["Categoria"].eq(category)]
    for row in comparison.itertuples(index=False):
        amount = category_movements.loc[
            category_movements["Month"].between(row.Inicio, row.Fim), "Gasto"
        ].sum()
        rows.append({"Periodo": row.Periodo, "Gastos": amount, "Selecionado": row.Selecionado})
    return pd.DataFrame(rows)


def build_category_benchmark(movements: pd.DataFrame, comparison: pd.DataFrame) -> pd.DataFrame:
    selected_row = comparison.loc[comparison["Selecionado"]].iloc[0]
    selected_categories = movements.loc[
        movements["Month"].between(selected_row["Inicio"], selected_row["Fim"]), "Categoria"
    ].unique()
    rows = []
    for category in selected_categories:
        periods = build_category_periods(movements, comparison, category)
        selected_value = periods.loc[periods["Selecionado"], "Gastos"].iloc[0]
        history = periods.loc[~periods["Selecionado"], "Gastos"]
        historical_average = history.mean() if not history.empty else np.nan
        rows.append(
            {
                "Categoria": category,
                "Periodo atual": selected_value,
                "Media historica": historical_average,
                "Diferenca": selected_value - historical_average if pd.notna(historical_average) else np.nan,
            }
        )
    return pd.DataFrame(rows).sort_values("Periodo atual", ascending=False)


def render_savings_tracking(history_monthly: pd.DataFrame, period_length: int) -> None:
    monthly_goal = 2_000
    average_balance = history_monthly["Saldo"].mean()
    gap = average_balance - monthly_goal

    st.markdown("#### Ritmo de economia")
    c1, c2, c3 = st.columns(3)
    c1.metric(
        "Media mensal de saldo",
        money(average_balance),
        delta=f"{money(abs(gap))} {'acima' if gap >= 0 else 'abaixo'} da meta",
    )
    c2.metric("Meta para o periodo selecionado", money(monthly_goal * period_length))
    c3.metric("Saldo acumulado no historico", money(history_monthly["Saldo"].sum()))

    chart = history_monthly.copy()
    chart["Mes"] = chart["Month"].map(month_name)
    fig = px.bar(
        chart,
        x="Mes",
        y="Saldo",
        labels={"Mes": "Mes", "Saldo": "GBP"},
        title="Saldo mensal versus meta de economia (GBP)",
        color_discrete_sequence=["#4c78a8"],
    )
    fig.add_hline(y=monthly_goal, line_dash="dash", line_color="#d95f02", annotation_text="Meta: 2,000")
    fig.update_layout(template="plotly_white", height=340)
    st.plotly_chart(fig, width="stretch")


def render_overview(
    period_movements: pd.DataFrame,
    period_monthly: pd.DataFrame,
    history_monthly: pd.DataFrame,
    comparison: pd.DataFrame,
    category_benchmark: pd.DataFrame,
    period_label: str,
) -> None:
    st.subheader("Visao geral")
    st.caption(f"Periodo selecionado: {period_label}")
    render_period_position(comparison)

    selected = comparison.loc[comparison["Selecionado"]].iloc[0]
    historical = comparison.loc[~comparison["Selecionado"]]
    if not historical.empty:
        average = historical["Gastos"].mean()
        direction = "acima" if selected["Gastos"] >= average else "abaixo"
        st.info(
            f"Os gastos deste periodo estao {direction} da media dos outros blocos de mesma duracao: "
            f"{money(selected['Gastos'])} contra {money(average)}."
        )

    render_savings_tracking(history_monthly, len(period_monthly))

    left, right = st.columns([1.25, 1])
    with left:
        chart = comparison.copy()
        chart["Tipo"] = np.where(chart["Selecionado"], "Periodo selecionado", "Outros periodos")
        fig = px.bar(
            chart,
            x="Periodo",
            y="Gastos",
            color="Tipo",
            labels={"Periodo": "Bloco comparavel", "Gastos": "GBP", "Tipo": ""},
            title="Gastos em blocos de mesma duracao (GBP)",
            color_discrete_map={"Periodo selecionado": "#d95f02", "Outros periodos": "#4c78a8"},
        )
        fig.update_layout(template="plotly_white", height=390, legend=dict(orientation="h", y=1.12))
        st.plotly_chart(fig, width="stretch")

    with right:
        categories = (
            period_movements.groupby("Categoria", as_index=False)["Gasto"].sum()
            .sort_values("Gasto", ascending=False)
            .head(8)
        )
        fig = px.bar(
            categories.sort_values("Gasto"),
            x="Gasto",
            y="Categoria",
            orientation="h",
            labels={"Gasto": "GBP", "Categoria": ""},
            title="Categorias que mais pesam no periodo (GBP)",
            text="Gasto",
        )
        max_spend = categories["Gasto"].max() if not categories.empty else 0
        fig.update_traces(texttemplate="%{text:,.0f}", textposition="outside", cliponaxis=False)
        fig.update_xaxes(range=[0, max_spend * 1.22] if max_spend else None)
        fig.update_layout(template="plotly_white", height=390, margin=dict(l=10, r=75, t=60, b=30))
        st.plotly_chart(fig, width="stretch")

    st.markdown("#### Categorias versus historico")
    benchmark = category_benchmark.head(8).melt(
        id_vars="Categoria",
        value_vars=["Periodo atual", "Media historica"],
        var_name="Referencia",
        value_name="Gasto",
    )
    fig = px.bar(
        benchmark,
        x="Categoria",
        y="Gasto",
        color="Referencia",
        barmode="group",
        labels={"Categoria": "Categoria", "Gasto": "GBP", "Referencia": ""},
        title="Gastos por categoria: atual versus media dos blocos anteriores (GBP)",
        color_discrete_map={"Periodo atual": "#d95f02", "Media historica": "#4c78a8"},
    )
    fig.update_layout(template="plotly_white", height=360)
    st.plotly_chart(fig, width="stretch")

    income_spend = period_monthly.melt(
        id_vars="Month",
        value_vars=["NetPay", "Gastos"],
        var_name="Medida",
        value_name="Valor",
    )
    income_spend["Mes"] = income_spend["Month"].map(month_name)
    fig = px.bar(
        income_spend,
        x="Mes",
        y="Valor",
        color="Medida",
        barmode="group",
        labels={"Mes": "Mes", "Valor": "GBP", "Medida": ""},
        title="Renda liquida versus gastos no periodo (GBP)",
        color_discrete_map={"NetPay": "#54a24b", "Gastos": "#e45756"},
    )
    fig.update_layout(template="plotly_white", height=330)
    st.plotly_chart(fig, width="stretch")


def classify_costs(movements: pd.DataFrame, fixed_categories: list[str]) -> pd.DataFrame:
    classified = movements.copy()
    classified["Tipo de gasto"] = np.where(
        classified["Categoria"].isin(fixed_categories), "Fixo", "Variavel"
    )
    return classified


def render_fixed_variable_analysis(
    period_movements: pd.DataFrame,
    history_movements: pd.DataFrame,
    fixed_categories: list[str],
) -> None:
    st.subheader("Fixos e variaveis")
    selected = classify_costs(period_movements, fixed_categories)
    history = classify_costs(history_movements, fixed_categories)
    period_total = selected["Gasto"].sum()
    period_by_type = selected.groupby("Tipo de gasto", as_index=False)["Gasto"].sum()
    period_by_type["Participacao"] = np.where(
        period_total > 0, period_by_type["Gasto"] / period_total * 100, 0
    )
    values_by_type = period_by_type.set_index("Tipo de gasto")["Gasto"]
    fixed_total = values_by_type.get("Fixo", 0.0)
    variable_total = values_by_type.get("Variavel", 0.0)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Gastos fixos", money(fixed_total))
    c2.metric("Participacao dos fixos", percent(fixed_total / period_total * 100 if period_total else 0))
    c3.metric("Gastos variaveis", money(variable_total))
    c4.metric("Participacao dos variaveis", percent(variable_total / period_total * 100 if period_total else 0))

    monthly_by_type = history.groupby(["Month", "Tipo de gasto"], as_index=False)["Gasto"].sum()
    monthly_by_type["Mes"] = monthly_by_type["Month"].map(month_name)
    monthly_wide = (
        monthly_by_type.pivot(index="Month", columns="Tipo de gasto", values="Gasto")
        .fillna(0.0)
    )
    stability_rows = []
    for cost_type in ["Fixo", "Variavel"]:
        values = monthly_wide[cost_type] if cost_type in monthly_wide else pd.Series(dtype=float)
        average = values.mean() if not values.empty else 0.0
        standard_deviation = values.std(ddof=0) if not values.empty else 0.0
        stability_rows.append(
            {
                "Tipo": cost_type,
                "Gasto no periodo": values_by_type.get(cost_type, 0.0),
                "Participacao": values_by_type.get(cost_type, 0.0) / period_total * 100 if period_total else 0.0,
                "Media mensal": average,
                "Desvio mensal": standard_deviation,
                "Flutuacao": standard_deviation / average * 100 if average else np.nan,
            }
        )

    left, right = st.columns([1, 1.4])
    with left:
        fig = px.pie(
            period_by_type,
            names="Tipo de gasto",
            values="Gasto",
            hole=0.55,
            title="Participacao no periodo (GBP)",
            color="Tipo de gasto",
            color_discrete_map={"Fixo": "#4c78a8", "Variavel": "#d95f02"},
        )
        fig.update_layout(template="plotly_white", height=350)
        st.plotly_chart(fig, width="stretch")
    with right:
        fig = px.bar(
            monthly_by_type,
            x="Mes",
            y="Gasto",
            color="Tipo de gasto",
            barmode="stack",
            labels={"Mes": "Mes", "Gasto": "GBP", "Tipo de gasto": ""},
            title="Evolucao mensal de fixos e variaveis (GBP)",
            color_discrete_map={"Fixo": "#4c78a8", "Variavel": "#d95f02"},
        )
        fig.update_layout(template="plotly_white", height=350)
        st.plotly_chart(fig, width="stretch")

    st.markdown("#### Participacao e flutuacao")
    stability = pd.DataFrame(stability_rows)
    st.dataframe(
        stability.style.format(
            {
                "Gasto no periodo": "GBP {:,.0f}",
                "Participacao": "{:.1f}%",
                "Media mensal": "GBP {:,.0f}",
                "Desvio mensal": "GBP {:,.0f}",
                "Flutuacao": "{:.1f}%",
            }
        ),
        width="stretch",
        hide_index=True,
    )

    category_detail = (
        selected.groupby(["Tipo de gasto", "Categoria"], as_index=False)["Gasto"]
        .sum()
        .sort_values(["Tipo de gasto", "Gasto"], ascending=[True, False])
    )
    category_detail["Participacao no tipo"] = category_detail["Gasto"] / category_detail.groupby(
        "Tipo de gasto"
    )["Gasto"].transform("sum") * 100
    st.dataframe(
        category_detail.style.format(
            {"Gasto": "GBP {:,.0f}", "Participacao no tipo": "{:.1f}%"}
        ),
        width="stretch",
        hide_index=True,
    )


def render_transactions(
    movements: pd.DataFrame,
    period_movements: pd.DataFrame,
    history_movements: pd.DataFrame,
    comparison: pd.DataFrame,
    fixed_categories: list[str],
) -> None:
    render_fixed_variable_analysis(period_movements, history_movements, fixed_categories)
    st.divider()
    st.subheader("Transacoes por categoria")
    categories = sorted(period_movements["Categoria"].unique())
    default_category_index = categories.index("Restaurante") if "Restaurante" in categories else 0
    category = st.selectbox(
        "Categoria",
        categories,
        index=default_category_index,
        key="transaction_category_v2n",
    )
    transactions = period_movements.loc[period_movements["Categoria"].eq(category)].copy()
    transactions = transactions.sort_values(["Gasto", "Date"], ascending=[False, False])

    c1, c2, c3 = st.columns(3)
    c1.metric("Total na categoria", money(transactions["Gasto"].sum()))
    c2.metric("Transacoes", f"{len(transactions):,}")
    c3.metric("Maior gasto", money(transactions["Gasto"].max()))

    category_periods = build_category_periods(movements, comparison, category)
    historical_average = category_periods.loc[~category_periods["Selecionado"], "Gastos"].mean()
    selected_spend = category_periods.loc[category_periods["Selecionado"], "Gastos"].iloc[0]
    variation = (
        (selected_spend / historical_average - 1) * 100
        if pd.notna(historical_average) and historical_average > 0
        else np.nan
    )
    c4, c5 = st.columns(2)
    c4.metric("Media da categoria no historico", money(historical_average))
    c5.metric("Periodo atual versus media", percent(variation))

    chart = category_periods.copy()
    chart["Tipo"] = np.where(chart["Selecionado"], "Periodo selecionado", "Outros periodos")
    fig = px.bar(
        chart,
        x="Periodo",
        y="Gastos",
        color="Tipo",
        labels={"Periodo": "Bloco comparavel", "Gastos": "GBP", "Tipo": ""},
        title=f"{category}: gasto por periodo comparavel (GBP)",
        color_discrete_map={"Periodo selecionado": "#d95f02", "Outros periodos": "#4c78a8"},
    )
    fig.update_layout(template="plotly_white", height=330, legend=dict(orientation="h", y=1.12))
    st.plotly_chart(fig, width="stretch")

    st.caption("Registros do periodo selecionado, ordenados do maior gasto para o menor.")
    display = transactions[["Date", "Description", "Gasto", "Source", "TxnType"]].rename(
        columns={"Date": "Data", "Description": "Descricao", "Gasto": "Gasto", "Source": "Origem", "TxnType": "Tipo"}
    )
    st.dataframe(
        display.style.format({"Data": "{:%d/%m/%Y}", "Gasto": "GBP {:,.2f}"}),
        width="stretch",
        hide_index=True,
        height=500,
    )
    st.download_button(
        "Baixar registros da categoria",
        data=display.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{category.lower().replace(' ', '_')}_periodo.csv",
        mime="text/csv",
    )


def render_comparison(comparison: pd.DataFrame, period_length: int) -> None:
    st.subheader("Comparacao do periodo")
    st.caption(
        f"Cada linha representa {period_length} mes(es). "
        "Os blocos historicos nao se sobrepoem."
    )
    render_period_position(comparison)

    chart_data = comparison.melt(
        id_vars=["Periodo", "Selecionado"],
        value_vars=["NetPay", "Gastos", "Saldo"],
        var_name="Medida",
        value_name="GBP",
    )
    fig = px.bar(
        chart_data,
        x="Periodo",
        y="GBP",
        color="Medida",
        barmode="group",
        labels={"Periodo": "Bloco comparavel", "GBP": "GBP", "Medida": ""},
        title="Renda, gastos e saldo por bloco",
        color_discrete_map={"NetPay": "#54a24b", "Gastos": "#e45756", "Saldo": "#4c78a8"},
    )
    fig.update_layout(template="plotly_white", height=420)
    st.plotly_chart(fig, width="stretch")

    table = comparison[["Periodo", "NetPay", "Gastos", "Saldo", "TaxaPoupanca", "Selecionado"]].copy()
    table["Periodo atual"] = np.where(table.pop("Selecionado"), "Sim", "")
    st.dataframe(
        table.style.format(
            {"NetPay": "GBP {:,.0f}", "Gastos": "GBP {:,.0f}", "Saldo": "GBP {:,.0f}", "TaxaPoupanca": "{:.1f}%"}
        ),
        width="stretch",
        hide_index=True,
    )


def render_income(payslips: pd.DataFrame) -> None:
    st.subheader("Renda e payslip")
    if payslips.empty:
        st.info("Nao ha payslips dentro do periodo selecionado.")
        return

    c1, c2, c3 = st.columns(3)
    c1.metric("Net pay", money(payslips["NetPay"].sum()))
    c2.metric("Gross pay", money(payslips["GrossPay"].sum()))
    c3.metric("Media mensal de net pay", money(payslips.groupby("Month")["NetPay"].sum().mean()))

    long = payslips.melt(
        id_vars=["Month"],
        value_vars=["NetPay", "GrossPay", "Bonus", "Relocation"],
        var_name="Componente",
        value_name="GBP",
    )
    long["Mes"] = long["Month"].map(month_name)
    fig = px.bar(
        long,
        x="Mes",
        y="GBP",
        color="Componente",
        barmode="group",
        labels={"Mes": "Mes", "GBP": "GBP", "Componente": ""},
        title="Renda liquida, bruto e pagamentos extraordinarios (GBP)",
    )
    fig.update_layout(template="plotly_white", height=430)
    st.plotly_chart(fig, width="stretch")

    visible_columns = [column for column in ["Date", "NetPay", "GrossPay", "Bonus", "Relocation", "TaxCode", "TaxBasis"] if column in payslips]
    st.dataframe(
        payslips[visible_columns].sort_values("Date", ascending=False).style.format(
            {column: "GBP {:,.0f}" for column in ["NetPay", "GrossPay", "Bonus", "Relocation"]}
        ),
        width="stretch",
        hide_index=True,
    )


def render_pension(all_payslips: pd.DataFrame, period_payslips: pd.DataFrame) -> None:
    st.subheader("Pension plan")
    if all_payslips.empty:
        st.info("Nao ha dados de pension disponiveis.")
        return

    monthly = all_payslips.groupby("Month", as_index=False)[
        ["EmployeePensionContribution", "EmployerPensionMatch", "PensionContribution"]
    ].sum()
    monthly["Contribuicoes registradas"] = monthly["PensionContribution"].cumsum()
    pension_accumulated = monthly["Contribuicoes registradas"].iloc[-1]

    c1, c2, c3 = st.columns(3)
    c1.metric("Contribuicoes acumuladas", money(pension_accumulated))
    c2.metric("Sua contribuicao no periodo", money(period_payslips["EmployeePensionContribution"].sum()))
    c3.metric("Match Bloomberg no periodo", money(period_payslips["EmployerPensionMatch"].sum()))
    st.caption("O match da Bloomberg dobra apenas o sacrifício de salário. Contribuições de bônus entram no plano sem match.")

    left, right = st.columns(2)
    with left:
        contribution_long = monthly.melt(
            id_vars="Month",
            value_vars=["EmployeePensionContribution", "EmployerPensionMatch"],
            var_name="Componente",
            value_name="Valor",
        )
        contribution_long["Mes"] = contribution_long["Month"].map(month_name)
        fig = px.bar(
            contribution_long,
            x="Mes",
            y="Valor",
            color="Componente",
            barmode="stack",
            labels={"Mes": "Mes", "Valor": "GBP", "Componente": ""},
            title="Sua contribuicao e match Bloomberg por mes (GBP)",
            color_discrete_map={
                "EmployeePensionContribution": "#4c78a8",
                "EmployerPensionMatch": "#54a24b",
            },
        )
        fig.update_layout(template="plotly_white", height=370)
        st.plotly_chart(fig, width="stretch")
    with right:
        fig = px.line(
            monthly.assign(Mes=monthly["Month"].map(month_name)),
            x="Mes",
            y="Contribuicoes registradas",
            markers=True,
            labels={"Mes": "Mes", "Contribuicoes registradas": "GBP"},
            title="Aportes registrados desde o inicio dos dados (GBP)",
            color_discrete_sequence=["#54a24b"],
        )
        fig.update_layout(template="plotly_white", height=370)
        st.plotly_chart(fig, width="stretch")


def render_wealth(
    monthly: pd.DataFrame,
    history_monthly: pd.DataFrame,
    all_payslips: pd.DataFrame,
    gbp_brl_rate: float,
    rate_date: str,
    is_fallback_rate: bool,
) -> None:
    st.subheader("Patrimonio total")
    forecast_months = st.slider("Meses de projecao", min_value=1, max_value=36, value=12)
    monthly_savings = history_monthly["Saldo"].mean()
    pension_monthly = (
        all_payslips.groupby("Month", as_index=False)["PensionContribution"]
        .sum()["PensionContribution"]
        .tail(3)
        .mean()
    )
    pension_accumulated = all_payslips.loc[
        all_payslips["Month"] < WEALTH_TRACKING_START, "PensionContribution"
    ].sum()
    current_month = pd.Timestamp.today().to_period("M").to_timestamp()
    revolut_balance = REVOLUT_BALANCE_GBP
    pension_balance = pension_accumulated
    snapshots = [
        {
            "Data": WEALTH_TRACKING_START,
            "Patrimonio total": XP_ACCOUNT_BRL + gbp_brl_rate * (
                ISA_BALANCE_GBP + revolut_balance + pension_balance
            ),
            "Patrimonio liquido": XP_ACCOUNT_BRL + gbp_brl_rate * (
                ISA_BALANCE_GBP + revolut_balance
            ),
            "Revolut": revolut_balance,
            "Pension": pension_balance,
            "Tipo": "Ponto zero",
        }
    ]

    pension_by_month = all_payslips.groupby("Month")["PensionContribution"].sum()
    actual_months = monthly.loc[
        monthly["Month"].between(
            WEALTH_TRACKING_START, current_month - pd.DateOffset(months=1)
        )
    ].sort_values("Month")
    for row in actual_months.itertuples(index=False):
        revolut_balance += row.Saldo
        pension_balance += pension_by_month.get(row.Month, 0.0)
        snapshots.append(
            {
                "Data": row.Month + pd.offsets.MonthEnd(1),
                "Patrimonio total": XP_ACCOUNT_BRL + gbp_brl_rate * (
                    ISA_BALANCE_GBP + revolut_balance + pension_balance
                ),
                "Patrimonio liquido": XP_ACCOUNT_BRL + gbp_brl_rate * (
                    ISA_BALANCE_GBP + revolut_balance
                ),
                "Revolut": revolut_balance,
                "Pension": pension_balance,
                "Tipo": "Realizado",
            }
        )

    last_actual_revolut = revolut_balance
    last_actual_pension = pension_balance
    current_total = XP_ACCOUNT_BRL + gbp_brl_rate * (
        ISA_BALANCE_GBP + last_actual_revolut + last_actual_pension
    )
    current_liquid_total = XP_ACCOUNT_BRL + gbp_brl_rate * (
        ISA_BALANCE_GBP + last_actual_revolut
    )
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Patrimonio no ultimo ponto realizado", money_brl(current_total))
    c2.metric("Patrimonio com liquidez", money_brl(current_liquid_total))
    c3.metric("Cotacao atual GBP/BRL", f"R$ {gbp_brl_rate:,.4f}")
    c4.metric("Saldo mensal projetado para Revolut", money(monthly_savings))
    c5.metric("Aporte mensal previsto ao pension", money(pension_monthly))
    rate_status = "fallback" if is_fallback_rate else f"referencia da cotacao: {rate_date}"
    st.caption(
        f"Base no ponto zero: XP {money_brl(XP_ACCOUNT_BRL)}, ISA {money(ISA_BALANCE_GBP)}, "
        f"Revolut {money(REVOLUT_BALANCE_GBP)} e pension acumulado {money(pension_accumulated)}. "
        f"Cotacao {rate_status}."
    )

    for forecast_month in pd.date_range(current_month, periods=forecast_months, freq="MS"):
        revolut_balance += monthly_savings
        pension_balance += pension_monthly
        snapshots.append(
            {
                "Data": forecast_month + pd.offsets.MonthEnd(1),
                "Patrimonio total": XP_ACCOUNT_BRL + gbp_brl_rate * (
                    ISA_BALANCE_GBP + revolut_balance + pension_balance
                ),
                "Patrimonio liquido": XP_ACCOUNT_BRL + gbp_brl_rate * (
                    ISA_BALANCE_GBP + revolut_balance
                ),
                "Revolut": revolut_balance,
                "Pension": pension_balance,
                "Tipo": "Projecao",
            }
        )
    forecast = pd.DataFrame(snapshots)

    left, right = st.columns([1.35, 1])
    with left:
        fig = px.line(
            forecast,
            x="Data",
            y="Patrimonio total",
            color="Tipo",
            markers=True,
            labels={"Data": "Data", "Patrimonio total": "BRL", "Tipo": ""},
            title="Patrimonio realizado e projetado (BRL)",
            color_discrete_map={"Ponto zero": "#4c78a8", "Realizado": "#54a24b", "Projecao": "#d95f02"},
        )
        fig.update_layout(template="plotly_white", height=400)
        st.plotly_chart(fig, width="stretch")
    with right:
        composition = pd.DataFrame(
            {
                "Ativo": ["XP Brasil", "ISA", "Revolut", "Pension plan"],
                "Valor BRL": [
                    XP_ACCOUNT_BRL,
                    ISA_BALANCE_GBP * gbp_brl_rate,
                    last_actual_revolut * gbp_brl_rate,
                    last_actual_pension * gbp_brl_rate,
                ],
            }
        )
        fig = px.pie(
            composition,
            names="Ativo",
            values="Valor BRL",
            hole=0.55,
            title="Composicao no ultimo ponto realizado (BRL)",
        )
        fig.update_layout(template="plotly_white", height=400)
        st.plotly_chart(fig, width="stretch")

    fig = px.line(
        forecast,
        x="Data",
        y="Patrimonio liquido",
        color="Tipo",
        markers=True,
        labels={"Data": "Data", "Patrimonio liquido": "BRL", "Tipo": ""},
        title="Patrimonio com liquidez: XP, ISA e Revolut (BRL)",
        color_discrete_map={"Ponto zero": "#4c78a8", "Realizado": "#54a24b", "Projecao": "#d95f02"},
    )
    fig.update_layout(template="plotly_white", height=360)
    st.plotly_chart(fig, width="stretch")

    st.caption(
        "O ponto zero e setembro de 2026. Ao atualizar os CSVs, cada mes fechado vira um ponto realizado; "
        "os seguintes permanecem projetados. A projecao mantem a cotacao constante, nao considera retorno dos "
        "investimentos e adiciona a media mensal de saldo a Revolut e o aporte recorrente ao pension."
    )


def get_data() -> tuple[pd.DataFrame, pd.DataFrame] | None:
    st.sidebar.header("Fonte dos dados")
    source = st.sidebar.radio("Carregar dados", ["CSVs da pasta", "Enviar dois CSVs"])
    try:
        if source == "CSVs da pasta":
            if not DEFAULT_MOV_CSV.exists() or not DEFAULT_PAYSLIP_CSV.exists():
                st.sidebar.error("Os CSVs padrao nao foram encontrados em csv_exports.")
                return None
            return load_csv_files(DEFAULT_MOV_CSV.read_bytes(), DEFAULT_PAYSLIP_CSV.read_bytes())

        mov_file = st.sidebar.file_uploader("CSV Mov_sem_internas", type="csv")
        payslip_file = st.sidebar.file_uploader("CSV Payslip", type="csv")
        if mov_file is None or payslip_file is None:
            return None
        return load_csv_files(mov_file.getvalue(), payslip_file.getvalue())
    except Exception as error:
        st.error(f"Erro ao carregar os dados: {error}")
        return None


def main() -> None:
    st.title("Financas pessoais")
    st.caption("Leitura clara do periodo atual, seus gastos e a posicao dele no historico.")
    raw_data = get_data()
    if raw_data is None:
        st.info("Escolha uma fonte de dados na barra lateral.")
        st.stop()

    try:
        movements = clean_movements(raw_data[0])
        payslips = clean_payslips(raw_data[1])
    except ValueError as error:
        st.error(f"Erro nos dados: {error}")
        st.stop()

    monthly = build_monthly_data(movements, payslips)
    available_months = monthly["Month"].tolist()
    month_labels = [month_name(month) for month in available_months]
    st.sidebar.header("Periodo de analise")
    selected_labels = st.sidebar.select_slider(
        "Mes inicial e final",
        options=month_labels,
        value=(month_labels[-1], month_labels[-1]),
        key="analysis_period_latest_v2n",
    )
    start_index = month_labels.index(selected_labels[0])
    end_index = month_labels.index(selected_labels[1])
    selected_months = available_months[start_index : end_index + 1]
    comparison_options = available_months[: start_index + 1]
    default_comparison_month = pd.Timestamp("2026-04-01")
    comparison_default_index = (
        comparison_options.index(default_comparison_month)
        if default_comparison_month in comparison_options
        else 0
    )
    comparison_key = "comparison_start_apr_2026_v2"
    if comparison_key not in st.session_state:
        st.session_state[comparison_key] = comparison_options[comparison_default_index]
    comparison_start = st.sidebar.selectbox(
        "Comparar com historico a partir de",
        options=comparison_options,
        index=None,
        format_func=month_name,
        key=comparison_key,
        help="Define a partir de qual mes os blocos anteriores entram na comparacao.",
    )
    available_categories = sorted(movements["Categoria"].unique())
    default_fixed_categories = [
        category for category in SUGGESTED_FIXED_CATEGORIES if category in available_categories
    ]
    fixed_categories = st.sidebar.multiselect(
        "Categorias tratadas como fixas",
        options=available_categories,
        default=default_fixed_categories,
        help="Sugestao baseada na recorrencia de 2026. Ajuste conforme seus contratos e assinaturas.",
    )
    period_start = selected_months[0]
    period_end = selected_months[-1] + pd.offsets.MonthEnd(1)
    period_movements = movements[movements["Date"].between(period_start, period_end)]
    period_payslips = payslips[payslips["Date"].between(period_start, period_end)]
    period_monthly = monthly[monthly["Month"].isin(selected_months)]
    history_monthly = monthly[monthly["Month"].between(comparison_start, selected_months[-1])]
    history_movements = movements[movements["Month"].between(comparison_start, selected_months[-1])]
    comparison = build_comparison_periods(monthly, selected_months, comparison_start)
    category_benchmark = build_category_benchmark(movements, comparison)
    gbp_brl_rate, rate_date, is_fallback_rate = load_gbp_brl_rate()
    period_label = selected_period_label(selected_months)

    overview_tab, transactions_tab, comparison_tab, income_tab, pension_tab, wealth_tab = st.tabs(
        ["Visao geral", "Transacoes", "Comparacao", "Renda", "Pension", "Patrimonio"]
    )
    with overview_tab:
        render_overview(
            period_movements,
            period_monthly,
            history_monthly,
            comparison,
            category_benchmark,
            period_label,
        )
    with transactions_tab:
        render_transactions(
            movements,
            period_movements,
            history_movements,
            comparison,
            fixed_categories,
        )
    with comparison_tab:
        render_comparison(comparison, len(selected_months))
    with income_tab:
        render_income(period_payslips)
    with pension_tab:
        render_pension(payslips, period_payslips)
    with wealth_tab:
        render_wealth(
            monthly,
            history_monthly,
            payslips,
            gbp_brl_rate,
            rate_date,
            is_fallback_rate,
        )


if __name__ == "__main__":
    main()