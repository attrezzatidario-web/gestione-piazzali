import os
import sqlite3
from datetime import datetime
from pathlib import Path

import pandas as pd
import openpyxl
from flask import Flask, render_template, request, redirect, url_for, flash, send_file

APP_DIR = Path(__file__).resolve().parent
RENDER_DISK = os.environ.get("RENDER_DISK_MOUNT_PATH")
DATA_DIR = Path(RENDER_DISK) if RENDER_DISK else APP_DIR
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "data.db"
UPLOAD_DIR = DATA_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "change-me-please")  # set in prod


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS uploads (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        original_filename TEXT NOT NULL,
        stored_path TEXT NOT NULL,
        year INTEGER NOT NULL,
        uploaded_at TEXT NOT NULL
    )
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS rows (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        upload_id INTEGER NOT NULL,
        year INTEGER NOT NULL,
        month TEXT NOT NULL,
        piazzale TEXT NOT NULL,
        numero INTEGER,
        articolo TEXT,
        quantita_richiesta REAL,
        FOREIGN KEY(upload_id) REFERENCES uploads(id)
    )
    """)
    # indexes
    cur.execute("CREATE INDEX IF NOT EXISTS idx_rows_ymp ON rows(year, month, piazzale)")
    conn.commit()
    conn.close()


MONTH_ORDER = [
    "GENNAIO","FEBBRAIO","MARZO","APRILE","MAGGIO","GIUGNO",
    "LUGLIO","AGOSTO","SETTEMBRE","OTTOBRE","NOVEMBRE","DICEMBRE"
]


def parse_excel_to_rows(xlsx_path: Path, year: int):
    """
    Reads all sheets except a sheet named 'NULL' (case-insensitive).
    Expected layout per sheet (month):
      - Row 1 contains piazzale names in blocks of 4 columns
      - For each piazzale block:
          col+0: Numero
          col+1: Nome articolo
          col+2: Quantità richiesta
          col+3: (ignored)
      - Data starts at row 3 until blank.
    Ignores global columns like 'TOTALE DISPONIBILE' and 'DA ORDINARE' if present.
    """
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    all_rows = []
    for sheet_name in wb.sheetnames:
        if sheet_name.strip().upper() == "NULL":
            continue
        ws = wb[sheet_name]
        month = sheet_name.strip().upper()

        # identify piazzale blocks from row 1
        headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
        piazzali = []
        for c, val in enumerate(headers, start=1):
            if isinstance(val, str) and val.strip():
                v = val.strip().upper()
                if v in {"TOTALE RICHIESTO", "COD", "TOTALE DISPONIBILE", "DA ORDINARE"}:
                    continue
                piazzali.append((v, c))

        # for each piazzale, read block columns
        for piazzale, start_col in piazzali:
            for r in range(3, ws.max_row + 1):
                num = ws.cell(r, start_col).value
                art = ws.cell(r, start_col + 1).value
                qty = ws.cell(r, start_col + 2).value

                # stop if all empty for this row
                if num is None and art is None and qty is None:
                    # but don't break too early if there are occasional blanks; use a soft stop
                    continue

                # normalize
                try:
                    numero = int(num) if num is not None and str(num).strip() != "" else None
                except Exception:
                    numero = None
                articolo = str(art).strip() if art is not None else None
                try:
                    quantita = float(qty) if qty is not None and str(qty).strip() != "" else None
                except Exception:
                    quantita = None

                # keep rows only if at least articolo or numero exists
                if numero is None and (articolo is None or articolo == "") and quantita is None:
                    continue

                all_rows.append({
                    "year": year,
                    "month": month,
                    "piazzale": piazzale,
                    "numero": numero,
                    "articolo": articolo,
                    "quantita_richiesta": quantita
                })

    return all_rows


@app.route("/")
def index():
    return redirect(url_for("dashboard"))


@app.route("/upload", methods=["GET", "POST"])
def upload():
    init_db()
    if request.method == "POST":
        year = request.form.get("year", "").strip()
        f = request.files.get("file")
        if not year.isdigit():
            flash("Inserisci un anno valido (es. 2026).", "danger")
            return redirect(url_for("upload"))
        year = int(year)
        if not f or f.filename == "":
            flash("Seleziona un file Excel .xlsx da caricare.", "danger")
            return redirect(url_for("upload"))
        if not f.filename.lower().endswith(".xlsx"):
            flash("Formato non valido: carica un file .xlsx.", "danger")
            return redirect(url_for("upload"))

        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        stored_name = f"{ts}_{f.filename}"
        stored_path = UPLOAD_DIR / stored_name
        f.save(stored_path)

        # parse
        try:
            rows = parse_excel_to_rows(stored_path, year=year)
        except Exception as e:
            stored_path.unlink(missing_ok=True)
            flash(f"Errore durante la lettura del file: {e}", "danger")
            return redirect(url_for("upload"))

        if not rows:
            flash("Nessun dato trovato. Controlla il file (fogli e layout).", "warning")
            return redirect(url_for("upload"))

        conn = get_db()
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO uploads(original_filename, stored_path, year, uploaded_at) VALUES (?,?,?,?)",
            (f.filename, str(stored_path), year, datetime.now().isoformat(timespec="seconds"))
        )
        upload_id = cur.lastrowid

        cur.executemany(
            """INSERT INTO rows(upload_id, year, month, piazzale, numero, articolo, quantita_richiesta)
               VALUES (?,?,?,?,?,?,?)""",
            [(upload_id, r["year"], r["month"], r["piazzale"], r["numero"], r["articolo"], r["quantita_richiesta"])
             for r in rows]
        )
        conn.commit()
        conn.close()

        flash(f"Caricato e importato: {f.filename} (anno {year}).", "success")
        return redirect(url_for("dashboard"))

    return render_template("upload.html", month_order=MONTH_ORDER)


@app.route("/dashboard", methods=["GET"])
def dashboard():
    init_db()
    conn = get_db()

    years = [r["year"] for r in conn.execute("SELECT DISTINCT year FROM rows ORDER BY year DESC").fetchall()]
    months = [r["month"] for r in conn.execute("SELECT DISTINCT month FROM rows").fetchall()]
    # sort months by month order if possible
    months_sorted = sorted(months, key=lambda m: MONTH_ORDER.index(m) if m in MONTH_ORDER else 999)

    year = request.args.get("year")
    month = request.args.get("month")
    piazzale = request.args.get("piazzale")

    selected_year = int(year) if year and year.isdigit() else (years[0] if years else None)
    selected_month = month if month else (months_sorted[0] if months_sorted else None)

    piazzali = []
    if selected_year and selected_month:
        piazzali = [r["piazzale"] for r in conn.execute(
            "SELECT DISTINCT piazzale FROM rows WHERE year=? AND month=? ORDER BY piazzale",
            (selected_year, selected_month)
        ).fetchall()]

    selected_piazzale = piazzale if piazzale else (piazzali[0] if piazzali else None)

    data = []
    if selected_year and selected_month and selected_piazzale:
        data = conn.execute(
            """SELECT numero, articolo, quantita_richiesta
               FROM rows
               WHERE year=? AND month=? AND piazzale=?
               ORDER BY (numero IS NULL), numero ASC, articolo ASC""",
            (selected_year, selected_month, selected_piazzale)
        ).fetchall()

    conn.close()

    return render_template(
        "dashboard.html",
        years=years,
        months=months_sorted,
        piazzali=piazzali,
        selected_year=selected_year,
        selected_month=selected_month,
        selected_piazzale=selected_piazzale,
        data=data
    )


@app.route("/export.csv")
def export_csv():
    init_db()
    year = request.args.get("year")
    month = request.args.get("month")
    piazzale = request.args.get("piazzale")
    if not (year and year.isdigit() and month and piazzale):
        flash("Seleziona anno/mese/piazzale prima di esportare.", "warning")
        return redirect(url_for("dashboard"))

    year = int(year)
    conn = get_db()
    rows = conn.execute(
        """SELECT numero, articolo, quantita_richiesta
           FROM rows
           WHERE year=? AND month=? AND piazzale=?
           ORDER BY (numero IS NULL), numero ASC, articolo ASC""",
        (year, month, piazzale)
    ).fetchall()
    conn.close()

    df = pd.DataFrame(rows, columns=["numero", "articolo", "quantita_richiesta"])
    out_path = APP_DIR / "export.csv"
    df.to_csv(out_path, index=False, encoding="utf-8-sig")

    return send_file(out_path, as_attachment=True, download_name=f"{year}_{month}_{piazzale}.csv")


if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=5000, debug=True)
