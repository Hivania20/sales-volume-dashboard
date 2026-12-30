import pandas as pd
from backend.data_handler import MONTH_NAMES, QUARTERS, get_period_columns, get_available_years

from backend.category_mapping import CATEGORY_ORDER, get_category

def prepare_data(df):
    result = df.copy()
    result["Merchant Name2"] = result["Merchant Name2"].astype("string").str.strip()
    result["Merchant Group"] = result["Merchant Group"].fillna("Unmapped").astype("string").str.strip()
    # Category is sourced only from the user's merchant mapping file.
    result["Category"] = [
        get_category(name, group)
        for name, group in zip(result["Merchant Name2"], result["Merchant Group"])
    ]
    for col in get_period_columns(result):
        result[col] = pd.to_numeric(result[col], errors="coerce").fillna(0)
    return result

def filter_data(df, year=None, months=None, categories=None, merchant_groups=None, merchant_names=None):
    result = prepare_data(df)
    years = get_available_years(result)
    selected_year = str(year) if year is not None else ("2026" if "2026" in years else years[-1])
    if selected_year not in years:
        raise ValueError(f"Year {selected_year} is unavailable. Available years: {', '.join(years)}")

    if categories:
        result = result[result["Category"].astype(str).isin([str(x) for x in categories])]
    if merchant_groups:
        result = result[result["Merchant Group"].astype(str).isin([str(x) for x in merchant_groups])]
    if merchant_names:
        result = result[result["Merchant Name2"].astype(str).isin([str(x) for x in merchant_names])]

    # Resolve month values consistently (01, 1, March, MARCH) against actual YYYY-MM columns.
    period_columns = [
        str(c) for c in result.columns
        if isinstance(c, str) and len(c) == 7 and c[:4] == selected_year
        and c[4] == "-" and c[5:7].isdigit() and 1 <= int(c[5:7]) <= 12
    ]
    if not period_columns:
        period_columns = [str(c) for c in get_period_columns(df, selected_year)]
    available = sorted({c[5:7] for c in period_columns})
    month_lookup = {name.lower(): f"{i:02d}" for i, name in enumerate(MONTH_NAMES, 1)}
    selected = []
    for item in (months or available):
        raw = str(item).strip()
        if raw.isdigit():
            month = f"{int(raw):02d}" if 1 <= int(raw) <= 12 else None
        else:
            month = month_lookup.get(raw.lower())
        if month in available and month not in selected:
            selected.append(month)
    if not selected:
        raise ValueError(f"No valid monthly data is available for {selected_year}. Check the Fixed worksheet date columns.")
    return result, selected_year, selected

def month_label(month_num):
    return MONTH_NAMES[int(month_num)-1]

def period_cols(year, months):
    return [f"{year}-{m}" for m in months]

def monthly_long(df, year, months=None):
    cols = get_period_columns(df, year)
    if months:
        cols = [f"{year}-{m}" for m in months if f"{year}-{m}" in cols]
    id_cols = ["Merchant Name2", "Merchant Group", "Category"]
    long_df = df[id_cols + cols].melt(id_vars=id_cols, value_vars=cols, var_name="Period", value_name="Sales Volume (IDR)")
    long_df["MonthNum"] = long_df["Period"].str[-2:]
    long_df["Month"] = long_df["MonthNum"].astype(int).map(lambda n: MONTH_NAMES[n-1])
    long_df["Quarter"] = long_df["Month"].map(QUARTERS)
    long_df["Sales Volume (IDR)"] = pd.to_numeric(long_df["Sales Volume (IDR)"], errors="coerce").fillna(0)
    return long_df

def calculate_total(df, year, months):
    cols = period_cols(year, months)
    return float(df[cols].sum().sum())

def get_overview(df, year, months):
    cols = period_cols(year, months)
    monthly = {month_label(m): float(df[f"{year}-{m}"].sum()) for m in months}
    total = float(df[cols].sum().sum())
    merchant_sales = df.assign(_total=df[cols].sum(axis=1)).groupby("Merchant Name2")[["_total"]].sum()['_total'].sort_values(ascending=False)
    prev_year = str(int(year)-1)
    prev_cols = period_cols(prev_year, months)
    has_previous = all(c in df.columns for c in prev_cols)
    prev_monthly = {month_label(m): float(df[f"{prev_year}-{m}"].sum()) for m in months} if has_previous else {}
    prev_total = float(df[prev_cols].sum().sum()) if has_previous else None
    yoy = ((total / prev_total - 1) * 100) if prev_total not in (None, 0) else None
    active = int((df.assign(_active_sales=df[cols].sum(axis=1)).groupby("Merchant Name2")["_active_sales"].sum() > 0).sum())
    return {
        "year": year, "comparison_year": prev_year if has_previous else None,
        "total_sales": total, "previous_total_sales": prev_total, "yoy_growth_pct": yoy,
        "merchant_count": active, "monthly_sales": monthly, "comparison_monthly_sales": prev_monthly,
        "average_monthly_sales": total / max(1, len(months)),
        "top_merchants": [{"merchant": str(k), "sales": float(v)} for k, v in merchant_sales.head(10).items()],
        "selected_months": months,
    }

def get_category_performance(df, year, months):
    cols = period_cols(year, months)
    grouped = df.groupby("Category")[cols].sum()
    grouped["sales"] = grouped[cols].sum(axis=1)
    total = float(grouped["sales"].sum())
    previous_year = str(int(year) - 1)
    previous_cols = period_cols(previous_year, months)
    has_previous = all(c in df.columns for c in previous_cols)
    previous = df.groupby("Category")[previous_cols].sum().sum(axis=1) if has_previous else pd.Series(dtype=float)
    rows = []
    for category, row in grouped.sort_values("sales", ascending=False).iterrows():
        current_sales = float(row.sales)
        previous_sales = float(previous.get(category, 0)) if has_previous else None
        yoy = ((current_sales / previous_sales - 1) * 100) if previous_sales not in (None, 0) else (0.0 if previous_sales == 0 and current_sales == 0 else None)
        rows.append({
            "category": str(category), "sales": current_sales,
            "contribution_pct": current_sales / total * 100 if total else 0,
            "previous_year_sales": previous_sales, "yoy_growth_pct": yoy,
        })
    monthly_trend = []
    for month in months:
        col = f"{year}-{month}"
        values = df.groupby("Category")[col].sum()
        monthly_trend.append({"month": month_label(month), **{str(k): float(v) for k, v in values.items()}})
    return {"rows": rows, "monthly_trend": monthly_trend, "comparison_year": previous_year if has_previous else None}

def get_merchant_performance(df, year, months):
    cols = period_cols(year, months)
    grouped = df.groupby(["Merchant Name2", "Merchant Group", "Category"], dropna=False)[cols].sum().reset_index()
    grouped["sales"] = grouped[cols].sum(axis=1)
    total = float(grouped.sales.sum())
    grouped["contribution_pct"] = grouped.sales / total * 100 if total else 0
    grouped = grouped.sort_values("sales", ascending=False)
    return [{"merchant": str(r["Merchant Name2"]), "merchant_group": str(r["Merchant Group"]), "category": str(r["Category"]), "sales": float(r.sales), "contribution_pct": float(r.contribution_pct)} for _, r in grouped.iterrows()]

def get_merchant_analysis(df, year, months):
    long_df = monthly_long(df, year, months)
    monthly = long_df.groupby(["Month", "Merchant Name2"], as_index=False)["Sales Volume (IDR)"].sum()
    quarterly = long_df.groupby(["Quarter", "Merchant Name2"], as_index=False)["Sales Volume (IDR)"].sum()
    month_rank = []
    for m in months:
        label = month_label(m)
        part = monthly[monthly.Month == label].sort_values("Sales Volume (IDR)", ascending=False).head(10)
        month_rank.append({"period": label, "rows": [{"merchant": r["Merchant Name2"], "sales": float(r["Sales Volume (IDR)"])} for _, r in part.iterrows()]})
    quarter_rank = []
    for q in ["Q1", "Q2", "Q3", "Q4"]:
        part = quarterly[quarterly.Quarter == q].sort_values("Sales Volume (IDR)", ascending=False).head(10)
        if not part.empty:
            quarter_rank.append({"period": q, "rows": [{"merchant": r["Merchant Name2"], "sales": float(r["Sales Volume (IDR)"])} for _, r in part.iterrows()]})
    current_cols = period_cols(year, months)
    previous_year = str(int(year) - 1)
    previous_cols = period_cols(previous_year, months)
    has_previous = all(c in df.columns for c in previous_cols)
    current_by_merchant = df.groupby("Merchant Name2")[current_cols].sum().sum(axis=1)
    previous_by_merchant = df.groupby("Merchant Name2")[previous_cols].sum().sum(axis=1) if has_previous else pd.Series(dtype=float)
    merchant_yoy = []
    for merchant, current_sales in current_by_merchant.sort_values(ascending=False).items():
        previous_sales = float(previous_by_merchant.get(merchant, 0)) if has_previous else None
        current_sales = float(current_sales)
        yoy = ((current_sales / previous_sales - 1) * 100) if previous_sales not in (None, 0) else (0.0 if previous_sales == 0 and current_sales == 0 else None)
        merchant_yoy.append({
            "merchant": str(merchant), "sales": current_sales,
            "previous_year_sales": previous_sales, "yoy_growth_pct": yoy,
        })
    return {
        "monthly_rankings": month_rank, "quarterly_rankings": quarter_rank,
        "merchant_options": sorted(long_df["Merchant Name2"].dropna().unique().tolist()),
        "monthly_rows": [{"month": r.Month, "merchant": r["Merchant Name2"], "sales": float(r["Sales Volume (IDR)"])} for _, r in monthly.iterrows()],
        "merchant_yoy": merchant_yoy, "comparison_year": previous_year if has_previous else None,
    }

def get_advanced_intelligence(df, year, months, base_month=None, compare_month=None, dependency_merchant=None, decline_pct=10):
    cols = period_cols(year, months)
    total = float(df[cols].sum().sum())
    merchant_totals = df.groupby("Merchant Name2")[cols].sum().sum(axis=1).sort_values(ascending=False)
    contribution = merchant_totals / total * 100 if total else merchant_totals * 0
    concentration = [{"merchant": str(k), "sales": float(merchant_totals[k]), "contribution_pct": float(contribution[k]), "cumulative_pct": float(contribution.iloc[:i+1].sum())} for i, k in enumerate(merchant_totals.index[:20])]
    selected_base = base_month if base_month in months else (months[-2] if len(months) > 1 else None)
    selected_compare = compare_month if compare_month in months else (months[-1] if len(months) > 1 else None)
    movers, growth = [], None
    base_total = compare_total = net_change = 0.0
    if selected_base and selected_compare and selected_base != selected_compare:
        bcol, ccol = f"{year}-{selected_base}", f"{year}-{selected_compare}"
        piv = df.groupby("Merchant Name2")[[bcol, ccol]].sum()
        piv["change"] = piv[ccol] - piv[bcol]
        base_total, compare_total = float(piv[bcol].sum()), float(piv[ccol].sum())
        net_change = compare_total - base_total
        growth = (net_change / base_total * 100) if base_total else None
        piv = piv.sort_values("change", ascending=False)
        ordered = list(piv.head(5).iterrows()) + list(piv.tail(5).iterrows())
        for name, row in ordered:
            base, current = float(row[bcol]), float(row[ccol])
            movers.append({"merchant": str(name), "base_sales": base, "current_sales": current, "change": float(row.change), "change_pct": ((current/base-1)*100 if base else (100.0 if current else 0.0))})
    monthly_totals = {m: float(df[f"{year}-{m}"].sum()) for m in months}
    anomaly = []
    for i, m in enumerate(months):
        prior_vals = [monthly_totals[x] for x in months[max(0, i-3):i]]
        avg = sum(prior_vals)/3 if len(prior_vals) == 3 else None
        std = pd.Series(prior_vals).std() if len(prior_vals) == 3 else None
        val = monthly_totals[m]
        z = (val-avg)/std if avg is not None and std not in (None, 0) else None
        anomaly.append({"month": month_label(m), "sales": val, "prior_3m_average": avg, "deviation_pct": ((val/avg-1)*100 if avg not in (None, 0) else None), "z_score": float(z) if z is not None else None, "flag": bool(z is not None and abs(z) >= 2)})
    dep_sales = float(merchant_totals.get(dependency_merchant, 0)) if dependency_merchant else 0.0
    dep_share = dep_sales/total*100 if total else 0
    change_pct = max(-100.0, min(100.0, float(decline_pct)))
    sales_impact = dep_sales * change_pct / 100.0
    projected_total = max(0.0, total + sales_impact)
    projected_merchant_sales = max(0.0, dep_sales + sales_impact)
    projected_contribution = (projected_merchant_sales / projected_total * 100) if projected_total else 0.0
    top5, top10, top20 = float(contribution.head(5).sum()), float(contribution.head(10).sum()), float(contribution.head(20).sum())
    return {
        "year": year, "months": months, "total_sales": total, "active_merchants": int((merchant_totals > 0).sum()),
        "top5_share": top5, "average_sales_per_merchant": total/max(1, len(merchant_totals)),
        "base_month": selected_base,
        "compare_month": selected_compare,
        "base_sales": base_total, "compare_sales": compare_total, "net_change": net_change, "growth_pct": growth,
        "movers": movers, "concentration": concentration, "top10_share": top10, "top20_share": top20,
        "monthly_pattern": [{"month": month_label(m), "sales": monthly_totals[m]} for m in months], "anomalies": anomaly,
        "dependency": {"merchant": dependency_merchant, "merchant_sales": dep_sales, "contribution_pct": dep_share, "decline_pct": change_pct, "estimated_sales_loss": -sales_impact, "sales_impact": sales_impact, "projected_total_sales": projected_total, "projected_contribution_pct": projected_contribution},
        "merchant_options": sorted(merchant_totals.index.tolist()),
    }
