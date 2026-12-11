"""Business logic: validation, conflict detection, alternatives, lifecycle."""
from datetime import datetime, timedelta
import db

FMT = "%Y-%m-%d %H:%M"
NOW = datetime.now          # overridable clock (tests inject a fixed time)
def P(s): return datetime.strptime(s, FMT)
def F(d): return d.strftime(FMT)

class BizError(Exception): pass

# ---------- equipment ----------
def get_equipment(eid): return db.q("SELECT * FROM equipment WHERE id=?", (eid,), one=True)
def list_equipment(): return db.q("SELECT * FROM equipment ORDER BY category,name")

def add_equipment(name, category, location, max_hours=4, open_hour=8, close_hour=22):
    if not name.strip() or not category.strip() or not location.strip():
        raise BizError("name, category and location are required")
    if not (0 <= open_hour < close_hour <= 24): raise BizError("invalid opening hours")
    if max_hours < 1: raise BizError("max_hours must be >= 1")
    return db.x("INSERT INTO equipment(name,category,location,max_hours,open_hour,close_hour) VALUES(?,?,?,?,?,?)",
                (name.strip(), category.strip(), location.strip(), max_hours, open_hour, close_hour))

def set_equipment_status(eid, status, note=""):
    if status not in ("available", "maintenance", "retired"): raise BizError("bad status")
    if not get_equipment(eid): raise BizError("equipment not found")
    db.x("UPDATE equipment SET status=?, note=? WHERE id=?", (status, note, eid))

# ---------- reservations ----------
def active_reservations(eid, exclude=None):
    rows = db.q("SELECT * FROM reservations WHERE equipment_id=? AND status IN ('booked','in_use') ORDER BY start_time", (eid,))
    return [r for r in rows if r["id"] != exclude]

def find_conflicts(eid, start, end, exclude=None):
    s, e = P(start), P(end)
    return [r for r in active_reservations(eid, exclude) if P(r["start_time"]) < e and s < P(r["end_time"])]

def validate(eid, start, end, exclude=None):
    """Return list of human-readable problems (empty list == bookable)."""
    eq = get_equipment(eid)
    if not eq: return ["equipment does not exist"]
    problems = []
    try: s, e = P(start), P(end)
    except ValueError: return ["time format must be YYYY-MM-DD HH:MM"]
    if eq["status"] != "available":
        problems.append(f"{eq['name']} is not available (status: {eq['status']}{', ' + eq['note'] if eq['note'] else ''})")
    if e <= s: problems.append("end time must be after start time")
    else:
        hrs = (e - s).total_seconds() / 3600
        if hrs > eq["max_hours"]: problems.append(f"booking length {hrs:g}h exceeds the {eq['max_hours']}h limit for this equipment")
        if s.date() != e.date() and not (e.hour == 0 and e.minute == 0 and (e - s) <= timedelta(days=1)):
            problems.append("a booking must stay within a single day")
        else:
            end_h = 24 if (e.hour == 0 and e.minute == 0 and e > s) else e.hour + e.minute / 60
            if s.hour + s.minute / 60 < eq["open_hour"] or end_h > eq["close_hour"]:
                problems.append(f"outside opening hours ({eq['open_hour']:02d}:00-{eq['close_hour']:02d}:00)")
    for c in find_conflicts(eid, start, end, exclude):
        problems.append(f"conflicts with reservation #{c['id']} by {c['user_name']} ({c['start_time'][11:]}-{c['end_time'][11:]})")
    return problems

def create_reservation(eid, user, start, end, purpose=""):
    if not user or not user.strip(): raise BizError("user name is required")
    problems = validate(eid, start, end)
    if problems: raise BizError("; ".join(problems))
    return db.x("INSERT INTO reservations(equipment_id,user_name,purpose,start_time,end_time,created_at) VALUES(?,?,?,?,?,?)",
                (eid, user.strip(), purpose, start, end, db.now()))

def get_reservation(rid): return db.q("SELECT * FROM reservations WHERE id=?", (rid,), one=True)

def cancel_reservation(rid, user=None):
    r = get_reservation(rid)
    if not r: raise BizError("reservation not found")
    if user and r["user_name"].lower() != user.lower(): raise BizError("only the owner can cancel this reservation")
    if r["status"] != "booked": raise BizError(f"cannot cancel a reservation in status '{r['status']}'")
    db.x("UPDATE reservations SET status='cancelled' WHERE id=?", (rid,))

def check_in(rid):
    r = get_reservation(rid)
    if not r: raise BizError("reservation not found")
    if r["status"] != "booked": raise BizError(f"cannot check in: status is '{r['status']}'")
    eq = get_equipment(r["equipment_id"])
    if eq["status"] != "available": raise BizError(f"equipment is {eq['status']}")
    db.x("UPDATE reservations SET status='in_use' WHERE id=?", (rid,))
    db.x("INSERT INTO usage_records(reservation_id,equipment_id,user_name,check_in) VALUES(?,?,?,?)",
         (rid, r["equipment_id"], r["user_name"], db.now()))

def check_out(rid, condition="normal", remark=""):
    r = get_reservation(rid)
    if not r: raise BizError("reservation not found")
    if r["status"] != "in_use": raise BizError(f"cannot check out: status is '{r['status']}'")
    if condition not in ("normal", "abnormal"): raise BizError("condition must be normal or abnormal")
    db.x("UPDATE reservations SET status='completed' WHERE id=?", (rid,))
    db.x("UPDATE usage_records SET check_out=?, condition=?, remark=? WHERE reservation_id=?", (db.now(), condition, remark, rid))
    if condition == "abnormal":   # abnormal return automatically opens a repair request
        create_repair(r["equipment_id"], r["user_name"], remark or "Abnormal condition reported at check-out", "minor")

def list_reservations(user=None, eid=None, date=None):
    sql, a = "SELECT r.*, e.name AS equipment_name FROM reservations r JOIN equipment e ON e.id=r.equipment_id WHERE 1=1", []
    if user: sql += " AND lower(r.user_name)=lower(?)"; a.append(user)
    if eid: sql += " AND r.equipment_id=?"; a.append(eid)
    if date: sql += " AND substr(r.start_time,1,10)=?"; a.append(date)
    return db.q(sql + " ORDER BY r.start_time", a)

# ---------- availability & alternatives ----------
def free_slots(eid, date, hours, step=30):
    """All start times on `date` where a booking of `hours` fits (respects hours, limits, conflicts)."""
    eq = get_equipment(eid)
    if not eq or eq["status"] != "available" or hours > eq["max_hours"]: return []
    day = datetime.strptime(date, "%Y-%m-%d"); out = []
    t = day + timedelta(hours=eq["open_hour"]); last = day + timedelta(hours=eq["close_hour"])
    while t + timedelta(hours=hours) <= last:
        e = t + timedelta(hours=hours)
        if not find_conflicts(eid, F(t), F(e)): out.append(F(t))
        t += timedelta(minutes=step)
    return out

def alternatives(eid, start, end, limit=3):
    """Ranked, diverse alternatives:
    (1) another unit of the same category at the requested time (least disruptive), then
    (2) nearest free slot BEFORE and AFTER the request on the home unit and on same-category units
        (so a booking on a broken device can still be moved to a neighbouring unit/time)."""
    s, e = P(start), P(end); hours = (e - s).total_seconds() / 3600
    eq = get_equipment(eid)
    others = db.q("SELECT * FROM equipment WHERE category=? AND id<>? AND status='available'", (eq["category"], eid))
    same_time = [{"kind": "other_equipment", "equipment_id": o["id"], "equipment_name": o["name"], "start": start, "end": end, "shift_min": 0}
                 for o in others if not validate(o["id"], start, end)]
    pool = []
    for u in ([eq] if eq["status"] == "available" else []) + others:
        cands = [(P(c), c) for c in free_slots(u["id"], start[:10], hours)]
        mk = lambda c, cs, u=u: {"kind": "other_time", "equipment_id": u["id"], "equipment_name": u["name"], "start": cs,
                                 "end": F(c + timedelta(hours=hours)), "shift_min": int(abs((c - s).total_seconds()) / 60)}
        before = [x for x in cands if x[0] < s]; after = [x for x in cands if x[0] > s]
        if before: pool.append(mk(*max(before, key=lambda x: x[0])))
        if after: pool.append(mk(*min(after, key=lambda x: x[0])))
    pool.sort(key=lambda o: (o["shift_min"], o["equipment_id"] != eid))
    return (same_time + pool)[:limit]

# ---------- repairs ----------
def create_repair(eid, reporter, description, severity="minor"):
    if not get_equipment(eid): raise BizError("equipment not found")
    if not description.strip(): raise BizError("description is required")
    if severity not in ("minor", "major"): raise BizError("severity must be minor or major")
    rid = db.x("INSERT INTO repairs(equipment_id,reporter,description,severity,created_at) VALUES(?,?,?,?,?)",
               (eid, reporter, description.strip(), severity, db.now()))
    if severity == "major":
        set_equipment_status(eid, "maintenance", f"Repair #{rid}: {description.strip()[:60]}")
    return rid

def affected_reservations(eid):
    return [r for r in active_reservations(eid) if r["status"] == "booked" and P(r["start_time"]) > NOW()]

def update_repair(rid, status):
    r = db.q("SELECT * FROM repairs WHERE id=?", (rid,), one=True)
    if not r: raise BizError("repair not found")
    if status not in ("open", "in_progress", "resolved"): raise BizError("bad status")
    db.x("UPDATE repairs SET status=?, resolved_at=? WHERE id=?", (status, db.now() if status == "resolved" else None, rid))
    if status == "resolved":
        others = db.q("SELECT 1 FROM repairs WHERE equipment_id=? AND severity='major' AND status<>'resolved' AND id<>?", (r["equipment_id"], rid))
        if not others: set_equipment_status(r["equipment_id"], "available", "")

def list_repairs(): return db.q("SELECT r.*, e.name AS equipment_name FROM repairs r JOIN equipment e ON e.id=r.equipment_id ORDER BY r.id DESC")
def list_usage(): return db.q("SELECT u.*, e.name AS equipment_name FROM usage_records u JOIN equipment e ON e.id=u.equipment_id ORDER BY u.id DESC")

def stats():
    return {"equipment": db.q("SELECT COUNT(*) n FROM equipment", one=True)["n"],
            "available": db.q("SELECT COUNT(*) n FROM equipment WHERE status='available'", one=True)["n"],
            "active_reservations": db.q("SELECT COUNT(*) n FROM reservations WHERE status IN ('booked','in_use')", one=True)["n"],
            "open_repairs": db.q("SELECT COUNT(*) n FROM repairs WHERE status<>'resolved'", one=True)["n"]}

def free_windows(eid, date):
    """Contiguous free ranges [(start,end)] on `date` for display."""
    eq = get_equipment(eid)
    if not eq or eq["status"] != "available": return []
    day = datetime.strptime(date, "%Y-%m-%d")
    cur = day + timedelta(hours=eq["open_hour"]); end = day + timedelta(hours=eq["close_hour"]); out = []
    for r in active_reservations(eid):
        s, e = P(r["start_time"]), P(r["end_time"])
        if e <= cur or s >= end: continue
        if s > cur: out.append((F(cur), F(s)))
        cur = max(cur, e)
    if cur < end: out.append((F(cur), F(end)))
    return out
