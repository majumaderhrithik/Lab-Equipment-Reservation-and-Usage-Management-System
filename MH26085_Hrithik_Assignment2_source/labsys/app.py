"""Flask API + single-page UI. Run: python app.py  ->  http://127.0.0.1:5000"""
from flask import Flask, jsonify, request, send_from_directory
import db, services as S, agent as A

app = Flask(__name__, static_folder="static")

def ok(data=None): return jsonify({"ok": True, "data": data})
def fail(msg, code=400): return jsonify({"ok": False, "error": msg}), code

@app.errorhandler(S.BizError)
def _biz(e): return fail(str(e))

@app.get("/")
def index(): return send_from_directory("static", "index.html")

@app.get("/api/stats")
def stats(): return ok(S.stats())

# equipment
@app.get("/api/equipment")
def eq_list(): return ok(S.list_equipment())
@app.post("/api/equipment")
def eq_add():
    j = request.json or {}
    return ok({"id": S.add_equipment(j.get("name", ""), j.get("category", ""), j.get("location", ""),
                                     int(j.get("max_hours", 4)), int(j.get("open_hour", 8)), int(j.get("close_hour", 22)))})
@app.post("/api/equipment/<int:eid>/status")
def eq_status(eid):
    j = request.json or {}; S.set_equipment_status(eid, j.get("status"), j.get("note", "")); return ok()
@app.get("/api/equipment/<int:eid>/windows")
def eq_windows(eid): return ok(S.free_windows(eid, request.args.get("date", "")))

# reservations
@app.get("/api/reservations")
def res_list(): return ok(S.list_reservations(request.args.get("user"), request.args.get("equipment_id", type=int), request.args.get("date")))
@app.post("/api/reservations")
def res_add():
    j = request.json or {}
    return ok({"id": S.create_reservation(int(j.get("equipment_id", 0)), j.get("user", ""), j.get("start", ""), j.get("end", ""), j.get("purpose", ""))})
@app.post("/api/reservations/<int:rid>/cancel")
def res_cancel(rid): S.cancel_reservation(rid, (request.json or {}).get("user")); return ok()
@app.post("/api/reservations/<int:rid>/checkin")
def res_in(rid): S.check_in(rid); return ok()
@app.post("/api/reservations/<int:rid>/checkout")
def res_out(rid):
    j = request.json or {}; S.check_out(rid, j.get("condition", "normal"), j.get("remark", "")); return ok()
@app.get("/api/alternatives")
def alts(): return ok(S.alternatives(request.args.get("equipment_id", type=int), request.args["start"], request.args["end"]))

# usage / repairs
@app.get("/api/usage")
def usage(): return ok(S.list_usage())
@app.get("/api/repairs")
def rep_list(): return ok(S.list_repairs())
@app.post("/api/repairs")
def rep_add():
    j = request.json or {}
    return ok({"id": S.create_repair(int(j.get("equipment_id", 0)), j.get("reporter", ""), j.get("description", ""), j.get("severity", "minor"))})
@app.post("/api/repairs/<int:rid>/status")
def rep_status(rid): S.update_repair(rid, (request.json or {}).get("status")); return ok()

# agent
@app.post("/api/agent")
def agent_chat():
    j = request.json or {}
    if not (j.get("message") or "").strip(): return fail("message is empty")
    return ok(A.Agent(j.get("session", "default")).run(j["message"], j.get("user") or None))
@app.get("/api/agent/log")
def agent_log(): return ok(db.q("SELECT * FROM agent_log ORDER BY id DESC LIMIT 30"))

if __name__ == "__main__":
    db.init(); app.run(host="127.0.0.1", port=5000, debug=False)
