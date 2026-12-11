# -*- coding: utf-8 -*-
# CYBERX — PWA-пульт к sklad.db
# Запуск: python app.py  (или run_web.bat)
import os, sqlite3, datetime, traceback
from contextlib import closing
from flask import Flask, jsonify, request, send_from_directory, abort

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)          # папка, где лежит sklad.db
DB = os.path.join(ROOT, "sklad.db")
LOG = os.path.join(ROOT, "web_log.txt")
STATIC = os.path.join(BASE, "static")

app = Flask(__name__, static_folder=None)

# ---------- лог ----------
def log_err(msg):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (datetime.datetime.now().isoformat(timespec="seconds"), msg))
            f.write(traceback.format_exc() + "\n")
    except Exception:
        pass

# ---------- БД ----------
def _con():
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    # WAL — чтобы sklad.py и веб-сервер не блокировали друг друга
    try:
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("PRAGMA busy_timeout=10000")
    except Exception:
        pass
    return con

def parse_date(s):
    s = (s or "").strip().replace(".", "-").replace("/", "-")
    if not s: return None
    parts = s.split("-")
    if len(parts) == 3:
        if len(parts[0]) == 4: iso = s
        elif len(parts[2]) == 4: iso = "%s-%s-%s" % (parts[2], parts[1], parts[0])
        else: return None
    else: return None
    try: return datetime.date.fromisoformat(iso)
    except ValueError: return None

def status_of(exp):
    d = parse_date(exp)
    if d is None: return "—", "ok", None
    days = (d - datetime.date.today()).days
    if days < 0:  return "Просрочено", "bad", days
    if days <= 30: return "Скоро просрок: %d дн." % days, "soon", days
    if days <= 60: return "Обратить внимание: %d дн." % days, "warn", days
    return "ОК: %d дн." % days, "ok", days

def _mon_section(cat):
    s = (cat or "").strip().lower().replace("ё", "е")
    if "хоз" in s or "хб" == s: return "хоз.товары"
    if "кальян" in s: return "кальяны"
    return None

# ---------- статика ----------
@app.route("/")
def root():
    return send_from_directory(STATIC, "index.html")

@app.route("/<path:filename>")
def static_files(filename):
    return send_from_directory(STATIC, filename)

# ---------- API ----------
@app.get("/api/items")
def api_items():
    try:
        with closing(_con()) as con:
            rows = [dict(r) for r in con.execute("SELECT * FROM items ORDER BY category, name")]
    except Exception:
        log_err("api_items")
        return jsonify(error="db"), 500
    out = []
    for r in rows:
        if _mon_section(r["category"]): continue
        st, tag, days = status_of(r["expiry"])
        out.append({**r, "status": st, "tag": tag, "days": days})
    return jsonify(items=out)

@app.post("/api/items")
def api_add_item():
    data = request.get_json(force=True, silent=True) or {}
    name = (data.get("name") or "").strip()
    cat  = (data.get("category") or "").strip().lower()
    qty  = data.get("qty")
    exp  = parse_date(data.get("expiry"))
    if not name or not cat: return jsonify(error="name/category required"), 400
    try: qty = int(qty)
    except Exception: return jsonify(error="qty must be int"), 400
    if qty < 1: return jsonify(error="qty>=1"), 400
    if exp is None: return jsonify(error="bad date"), 400
    try:
        with closing(_con()) as con:
            con.execute("INSERT INTO items(name, category, qty, expiry) VALUES(?,?,?,?)",
                        (name, cat, qty, exp.isoformat()))
            con.commit()
    except Exception:
        log_err("api_add_item"); return jsonify(error="db"), 500
    return jsonify(ok=True)

@app.post("/api/sell")
def api_sell():
    data = request.get_json(force=True, silent=True) or {}
    try: item_id = int(data.get("id")); n = int(data.get("qty") or 1)
    except Exception: return jsonify(error="bad id/qty"), 400
    if n < 1: return jsonify(error="qty>=1"), 400
    try:
        with closing(_con()) as con:
            cur = con.cursor()
            r = cur.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
            if r is None: return jsonify(error="not found"), 404
            if _mon_section(r["category"]): return jsonify(error="not sellable"), 400
            take = min(n, r["qty"] or 0)
            if take <= 0: return jsonify(error="nothing to sell"), 400
            cur.execute("INSERT INTO sales(item_id, name, category, qty, sold_at) VALUES(?,?,?,?,?)",
                        (r["id"], r["name"], r["category"], take,
                         datetime.datetime.now().strftime("%Y-%m-%d %H:%M")))
            left = (r["qty"] or 0) - take
            if left <= 0:
                cur.execute("DELETE FROM items WHERE id=?", (r["id"],))
            else:
                cur.execute("UPDATE items SET qty=? WHERE id=?", (left, r["id"]))
            con.commit()
    except Exception:
        log_err("api_sell"); return jsonify(error="db"), 500
    return jsonify(ok=True, sold=take)

@app.get("/api/monitor/<section>")
def api_monitor(section):
    if section not in ("хоз.товары", "кальяны"): abort(404)
    try:
        with closing(_con()) as con:
            rows = [dict(r) for r in con.execute(
                "SELECT * FROM monitor_items WHERE section=? ORDER BY brand, name", (section,))]
    except Exception:
        log_err("api_monitor"); return jsonify(error="db"), 500
    return jsonify(items=rows)

@app.get("/api/reminders")
def api_reminders():
    try:
        with closing(_con()) as con:
            rows = [dict(r) for r in con.execute("SELECT name, expiry FROM items")]
    except Exception:
        log_err("api_reminders"); return jsonify(bad=[], soon=[])
    bad, soon = [], []
    for r in rows:
        d = parse_date(r["expiry"])
        if d is None: continue
        days = (d - datetime.date.today()).days
        if days < 0: bad.append({"name": r["name"], "expiry": r["expiry"], "days": days})
        elif days <= 30: soon.append({"name": r["name"], "expiry": r["expiry"], "days": days})
    return jsonify(bad=bad, soon=soon)

# ---------- запуск ----------
if __name__ == "__main__":
    host = "0.0.0.0"   # чтобы телефон в локальной сети видел
    port = 8000
    print("CYBERX PWA: http://localhost:%d  (и http://<IP-ПК>:%d для телефона)" % (port, port))
    try:
        from waitress import serve
        serve(app, host=host, port=port, threads=8)
    except ImportError:
        print("[!] waitress не установлен, падаю на встроенный Flask-сервер (медленнее)")
        app.run(host=host, port=port, debug=False)