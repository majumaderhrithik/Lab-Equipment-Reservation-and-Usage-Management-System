"""Lab Booking Agent: tool-calling loop with multi-turn memory, boundaries and termination rules.

The agent is deterministic (rule-based NLU + planner) so every behaviour is testable offline.
It never writes to the database except through the registered tools, and every tool call is traced.
"""
import re, json
from datetime import datetime, timedelta
import db, services as S

MAX_STEPS = 6                      # termination condition: at most 6 tool calls per user turn
SESSIONS = {}                      # session_id -> pending state (slots / options)

# ------------------------------------------------------------------ tools
GENERIC = {"microscope", "workstation"}                  # category nouns: not enough on their own to identify a device
FILLER = {"the", "a", "an", "any", "one", "book", "reserve", "use", "need", "want", "for", "my", "our", "to", "of", "this", "that", "free", "is", "i", "please", "some"}

def t_search_equipment(query):
    """Match devices by distinctive name tokens. A bare category noun ('microscope') matches all units of that
    category, but an unknown modifier ('electron microscope') matches nothing -- never guess a device."""
    q = query.lower(); rows = S.list_equipment(); scored = []
    stop = {"system", "high", "speed", "thermal", "the", "and"}
    known = {w for e in rows for w in re.findall(r"[a-z0-9]+", e["name"].lower())}
    unknown_mod = {m.group(1) for m in re.finditer(r"\b([a-z]+)\s+(?:microscope|workstation)\b", q)
                   if m.group(1) not in FILLER and m.group(1) not in known}
    for e in rows:
        toks = [w for w in re.findall(r"[a-z0-9]+", e["name"].lower()) if w not in stop and len(w) > 1]
        sc = sum(1 for w in toks if w not in GENERIC and re.search(rf"\b{re.escape(w)}", q))
        if "a100" in q and "gpu" in e["name"].lower(): sc += 1
        m = re.search(r"\b(?:cycler|pcr)\s+([ab])\b", q)
        if sc and m and e["name"].lower().endswith(" " + m.group(1)): sc += 3
        elif sc and m and e["name"].lower().startswith("pcr"): sc -= 1
        if sc > 0: scored.append((sc, e))
    if not scored and not unknown_mod:                      # generic fallback only when no distinctive token matched
        scored = [(1, e) for e in rows if any(w in GENERIC and re.search(r"\b" + w, q) for w in re.findall(r"[a-z0-9]+", e["name"].lower()))]
    if not scored: return []
    top = max(s for s, _ in scored)
    return [e for s, e in scored if s == top]

def t_check_availability(equipment_id, start, end):
    p = S.validate(equipment_id, start, end); return {"ok": not p, "problems": p}
def t_find_alternatives(equipment_id, start, end): return S.alternatives(equipment_id, start, end)
def t_create_reservation(equipment_id, user, start, end, purpose=""):
    return {"reservation_id": S.create_reservation(equipment_id, user, start, end, purpose)}
def t_cancel_reservation(reservation_id, user): S.cancel_reservation(reservation_id, user); return {"cancelled": reservation_id}
def t_list_my_reservations(user): return [r for r in S.list_reservations(user=user) if r["status"] in ("booked", "in_use")]
def t_report_repair(equipment_id, user, description, severity):
    rid = S.create_repair(equipment_id, user, description, severity)
    return {"repair_id": rid, "affected": S.affected_reservations(equipment_id) if severity == "major" else []}
def t_free_windows(equipment_id, date): return S.free_windows(equipment_id, date)

TOOLS = {"search_equipment": t_search_equipment, "check_availability": t_check_availability,
         "find_alternatives": t_find_alternatives, "create_reservation": t_create_reservation,
         "cancel_reservation": t_cancel_reservation, "list_my_reservations": t_list_my_reservations,
         "report_repair": t_report_repair, "free_windows": t_free_windows}

# ------------------------------------------------------------------ NLU helpers
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = {m: i + 1 for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"])}

def parse_date(text, today):
    t = text.lower()
    m = re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", t)
    if m: return datetime(int(m[1]), int(m[2]), int(m[3])).strftime("%Y-%m-%d"), m.group(0)
    m = re.search(r"\b(\d{1,2})/(\d{1,2})\b", t)
    if m: return datetime(today.year, int(m[1]), int(m[2])).strftime("%Y-%m-%d"), m.group(0)
    m = re.search(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})\b", t)
    if m: return datetime(today.year, MONTHS[m[1]], int(m[2])).strftime("%Y-%m-%d"), m.group(0)
    if "day after tomorrow" in t: return (today + timedelta(days=2)).strftime("%Y-%m-%d"), "day after tomorrow"
    if "tomorrow" in t: return (today + timedelta(days=1)).strftime("%Y-%m-%d"), "tomorrow"
    if re.search(r"\btoday\b", t): return today.strftime("%Y-%m-%d"), "today"
    m = re.search(r"\b(?:next\s+)?(monday|tuesday|wednesday|thursday|friday|saturday|sunday)\b", t)
    if m:
        d = (WEEKDAYS.index(m[1]) - today.weekday()) % 7 or 7
        return (today + timedelta(days=d)).strftime("%Y-%m-%d"), m.group(0)
    return None, None

def _hm(h, mi, ap):
    h = int(h); mi = int(mi or 0)
    if ap == "pm" and h < 12: h += 12
    if ap == "am" and h == 12: h = 0
    return h, mi

def parse_time(text):
    """returns (start 'HH:MM'|None, end 'HH:MM'|None, duration_hours|None)"""
    t = text.lower()
    t = re.sub(r"\b\d{4}-\d{1,2}-\d{1,2}\b|\b\d{1,2}/\d{1,2}\b", " ", t)
    t = re.sub(r"#\d+", " ", t)
    dur = None
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|h)\b", t)
    if m: dur = float(m[1]); t = t.replace(m.group(0), " ")
    m = re.search(r"\b(\d{1,2}(?::\d{2})?)\s*(am|pm)?\s*(?:-|–|to|until|till)\s*(\d{1,2}(?::\d{2})?)\s*(am|pm)?\b", t)
    if m and (":" in m[1] or ":" in m[3] or m[2] or m[4]):
        ap1, ap2 = m[2] or m[4], m[4] or m[2]
        h1, m1 = _hm(m[1].split(":")[0], (m[1].split(":") + [0])[1], ap1)
        h2, m2 = _hm(m[3].split(":")[0], (m[3].split(":") + [0])[1], ap2)
        return f"{h1:02d}:{m1:02d}", f"{h2:02d}:{m2:02d}", None
    m = re.search(r"\bfrom\s+(\d{1,2})\s+to\s+(\d{1,2})\b", t)
    if m: return f"{int(m[1]):02d}:00", f"{int(m[2]):02d}:00", None
    m = re.search(r"\b(\d{1,2}):(\d{2})\s*(am|pm)?\b", t) or re.search(r"\b(\d{1,2})()\s*(am|pm)\b", t) or re.search(r"\bat\s+(\d{1,2})()()\b", t)
    if m:
        h, mi = _hm(m[1], m[2], m[3]); return f"{h:02d}:{mi:02d}", None, dur
    for word, hh in (("morning", 9), ("afternoon", 14), ("evening", 19)):
        if word in t: return f"{hh:02d}:00", None, dur
    return None, None, dur

def parse_user(text):
    m = re.search(r"\b(?i:i'?m|i am|my name is|this is)\s+([A-Z][a-zA-Z]+)", text)
    return m.group(1) if m else None

# ------------------------------------------------------------------ agent
class Agent:
    def __init__(self, session="default", today=None):
        self.sid = session; self.today = today or datetime.now(); self.trace = []
        self.state = SESSIONS.setdefault(session, {"slots": {}, "options": [], "awaiting": None})

    def call(self, tool, **kw):
        if len(self.trace) >= MAX_STEPS: raise RuntimeError("step limit reached")
        try: res = TOOLS[tool](**kw); err = None
        except S.BizError as e: res, err = None, str(e)
        summary = err or (json.dumps(res, default=str)[:160])
        self.trace.append({"step": len(self.trace) + 1, "tool": tool, "args": kw, "result": summary, "error": bool(err)})
        if err: raise S.BizError(err)
        return res

    # -- main entry
    def run(self, message, user=None):
        self.trace = []
        try: reply = self._handle(message.strip(), user)
        except RuntimeError as e: reply = "I stopped because this request needed too many steps. Please simplify it."
        except S.BizError as e: reply = f"Sorry, that failed: {e}"
        db.x("INSERT INTO agent_log(ts,user_input,trace,reply) VALUES(?,?,?,?)", (db.now(), message, json.dumps(self.trace, default=str), reply))
        return {"reply": reply, "trace": self.trace, "awaiting": self.state["awaiting"], "options": self.state["options"]}

    def _handle(self, msg, user):
        low = msg.lower(); st = self.state
        user = user or parse_user(msg) or st["slots"].get("user")
        # ---- pending choice among alternatives
        if st["awaiting"] == "choice":
            if re.search(r"\b(no|cancel|never mind|nope)\b", low) and not re.search(r"\d", low):
                self.reset(); return "OK, I did not book anything."
            m = re.search(r"\b(?:option\s*)?([1-9])\b", low)
            pick = int(m.group(1)) if m else (1 if re.search(r"\b(yes|ok|sure|confirm|first)\b", low) else None)
            if pick:
                idx = pick - 1
                if 0 <= idx < len(st["options"]):
                    o = st["options"][idx]; u = user or st["slots"].get("user")
                    if not u: st["awaiting"] = "slots"; return "Who is booking? Please tell me your name."
                    r = self.call("create_reservation", equipment_id=o["equipment_id"], user=u, start=o["start"], end=o["end"], purpose=st["slots"].get("purpose", ""))
                    self.reset(); return f"Booked #{r['reservation_id']}: {o['equipment_name']}, {o['start']} - {o['end'][11:]} for {u}."
                return f"Please choose a number between 1 and {len(st['options'])}."
        # ---- intent
        intent = self.intent(low)
        if st["awaiting"] == "slots" and intent in ("unknown", "slots"): intent = st["slots"].get("intent", "book")
        if intent == "help" or intent == "unknown":
            return ("I can: book or check lab equipment (e.g. \"Book a PCR cycler tomorrow 14:00-16:00\"), "
                    "suggest alternatives when there is a conflict, list or cancel your reservations, and file repair reports "
                    "(e.g. \"The confocal microscope is broken\"). I do not know about anything outside this lab's equipment.")
        handler = {"book": self.do_book, "check": self.do_book, "my": self.do_my, "cancel": self.do_cancel, "repair": self.do_repair}[intent]
        return handler(msg, low, user, intent)

    def reset(self): self.state.update({"slots": {}, "options": [], "awaiting": None})

    def intent(self, low):
        if re.search(r"\b(broken|not working|doesn'?t work|fault|damaged|repair|malfunction|leak|smoke|won'?t (turn|start))", low): return "repair"
        if re.search(r"\bcancel\b", low): return "cancel"
        if re.search(r"\b(my reservations?|my bookings?|what have i booked|list (my )?reservations?)\b", low): return "my"
        if re.search(r"\b(book|reserve|schedule|need|want|use)\b", low): return "book"
        if re.search(r"\b(free|available|availability|open|is .* (taken|booked))\b", low): return "check"
        if re.search(r"\b(help|what can you do)\b", low): return "help"
        if re.search(r"\d|tomorrow|today|morning|afternoon|evening", low): return "slots"
        return "unknown"

    # -- booking / availability
    def do_book(self, msg, low, user, intent):
        st = self.state; sl = st["slots"]; sl["intent"] = intent
        sl.setdefault("purpose", "")
        d, _ = parse_date(msg, self.today)
        s, e, dur = parse_time(msg)
        if d: sl["date"] = d
        if s: sl["start"] = s
        if e: sl["end"] = e; sl.pop("dur", None)
        if dur: sl["dur"] = dur
        if user: sl["user"] = user
        m = re.search(r"\bfor\s+(?:my\s+|a\s+|an\s+)?([a-z ]{4,40}?)\s*(?:experiment|project|test|run|sample|analysis)", low)
        if m: sl["purpose"] = m.group(0)[4:]
        # equipment
        if "eq_ids" not in sl or re.search(r"\b(pcr|microscope|confocal|fluorescence|centrifuge|hplc|gpu|workstation|cycler|a100)\b", low):
            matches = self.call("search_equipment", query=low)
            if matches: sl["eq_ids"] = [x["id"] for x in matches]; sl["eq_names"] = [x["name"] for x in matches]
        # ---- follow-up questions for missing slots (one combined question)
        missing = []
        if "eq_ids" not in sl: missing.append("which equipment (e.g. PCR cycler, confocal microscope, centrifuge, GPU workstation)")
        if "date" not in sl: missing.append("which date")
        if intent == "book":
            if "start" not in sl: missing.append("the start time")
            if "end" not in sl and "dur" not in sl and "start" in sl: missing.append("the end time or duration")
            if not sl.get("user"): missing.append("your name")
        if missing:
            st["awaiting"] = "slots"
            return "To continue I still need: " + "; ".join(missing) + "."
        # ---- availability check only (date only)
        if intent == "check" and "end" not in sl and "dur" not in sl:
            lines = []
            for eid, name in zip(sl["eq_ids"], sl["eq_names"]):
                w = self.call("free_windows", equipment_id=eid, date=sl["date"])
                if not w:
                    eq = S.get_equipment(eid)
                    lines.append(f"- {name}: not available ({eq['status']})" if eq["status"] != "available" else f"- {name}: fully booked")
                else: lines.append(f"- {name}: free " + ", ".join(f"{a[11:]}-{b[11:]}" for a, b in w))
            self.reset(); return f"Availability on {sl['date']}:\n" + "\n".join(lines)
        start = f"{sl['date']} {sl['start']}"
        if "end" in sl: end = f"{sl['date']} {sl['end']}"
        elif "dur" in sl: end = S.F(S.P(start) + timedelta(hours=sl["dur"]))
        else: end = S.F(S.P(start) + timedelta(hours=1))
        if S.P(start) < self.today - timedelta(minutes=1) and S.P(start).date() <= self.today.date():
            if S.P(end) <= self.today:
                self.reset(); return "That time is already in the past. Please give a future date and time."
        # ---- try candidates in order
        problems_by = {}
        for eid, name in zip(sl["eq_ids"], sl["eq_names"]):
            r = self.call("check_availability", equipment_id=eid, start=start, end=end)
            if r["ok"]:
                if intent == "check":
                    self.reset(); return f"Yes, {name} is free {start} - {end[11:]}."
                res = self.call("create_reservation", equipment_id=eid, user=sl["user"], start=start, end=end, purpose=sl.get("purpose", ""))
                self.reset(); return f"Booked #{res['reservation_id']}: {name}, {start} - {end[11:]} for {sl['user']}."
            problems_by[eid] = (name, r["problems"])
        # ---- nothing free: hard rule violations vs conflicts
        eid0 = sl["eq_ids"][0]; name0, probs0 = problems_by[eid0]
        hard = [p for p in probs0 if "conflicts with" not in p]
        alts = self.call("find_alternatives", equipment_id=eid0, start=start, end=end)
        msg_out = f"{name0} cannot be booked for {start} - {end[11:]}: " + "; ".join(probs0) + "."
        if intent == "check" and not alts: self.reset(); return msg_out
        if alts:
            st["options"] = alts; st["awaiting"] = "choice"
            lines = [f"{i + 1}. {a['equipment_name']} {a['start'][11:]}-{a['end'][11:]}" + (f" (shifted {a['shift_min']} min)" if a['shift_min'] else " (same time, other unit)") for i, a in enumerate(alts)]
            return msg_out + "\nAlternatives:\n" + "\n".join(lines) + "\nReply with an option number to book it, or 'no'."
        self.reset(); return msg_out + " I found no alternative that day; try another date."

    # -- my reservations / cancel
    def do_my(self, msg, low, user, intent):
        if not user: self.state["awaiting"] = "slots"; self.state["slots"]["intent"] = "my"; return "Whose reservations? Please tell me your name."
        rows = self.call("list_my_reservations", user=user); self.reset()
        if not rows: return f"{user} has no active reservations."
        return f"Active reservations for {user}:\n" + "\n".join(f"- #{r['id']} {r['equipment_name']} {r['start_time']} - {r['end_time'][11:]} ({r['status']})" for r in rows)

    def do_cancel(self, msg, low, user, intent):
        m = re.search(r"#?\b(\d+)\b", msg)
        if not m: return "Which reservation? Please give its number, e.g. 'cancel #3'."
        if not user: self.state["awaiting"] = None; return "Please tell me your name first (e.g. \"I'm Alice, cancel #3\"); only the owner can cancel."
        self.call("cancel_reservation", reservation_id=int(m.group(1)), user=user); self.reset()
        return f"Reservation #{m.group(1)} has been cancelled."

    # -- repair
    def do_repair(self, msg, low, user, intent):
        matches = self.call("search_equipment", query=low)
        if len(matches) != 1: return "Which equipment is faulty? Please name one device (e.g. 'PCR cycler A', 'confocal microscope')."
        if not user: return "Please tell me your name so the repair report has a reporter (e.g. \"I'm Bob, the centrifuge is broken\")."
        eq = matches[0]
        sev = "major" if re.search(r"\b(broken|not working|doesn'?t work|won'?t|smoke|leak|dead|fail)", low) else "minor"
        r = self.call("report_repair", equipment_id=eq["id"], user=user, description=msg, severity=sev)
        out = f"Repair report #{r['repair_id']} filed for {eq['name']} ({sev})."
        if sev == "major":
            out += " The equipment is now marked 'maintenance' and cannot be booked."
            if r["affected"]:
                out += f"\n{len(r['affected'])} upcoming reservation(s) are affected:"
                for a in r["affected"][:3]:
                    alts = self.call("find_alternatives", equipment_id=eq["id"], start=a["start_time"], end=a["end_time"]) if len(self.trace) < MAX_STEPS else []
                    sug = f" -> suggest {alts[0]['equipment_name']} {alts[0]['start'][11:]}-{alts[0]['end'][11:]}" if alts else " -> no alternative found, contact the lab manager"
                    out += f"\n- #{a['id']} {a['user_name']} {a['start_time']}{sug}"
        return out
