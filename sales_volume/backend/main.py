from pathlib import Path
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.data_handler import load_sales_data, get_available_years, get_period_columns, MONTH_NAMES
from backend.analytics import (
    prepare_data, filter_data, get_overview, get_category_performance,
    get_merchant_performance, get_merchant_analysis, get_advanced_intelligence,
)
from backend.gemini_services import ask_gemini

app = FastAPI(title="Sales Volume Intelligence API", version="3.0.0")
BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"
app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])

@app.get("/", include_in_schema=False)
def dashboard_home():
    return FileResponse(FRONTEND_DIR / "index.html")

def parse_list(value):
    return [x.strip() for x in value.split(",") if x.strip()] if value else None

def filtered(year, months, categories, merchant_groups, merchant_names):
    raw = load_sales_data()
    return filter_data(raw, year, parse_list(months), parse_list(categories), parse_list(merchant_groups), parse_list(merchant_names))

@app.get("/api/health")
def health():
    try:
        df = load_sales_data()
        return {"status": "success", "message": "Sales Volume API is running", "source": "data/sales_volume.xlsx · Fixed", "rows": len(df), "years": get_available_years(df)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

@app.get("/api/filters")
def filters():
    try:
        df = prepare_data(load_sales_data())
        years = get_available_years(df)
        months_by_year = {
            y: sorted({
                str(c)[5:7] for c in df.columns
                if isinstance(c, str) and len(str(c)) == 7
                and str(c)[:4] == y and str(c)[4] == "-"
                and str(c)[5:7].isdigit() and 1 <= int(str(c)[5:7]) <= 12
            }) or [str(c)[5:7] for c in get_period_columns(df, y)]
            for y in years
        }
        clean = lambda s: sorted([str(x) for x in s.dropna().unique() if str(x).strip()])
        return {"years": years, "default_year": "2026" if "2026" in years else years[-1], "months": MONTH_NAMES, "months_by_year": months_by_year, "categories": clean(df.Category), "merchant_groups": clean(df["Merchant Group"]), "merchant_names": clean(df["Merchant Name2"])}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))

@app.get("/api/overview")
def overview(year: str = "2026", months: str | None = None, categories: str | None = None, merchant_groups: str | None = None, merchant_names: str | None = None):
    try:
        df, selected_year, selected_months = filtered(year, months, categories, merchant_groups, merchant_names)
        return {"status": "success", **get_overview(df, selected_year, selected_months)}
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc: raise HTTPException(status_code=500, detail=str(exc))

@app.get("/api/categories")
def categories(year: str = "2026", months: str | None = None, categories: str | None = None, merchant_groups: str | None = None, merchant_names: str | None = None):
    try:
        df, y, m = filtered(year, months, categories, merchant_groups, merchant_names)
        return {"status": "success", **get_category_performance(df, y, m)}
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc: raise HTTPException(status_code=500, detail=str(exc))

@app.get("/api/merchants")
def merchants(year: str = "2026", months: str | None = None, categories: str | None = None, merchant_groups: str | None = None, merchant_names: str | None = None, limit: int = Query(100, ge=1, le=1000)):
    try:
        df, y, m = filtered(year, months, categories, merchant_groups, merchant_names)
        data = get_merchant_performance(df, y, m)
        return {"status": "success", "total_records": len(data), "data": data[:limit]}
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc: raise HTTPException(status_code=500, detail=str(exc))

@app.get("/api/merchant-analysis")
def merchant_analysis(year: str = "2026", months: str | None = None, categories: str | None = None, merchant_groups: str | None = None, merchant_names: str | None = None):
    try:
        df, y, m = filtered(year, months, categories, merchant_groups, merchant_names)
        return {"status": "success", **get_merchant_analysis(df, y, m)}
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc: raise HTTPException(status_code=500, detail=str(exc))

@app.get("/api/intelligence/advanced")
def advanced_intelligence(year: str = "2026", months: str | None = None, categories: str | None = None, merchant_groups: str | None = None, merchant_names: str | None = None, base_month: str | None = None, compare_month: str | None = None, dependency_merchant: str | None = None, decline_pct: float = Query(-10, ge=-100, le=100)):
    try:
        df, y, m = filtered(year, months, categories, merchant_groups, merchant_names)
        return {"status": "success", **get_advanced_intelligence(df, y, m, base_month, compare_month, dependency_merchant, decline_pct)}
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc: raise HTTPException(status_code=500, detail=str(exc))

class ChatRequest(BaseModel):
    message: str
    year: str = "2026"
    months: list[str] | None = None
    categories: list[str] | None = None
    merchant_groups: list[str] | None = None
    merchant_names: list[str] | None = None

@app.post("/api/chat")
def chat(payload: ChatRequest):
    try:
        df, y, m = filter_data(load_sales_data(), payload.year, payload.months, payload.categories, payload.merchant_groups, payload.merchant_names)
        cols = [f"{y}-{x}" for x in m]
        total = float(df[cols].sum().sum())
        merchant = df.assign(_sales=df[cols].sum(axis=1)).groupby("Merchant Name2")._sales.sum().sort_values(ascending=False).head(10)
        summary = {"year": y, "months": m, "total_sales_idr": total, "active_merchants": int((df.assign(_sales=df[cols].sum(axis=1)).groupby("Merchant Name2")["_sales"].sum() > 0).sum()), "top_10_merchants": [{"merchant": str(k), "sales_idr": float(v)} for k,v in merchant.items()]}
        prev_cols = [f"{int(y)-1}-{x}" for x in m]
        if all(c in df.columns for c in prev_cols):
            prev_total = float(df[prev_cols].sum().sum())
            summary["previous_year_same_period_sales_idr"] = prev_total
            summary["yoy_growth_pct"] = ((total/prev_total-1)*100) if prev_total else None
        answer = ask_gemini(payload.message, summary)
        return {"status": "success", "answer": answer, "context": {"year": y, "months": m}}
    except RuntimeError as exc: raise HTTPException(status_code=503, detail=str(exc))
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc: raise HTTPException(status_code=500, detail=str(exc))
