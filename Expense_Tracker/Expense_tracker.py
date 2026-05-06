from flask import Flask , render_template,request,jsonify
import sqlite3 ,os,json
from datetime import datetime,date,timedelta
from collections import defaultdict

app = Flask(__name__)

DB = os.path.join(os.path.dirname(__file__),"expense.db")

def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as db:
        db.executescript("""
CREATE TABLE IF NOT EXISTS expenses (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    title    TEXT    NOT NULL,
    amount   REAL    NOT NULL,
    category TEXT    NOT NULL,
    date     TEXT    NOT NULL,
    note     TEXT,
    type     TEXT DEFAULT 'expense'
);

CREATE TABLE IF NOT EXISTS budgets (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    category TEXT    NOT NULL UNIQUE,
    monthly  REAL    NOT NULL
);
""")
    tables = db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    print("TABLES:", tables)

@app.route("/")
def index():
    return render_template("index.html")
 
@app.route("/api/expenses", methods=["GET"])
def get_expenses():
    with get_db() as db:
        rows = db.execute("SELECT * FROM expenses ORDER BY date DESC, id DESC").fetchall()
    return jsonify([dict(r) for r in rows])
 
@app.route("/api/expenses", methods=["POST"])
def add_expense():
    d = request.json
    with get_db() as db:
        db.execute(
            "INSERT INTO expenses (title, amount, category, date, note, type) VALUES (?,?,?,?,?,?)",
            (d["title"], float(d["amount"]), d["category"], d["date"], d.get("note",""), d.get("type","expense"))
        )
    return jsonify({"ok": True})
 
@app.route("/api/expenses/<int:eid>", methods=["DELETE"])
def delete_expense(eid):
    with get_db() as db:
        db.execute("DELETE FROM expenses WHERE id=?", (eid,))
    return jsonify({"ok": True})
 
@app.route("/api/dashboard")
def dashboard():
    today = date.today().isoformat()
    month_start = date.today().replace(day=1).isoformat()
 
    with get_db() as db:
        all_tx = [dict(r) for r in db.execute("SELECT * FROM expenses ORDER BY date DESC").fetchall()]
 
    expenses  = [t for t in all_tx if t["type"]=="expense"]
    incomes   = [t for t in all_tx if t["type"]=="income"]
 
    month_exp = sum(t["amount"] for t in expenses if t["date"] >= month_start)
    month_inc = sum(t["amount"] for t in incomes  if t["date"] >= month_start)
    today_exp = sum(t["amount"] for t in expenses if t["date"] == today)
    balance   = month_inc - month_exp
 
    # Week data
    week_data = []
    for i in range(6, -1, -1):
        d = (date.today() - timedelta(days=i))
        amt = sum(t["amount"] for t in expenses if t["date"] == d.isoformat())
        week_data.append({"label": d.strftime("%a"), "value": round(amt, 2)})
 
    # Top categories
    cat_totals = defaultdict(float)
    for t in expenses:
        if t["date"] >= month_start:
            cat_totals[t["category"]] += t["amount"]
    top_cats = sorted([{"category":k,"amount":round(v,2)} for k,v in cat_totals.items()], key=lambda x:-x["amount"])[:6]
 
    return jsonify({
        "month_expense": round(month_exp, 2),
        "month_income":  round(month_inc, 2),
        "balance":       round(balance, 2),
        "today_expense": round(today_exp, 2),
        "week_data":     week_data,
        "top_cats":      top_cats,
        "recent":        all_tx[:8],
        "transactions":  all_tx,
    })
 
@app.route("/api/budgets", methods=["GET"])
def get_budgets():
    month_start = date.today().replace(day=1).isoformat()
    with get_db() as db:
        budgets = [dict(r) for r in db.execute("SELECT * FROM budgets ORDER BY category").fetchall()]
        exps    = db.execute(
            "SELECT category, SUM(amount) as total FROM expenses WHERE type='expense' AND date>=? GROUP BY category",
            (month_start,)
        ).fetchall()
    spent = {r["category"]: round(r["total"],2) for r in exps}
    return jsonify({"budgets": budgets, "spent": spent})
 
@app.route("/api/budgets", methods=["POST"])
def save_budget():
    d = request.json
    with get_db() as db:
        db.execute(
            "INSERT INTO budgets (category, monthly) VALUES (?,?) ON CONFLICT(category) DO UPDATE SET monthly=excluded.monthly",
            (d["category"], float(d["monthly"]))
        )
    return jsonify({"ok": True})
 
@app.route("/api/reports")
def reports():
    with get_db() as db:
        all_tx = [dict(r) for r in db.execute("SELECT * FROM expenses").fetchall()]
 
    expenses = [t for t in all_tx if t["type"]=="expense"]
    incomes  = [t for t in all_tx if t["type"]=="income"]
 
    total_exp = sum(t["amount"] for t in expenses)
    total_inc = sum(t["amount"] for t in incomes)
 
    # Monthly last 6 months
    monthly = defaultdict(float)
    for t in expenses:
        key = t["date"][:7]
        monthly[key] += t["amount"]
    monthly_data = []
    for i in range(5, -1, -1):
        d = date.today().replace(day=1) - timedelta(days=i*28)
        key = d.strftime("%Y-%m")
        monthly_data.append({"label": d.strftime("%b"), "value": round(monthly.get(key,0),2)})
 
    months_with_data = len([m for m in monthly_data if m["value"] > 0])
    avg_month = round(total_exp / max(months_with_data, 1), 2)
 
    cat_totals = defaultdict(float)
    for t in expenses:
        cat_totals[t["category"]] += t["amount"]
    cat_summary = sorted([{"category":k,"amount":round(v,2)} for k,v in cat_totals.items()], key=lambda x:-x["amount"])
 
    return jsonify({
        "total_expense": round(total_exp,2),
        "total_income":  round(total_inc,2),
        "avg_month":     avg_month,
        "tx_count":      len(all_tx),
        "monthly_data":  monthly_data,
        "cat_summary":   cat_summary,
    })
 
# ── Run ────────────────────────────────────────────────────────────────────────
 
if __name__ == "__main__":
    init_db()
    import socket
    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)
    print("\n" + "═"*55)
    print("  💰  ExpenseTrack Pro  —  Starting Server")
    print("═"*55)
    print(f"  💻  Laptop:  http://localhost:5000")
    print(f"  📱  Mobile:  http://{local_ip}:5000  (same WiFi)")
    print("═"*55 + "\n")
    app.run(host="0.0.0.0", port=5000, debug=False)