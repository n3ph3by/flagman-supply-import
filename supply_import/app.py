"""Веб-интерфейс модуля (Flask). Запуск: python -m supply_import.app"""
import logging
import os
from datetime import date, datetime, timedelta

from flask import Flask, Response, g, redirect, render_template, request, url_for

from . import db
from .exporter import export_csv, export_xlsx
from .importer import import_invoice


def create_app(db_path=None):
    app = Flask(__name__)
    app.config["DB_PATH"] = db_path or os.environ.get("SUPPLY_DB", "supply.db")
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024
    app.secret_key = os.environ.get("SUPPLY_SECRET", "dev-only-key")

    def conn():
        if "conn" not in g:
            g.conn = db.connect(app.config["DB_PATH"])
        return g.conn

    @app.teardown_appcontext
    def close(_exc):
        c = g.pop("conn", None)
        if c is not None:
            c.close()

    def parse_date(text, default):
        try:
            return datetime.strptime(text, "%Y-%m-%d").date()
        except (TypeError, ValueError):
            return default

    @app.route("/")
    def deliveries():
        today = date.today()
        d_from = parse_date(request.args.get("from"), today.replace(day=1))
        d_to = parse_date(request.args.get("to"), today)
        supplier_id = request.args.get("supplier", type=int)
        rows = db.deliveries_for_period(conn(), d_from.isoformat(), d_to.isoformat(), supplier_id)
        total = sum(float(r["total"]) for r in rows)
        return render_template("deliveries.html", rows=rows, total=total, d_from=d_from,
                               d_to=d_to, supplier_id=supplier_id,
                               suppliers=db.list_suppliers(conn()))

    @app.route("/import", methods=["GET", "POST"])
    def upload():
        result, form = None, {}
        if request.method == "POST":
            form = request.form
            f = request.files.get("file")
            inv_date = parse_date(form.get("invoice_date"), None)
            result = import_invoice(
                conn(), f.filename if f else "", f.read() if f else b"",
                form.get("supplier"), form.get("invoice_no"), inv_date,
                skip_errors=form.get("skip_errors") == "on")
        return render_template("import.html", result=result, form=form,
                               suppliers=db.list_suppliers(conn()), today=date.today())

    @app.route("/log")
    def import_log():
        return render_template("log.html", items=db.list_imports(conn()))

    @app.route("/log/<int:import_id>")
    def import_detail(import_id):
        item = conn().execute("SELECT * FROM import_log WHERE id = ?", (import_id,)).fetchone()
        if item is None:
            return redirect(url_for("import_log"))
        return render_template("log_detail.html", item=item,
                               errors=db.import_errors(conn(), import_id))

    @app.route("/products")
    def products():
        q = request.args.get("q", "")
        return render_template("products.html", q=q, items=db.search_products(conn(), q))

    @app.route("/export.<fmt>")
    def export(fmt):
        today = date.today()
        d_from = parse_date(request.args.get("from"), today - timedelta(days=30))
        d_to = parse_date(request.args.get("to"), today)
        supplier_id = request.args.get("supplier", type=int)
        name = f"postavki_{d_from:%Y%m%d}_{d_to:%Y%m%d}"
        if fmt == "xlsx":
            data, _ = export_xlsx(conn(), d_from.isoformat(), d_to.isoformat(), supplier_id)
            mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        elif fmt == "csv":
            data, _ = export_csv(conn(), d_from.isoformat(), d_to.isoformat(), supplier_id)
            mime = "text/csv; charset=utf-8"
        else:
            return redirect(url_for("deliveries"))
        return Response(data, mimetype=mime,
                        headers={"Content-Disposition": f"attachment; filename={name}.{fmt}"})

    @app.errorhandler(413)
    def too_large(_e):
        return render_template("import.html", result=None, form={}, too_large=True,
                               suppliers=db.list_suppliers(conn()), today=date.today()), 413

    return app


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler("supply_import.log", encoding="utf-8"),
                                  logging.StreamHandler()])
    create_app().run(host="127.0.0.1", port=5000)
