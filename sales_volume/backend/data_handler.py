from pathlib import Path
from datetime import date, datetime
import pandas as pd

PROJECT_DIR = Path(__file__).resolve().parents[1]
EXCEL_FILE = PROJECT_DIR / "data" / "sales_volume.xlsx"
SOURCE_SHEET = "Fixed"
MONTH_NAMES = [
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December"
]
MONTH_ABBR = {m: m[:3] for m in MONTH_NAMES}
QUARTERS = {
    "January": "Q1", "February": "Q1", "March": "Q1",
    "April": "Q2", "May": "Q2", "June": "Q2",
    "July": "Q3", "August": "Q3", "September": "Q3",
    "October": "Q4", "November": "Q4", "December": "Q4",
}

def _period_from_column(column):
    """Normalize Excel date, timestamp, or YYYY-MM headers to YYYY-MM."""
    if isinstance(column, (pd.Timestamp, datetime, date)):
        return pd.Timestamp(column).strftime("%Y-%m")

    text = str(column).strip()
    if not text or text.casefold() in {"total", "grand total", "nat", "none"}:
        return None

    # Accept an already-normalized period label.
    if len(text) == 7 and text[4] == "-" and text[:4].isdigit() and text[5:7].isdigit():
        month = int(text[5:7])
        return text if 1 <= month <= 12 else None

    parsed = pd.to_datetime(text, errors="coerce")
    if pd.isna(parsed):
        return None
    return parsed.strftime("%Y-%m")

def load_sales_data():
    if not EXCEL_FILE.exists():
        raise FileNotFoundError(f"Excel workbook not found: {EXCEL_FILE}")

    try:
        df = pd.read_excel(EXCEL_FILE, sheet_name=SOURCE_SHEET, engine="openpyxl")
    except ValueError as exc:
        raise ValueError(f"Worksheet '{SOURCE_SHEET}' was not found in {EXCEL_FILE.name}. Ensure the correct workbook is saved in the data folder.") from exc

    df.columns = [str(c).strip() if isinstance(c, str) else c for c in df.columns]
    required = ["Merchant Name2", "Merchant Group"]
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"Required columns are missing from worksheet {SOURCE_SHEET}: {missing}")

    df = df.dropna(how="all").copy()
    df["Merchant Name2"] = df["Merchant Name2"].astype("string").str.strip()
    df["Merchant Group"] = df["Merchant Group"].astype("string").str.strip()
    invalid = {"", "nan", "none", "null", "#name?", "grand total", "total"}
    keep = ~df["Merchant Name2"].str.casefold().fillna("").isin(invalid)
    keep &= ~df["Merchant Group"].str.casefold().fillna("").isin({"grand total", "total"})
    df = df.loc[keep].copy()
    df["Merchant Name2"] = df["Merchant Name2"].fillna("Unmapped Merchant")
    df["Merchant Group"] = df["Merchant Group"].fillna("Unmapped")

    period_map = {}
    for col in list(df.columns):
        period = _period_from_column(col)
        if period:
            period_map[col] = period
    if not period_map:
        raise ValueError(f"No valid date-period columns were found in worksheet '{SOURCE_SHEET}'.")

    rename = {old: new for old, new in period_map.items()}
    df = df.rename(columns=rename)
    period_cols = sorted(set(period_map.values()))
    # If duplicate date headers exist, combine them rather than silently losing values.
    for period in period_cols:
        matching = [c for c in df.columns if c == period]
        if len(matching) > 1:
            df[period] = df[matching].apply(pd.to_numeric, errors="coerce").fillna(0).sum(axis=1)
            df = df.loc[:, ~df.columns.duplicated()]
        else:
            df[period] = pd.to_numeric(df[period], errors="coerce").fillna(0)

    df = df[["Merchant Name2", "Merchant Group"] + period_cols].copy()
    df.attrs["period_columns"] = period_cols
    df.attrs["years"] = sorted({p[:4] for p in period_cols})
    return df.reset_index(drop=True)

def get_period_columns(df, year=None):
    cols = df.attrs.get("period_columns") or [c for c in df.columns if isinstance(c, str) and len(c) == 7 and c[4] == "-"]
    if year is not None:
        return [c for c in cols if c.startswith(str(year))]
    return list(cols)

def get_available_years(df):
    return sorted({c[:4] for c in get_period_columns(df)})
