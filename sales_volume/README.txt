BANK MEGA SALES VOLUME DASHBOARD - FIX PACKAGE

This package contains the updated files and the supplied workbook.

Folder layout:
  backend/main.py
  backend/analytics.py
  backend/data_handler.py
  backend/gemini_services.py
  backend/__init__.py
  frontend/index.html
  frontend/app.js
  frontend/style.css
  data/sales_volume.xlsx

IMPORTANT:
1. Back up your existing dashboard folder first.
2. Copy the contents of this package into the root of your existing project,
   preserving the backend, frontend, and data folders.
3. The workbook is intentionally named data/sales_volume.xlsx because
   backend/data_handler.py reads that exact path and the Fixed worksheet.
4. Keep your existing backend/.env file; it is not included in this package.
5. Start the API from the project root using your existing run command.

Verified locally against the supplied workbook:
- Fixed worksheet loads successfully (147 merchant rows).
- Years detected: 2025 and 2026.
- April 2026 filter returns sales of Rp 5,670,265,816.
- April 2026 active unique merchant names with positive sales: 68.
- Overview, categories, filters, and advanced intelligence API endpoints return HTTP 200.

The 68 active merchants figure is calculated from distinct Merchant Name2 values
whose selected-period sales total is greater than zero.
