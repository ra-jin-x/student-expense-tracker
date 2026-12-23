import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

from flask import Flask, abort, redirect, render_template_string, request, url_for


app = Flask(__name__)
DATABASE = Path(os.environ.get("EXPENSE_DB_PATH", Path(__file__).with_name("expenses.db")))
CATEGORIES = [
		"Food",
		"Transport",
		"Books & supplies",
		"Rent",
		"Utilities",
		"Entertainment",
		"Health",
		"Other",
]


@contextmanager
def get_db():
		connection = sqlite3.connect(DATABASE)
		connection.row_factory = sqlite3.Row
		try:
			with connection:
				yield connection
		finally:
			connection.close()


def initialize_database():
		DATABASE.parent.mkdir(parents=True, exist_ok=True)
		with get_db() as connection:
				connection.execute(
						"""CREATE TABLE IF NOT EXISTS expenses (
								id INTEGER PRIMARY KEY AUTOINCREMENT,
								description TEXT NOT NULL,
								amount_cents INTEGER NOT NULL CHECK (amount_cents > 0),
								category TEXT NOT NULL,
								spent_on TEXT NOT NULL
						)"""
				)


def valid_month(value):
		try:
				datetime.strptime(value, "%Y-%m")
				return value
		except (TypeError, ValueError):
				return None


def format_amount(cents):
		return f"{cents / 100:,.2f}"


@app.get("/")
def dashboard():
		today = date.today()
		month = valid_month(request.args.get("month")) or today.strftime("%Y-%m")
		selected_date = datetime.strptime(month, "%Y-%m")
		month_label = selected_date.strftime("%B %Y")
		trend_start = (selected_date.replace(day=1) - timedelta(days=155)).strftime("%Y-%m") + "-01"
		trend_end = (selected_date.replace(day=1) + timedelta(days=32)).strftime("%Y-%m") + "-01"

		with get_db() as connection:
				all_time_total = connection.execute(
						"SELECT COALESCE(SUM(amount_cents), 0) FROM expenses"
				).fetchone()[0]
				month_total = connection.execute(
						"SELECT COALESCE(SUM(amount_cents), 0) FROM expenses WHERE substr(spent_on, 1, 7) = ?",
						(month,),
				).fetchone()[0]
				expense_count = connection.execute(
						"SELECT COUNT(*) FROM expenses WHERE substr(spent_on, 1, 7) = ?", (month,)
				).fetchone()[0]
				expenses = connection.execute(
						"""SELECT id, description, amount_cents, category, spent_on
							 FROM expenses WHERE substr(spent_on, 1, 7) = ?
							 ORDER BY spent_on DESC, id DESC""",
						(month,),
				).fetchall()
				category_rows = connection.execute(
						"""SELECT category, SUM(amount_cents) AS total
							 FROM expenses WHERE substr(spent_on, 1, 7) = ?
							 GROUP BY category ORDER BY total DESC""",
						(month,),
				).fetchall()
				trend_rows = connection.execute(
						"""SELECT substr(spent_on, 1, 7) AS month, SUM(amount_cents) AS total
							 FROM expenses WHERE spent_on >= ? AND spent_on < ?
							 GROUP BY substr(spent_on, 1, 7) ORDER BY month""",
						(trend_start, trend_end),
				).fetchall()

		max_category = max((row["total"] for row in category_rows), default=0)
		categories = [
				{
						"name": row["category"],
						"total": format_amount(row["total"]),
						"width": round(row["total"] / max_category * 100) if max_category else 0,
				}
				for row in category_rows
		]
		max_trend = max((row["total"] for row in trend_rows), default=0)
		trends = [
				{
						"label": datetime.strptime(row["month"], "%Y-%m").strftime("%b %y"),
						"total": format_amount(row["total"]),
						"height": max(5, round(row["total"] / max_trend * 100)) if max_trend else 5,
				}
				for row in trend_rows
		]
		return render_template_string(
				PAGE,
				categories=CATEGORIES,
				expenses=expenses,
				category_totals=categories,
				trends=trends,
				month=month,
				month_label=month_label,
				all_time_total=format_amount(all_time_total),
				month_total=format_amount(month_total),
				expense_count=expense_count,
				today=today.isoformat(),
				added=request.args.get("added") == "1",
		)


@app.post("/expenses")
def add_expense():
		description = request.form.get("description", "").strip()
		category = request.form.get("category", "")
		spent_on = request.form.get("spent_on", "")
		amount_text = request.form.get("amount", "").strip()

		if not description or len(description) > 100:
				abort(400, "Enter a description between 1 and 100 characters.")
		if category not in CATEGORIES:
				abort(400, "Choose a valid expense category.")
		try:
				parsed_date = datetime.strptime(spent_on, "%Y-%m-%d").date()
				amount = Decimal(amount_text)
				amount_cents = int((amount * 100).quantize(Decimal("1")))
		except (ValueError, InvalidOperation, TypeError):
				abort(400, "Enter a valid amount and date.")
		if not amount.is_finite() or amount <= 0 or amount_cents <= 0 or amount * 100 != amount_cents:
				abort(400, "Amount must be positive and have no more than two decimal places.")

		with get_db() as connection:
				connection.execute(
						"INSERT INTO expenses (description, amount_cents, category, spent_on) VALUES (?, ?, ?, ?)",
						(description, amount_cents, category, parsed_date.isoformat()),
				)
		return redirect(url_for("dashboard", month=parsed_date.strftime("%Y-%m"), added="1"))


@app.post("/expenses/<int:expense_id>/delete")
def delete_expense(expense_id):
		month = valid_month(request.form.get("month")) or date.today().strftime("%Y-%m")
		with get_db() as connection:
				connection.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
		return redirect(url_for("dashboard", month=month))


PAGE = r"""<!doctype html>
<html lang="en">
<head>
	<meta charset="utf-8">
	<meta name="viewport" content="width=device-width, initial-scale=1">
	<title>Campus Cash — Student Expense Tracker</title>
	<style>
		:root { color-scheme: light; --ink:#17251f; --muted:#75817b; --line:#e7ece8; --green:#237657; --mint:#e8f4ed; --paper:#f5f7f5; }
		* { box-sizing:border-box; }
		body { margin:0; background:var(--paper); color:var(--ink); font:15px/1.5 Inter, ui-sans-serif, system-ui, -apple-system, "Segoe UI", sans-serif; }
		button,input,select { font:inherit; }
		.shell { max-width:1240px; margin:auto; padding:30px 28px 56px; }
		header { display:flex; align-items:center; justify-content:space-between; margin-bottom:30px; }
		.brand { display:flex; gap:12px; align-items:center; font-size:19px; font-weight:750; letter-spacing:-.4px; }
		.brand-icon { display:grid; place-items:center; width:42px; height:42px; color:white; background:var(--green); border-radius:14px; font-size:22px; }
		.student-pill { background:#fff; border:1px solid var(--line); padding:9px 14px; border-radius:99px; color:#52615a; font-size:13px; }
		.welcome { display:flex; justify-content:space-between; gap:20px; align-items:end; margin:0 0 22px; }
		h1 { margin:0; font-size:30px; letter-spacing:-1.1px; line-height:1.2; }
		.subtitle { margin:7px 0 0; color:var(--muted); }
		.month-picker { display:flex; gap:9px; align-items:center; color:var(--muted); font-size:13px; }
		.month-picker input { padding:9px 11px; border:1px solid var(--line); border-radius:10px; background:white; color:var(--ink); }
		.summary-grid { display:grid; grid-template-columns:repeat(3,1fr); gap:16px; margin-bottom:20px; }
		.card { background:#fff; border:1px solid var(--line); border-radius:17px; box-shadow:0 3px 14px #17251f05; }
		.metric { padding:20px 22px; }
		.metric-label { color:var(--muted); font-size:13px; }
		.metric-value { margin-top:6px; font-size:29px; font-weight:750; letter-spacing:-1px; }
		.metric-foot { color:var(--muted); margin-top:2px; font-size:12px; }
		.content-grid { display:grid; grid-template-columns:minmax(0,1.65fr) minmax(290px,1fr); gap:19px; align-items:start; }
		.left-column,.right-column { display:grid; gap:19px; }
		.card-heading { padding:19px 21px 14px; display:flex; align-items:center; justify-content:space-between; gap:10px; }
		h2 { margin:0; font-size:17px; letter-spacing:-.3px; }
		.card-sub { color:var(--muted); font-size:12px; margin-top:3px; }
		.form-body { padding:0 21px 21px; }
		.form-grid { display:grid; grid-template-columns:1fr 1fr; gap:13px; }
		.field { display:grid; gap:6px; }
		.field.full { grid-column:1/-1; }
		label { color:#536159; font-size:12px; font-weight:650; }
		input,select { width:100%; min-width:0; padding:10px 11px; border:1px solid #dfe6e1; border-radius:9px; outline:none; background:#fff; color:var(--ink); }
		input:focus,select:focus { border-color:#70a98c; box-shadow:0 0 0 3px #23765715; }
		.primary { border:0; padding:11px 16px; border-radius:10px; color:#fff; background:var(--green); font-weight:700; cursor:pointer; transition:.15s; }
		.primary:hover { background:#195f44; transform:translateY(-1px); }
		.form-actions { display:flex; justify-content:flex-end; margin-top:15px; }
		.success { background:#eaf6ef; color:#216345; border:1px solid #d4eadb; border-radius:10px; padding:10px 13px; margin-bottom:15px; font-size:13px; }
		.expense-list { padding:0 21px 8px; }
		.expense-row { display:grid; grid-template-columns:minmax(0,1fr) auto auto; gap:13px; align-items:center; border-top:1px solid #edf0ed; padding:13px 0; }
		.expense-name { font-weight:650; overflow-wrap:anywhere; }
		.expense-meta { color:var(--muted); font-size:12px; margin-top:2px; }
		.amount { font-weight:700; white-space:nowrap; }
		.delete { border:0; background:transparent; color:#9aa49e; cursor:pointer; padding:5px; font-size:17px; }
		.delete:hover { color:#b44848; }
		.empty { color:var(--muted); text-align:center; padding:25px 10px 29px; }
		.empty-icon { font-size:25px; margin-bottom:4px; }
		.category-list { padding:0 21px 20px; }
		.category-row { margin-top:13px; }
		.category-info { display:flex; justify-content:space-between; gap:10px; font-size:13px; margin-bottom:6px; }
		.category-total { font-weight:650; }
		.track { height:7px; background:#edf2ee; border-radius:8px; overflow:hidden; }
		.fill { height:100%; background:#4d9b73; border-radius:8px; }
		.bars { height:154px; padding:9px 19px 19px; display:flex; align-items:stretch; gap:9px; }
		.bar-item { flex:1; display:flex; min-width:0; flex-direction:column; justify-content:end; align-items:center; gap:7px; }
		.bar-value { color:var(--muted); font-size:10px; white-space:nowrap; }
		.bar { width:min(30px,70%); min-height:5px; background:#83b99a; border-radius:6px 6px 2px 2px; }
		.bar-label { color:var(--muted); font-size:10px; white-space:nowrap; }
		.empty-chart { margin:auto; color:var(--muted); font-size:13px; }
		footer { color:#929d96; text-align:center; font-size:12px; margin-top:25px; }
		@media (max-width:850px) { .content-grid { grid-template-columns:1fr; } .right-column { grid-template-columns:1fr 1fr; align-items:start; } }
		@media (max-width:600px) { .shell { padding:20px 15px 40px; } header { margin-bottom:25px; } .student-pill { display:none; } .welcome { align-items:start; flex-direction:column; } h1 { font-size:26px; } .summary-grid { gap:9px; } .metric { padding:15px 13px; } .metric-value { font-size:22px; } .metric-label { font-size:11px; } .metric-foot { font-size:10px; } .right-column { grid-template-columns:1fr; } .expense-row { grid-template-columns:minmax(0,1fr) auto auto; gap:8px; } }
	</style>
</head>
<body>
	<main class="shell">
		<header>
			<div class="brand"><div class="brand-icon">↗</div><span>Campus Cash</span></div>
			<div class="student-pill">✦ &nbsp; Your student money dashboard</div>
		</header>
		<section class="welcome">
			<div><h1>Good spending starts here.</h1><p class="subtitle">Keep an eye on where your student budget goes.</p></div>
			<form class="month-picker" method="get"><label for="month">Viewing</label><input id="month" name="month" type="month" value="{{ month }}" onchange="this.form.submit()"></form>
		</section>
		<section class="summary-grid" aria-label="Expense summary">
			<article class="card metric"><div class="metric-label">Spent in {{ month_label }}</div><div class="metric-value">{{ month_total }}</div><div class="metric-foot">Across {{ expense_count }} expense{% if expense_count != 1 %}s{% endif %}</div></article>
			<article class="card metric"><div class="metric-label">All-time spending</div><div class="metric-value">{{ all_time_total }}</div><div class="metric-foot">Since you started tracking</div></article>
			<article class="card metric"><div class="metric-label">Categories this month</div><div class="metric-value">{{ category_totals|length }}</div><div class="metric-foot">{{ month_label }} breakdown</div></article>
		</section>
		<section class="content-grid">
			<div class="left-column">
				<article class="card">
					<div class="card-heading"><div><h2>Add an expense</h2><div class="card-sub">Log a purchase to keep your totals up to date.</div></div></div>
					<div class="form-body">
						{% if added %}<div class="success" role="status">✓ Expense added to your tracker.</div>{% endif %}
						<form action="{{ url_for('add_expense') }}" method="post">
							<div class="form-grid">
								<div class="field full"><label for="description">What was it?</label><input id="description" name="description" maxlength="100" placeholder="e.g. Lunch between classes" required></div>
								<div class="field"><label for="amount">Amount</label><input id="amount" name="amount" type="number" min="0.01" step="0.01" placeholder="0.00" required></div>
								<div class="field"><label for="category">Category</label><select id="category" name="category" required><option value="" disabled selected>Choose one</option>{% for category in categories %}<option>{{ category }}</option>{% endfor %}</select></div>
								<div class="field"><label for="spent_on">Date</label><input id="spent_on" name="spent_on" type="date" value="{{ today }}" required></div>
							</div>
							<div class="form-actions"><button class="primary" type="submit">＋ &nbsp;Add expense</button></div>
						</form>
					</div>
				</article>
				<article class="card">
					<div class="card-heading"><div><h2>Expenses</h2><div class="card-sub">Transactions recorded for {{ month_label }}.</div></div><span class="student-pill">{{ expense_count }} total</span></div>
					<div class="expense-list">
						{% for expense in expenses %}
							<div class="expense-row">
								<div><div class="expense-name">{{ expense.description }}</div><div class="expense-meta">{{ expense.category }} · {{ expense.spent_on }}</div></div>
								<div class="amount">{{ "{:,.2f}".format(expense.amount_cents / 100) }}</div>
								<form action="{{ url_for('delete_expense', expense_id=expense.id) }}" method="post" onsubmit="return confirm('Delete this expense?')"><input type="hidden" name="month" value="{{ month }}"><button class="delete" type="submit" aria-label="Delete {{ expense.description }}" title="Delete expense">×</button></form>
							</div>
						{% else %}
							<div class="empty"><div class="empty-icon">✧</div>No expenses for {{ month_label }} yet.<br>Add your first one above.</div>
						{% endfor %}
					</div>
				</article>
			</div>
			<div class="right-column">
				<article class="card">
					<div class="card-heading"><div><h2>By category</h2><div class="card-sub">Spending in {{ month_label }}.</div></div></div>
					<div class="category-list">
						{% for item in category_totals %}<div class="category-row"><div class="category-info"><span>{{ item.name }}</span><span class="category-total">{{ item.total }}</span></div><div class="track"><div class="fill" style="width:{{ item.width }}%"></div></div></div>
						{% else %}<div class="empty">Your category breakdown will appear here.</div>{% endfor %}
					</div>
				</article>
				<article class="card">
					<div class="card-heading"><div><h2>Monthly trend</h2><div class="card-sub">Recent spending, month by month.</div></div></div>
					<div class="bars">
						{% for item in trends %}<div class="bar-item"><span class="bar-value">{{ item.total }}</span><div class="bar" style="height:{{ item.height }}%" title="{{ item.label }}: {{ item.total }}"></div><span class="bar-label">{{ item.label }}</span></div>
						{% else %}<div class="empty-chart">Add expenses to see your trend.</div>{% endfor %}
					</div>
				</article>
			</div>
		</section>
		<footer>Small steps, smarter spending. &nbsp;·&nbsp; Amounts are shown without a currency symbol.</footer>
	</main>
</body>
</html>"""


initialize_database()


if __name__ == "__main__":
		app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=False)
