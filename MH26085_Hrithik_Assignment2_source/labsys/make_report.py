import os, re
from PIL import Image as PI
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_CENTER
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak, KeepTogether, Preformatted

FD = "/usr/share/fonts/truetype/dejavu/"
pdfmetrics.registerFont(TTFont("S", FD + "DejaVuSans.ttf")); pdfmetrics.registerFont(TTFont("SB", FD + "DejaVuSans-Bold.ttf"))
pdfmetrics.registerFont(TTFont("M", FD + "DejaVuSansMono.ttf")); pdfmetrics.registerFontFamily("S", normal="S", bold="SB")
SH = "docs/shots/"
st = lambda n, **k: ParagraphStyle(n, **{"fontName": "S", "fontSize": 9.5, "leading": 14, **k})
BODY = st("b"); H1 = st("h1", fontName="SB", fontSize=16, leading=20, spaceBefore=14, spaceAfter=8, textColor=colors.HexColor("#1e3a8a"))
H2 = st("h2", fontName="SB", fontSize=12, leading=16, spaceBefore=10, spaceAfter=4, textColor=colors.HexColor("#1f2937"))
CAP = st("c", fontSize=8.5, leading=11, textColor=colors.HexColor("#4b5563"), alignment=TA_CENTER, spaceAfter=10)
CELL = st("cell", fontSize=8.3, leading=11); CELLB = st("cellb", fontName="SB", fontSize=8.3, leading=11, textColor=colors.white)
CODE = ParagraphStyle("code", fontName="M", fontSize=7.8, leading=10.5, backColor=colors.HexColor("#f3f4f6"), borderPadding=5, leftIndent=4, rightIndent=4, spaceBefore=3, spaceAfter=8)
P = lambda t, s=BODY: Paragraph(t, s)
def bullets(items): return [P("• " + i, st("bl", leftIndent=12, firstLineIndent=-9, spaceAfter=2)) for i in items]
def esc(t): return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
import textwrap
def code(t, reflow=True):
    if reflow: t = "\n".join(textwrap.wrap(" ".join(t.split("\n")), 98))
    else: t = "\n".join(l for x in t.split("\n") for l in (textwrap.wrap(x, 98) or [""]))
    return Preformatted(t, CODE)
def img(name, w=16.5 * cm, maxh=11.5 * cm, cap=None):
    a, b = PI.open(SH + name).size; h = w * b / a
    if h > maxh: w, h = maxh * a / b, maxh
    out = [Image(SH + name, w, h)]
    if cap: out.append(P(cap, CAP))
    return KeepTogether(out)
def table(rows, widths, head=True):
    data = [[P(c, CELLB if (head and i == 0) else CELL) if isinstance(c, str) else c for c in r] for i, r in enumerate(rows)]
    t = Table(data, colWidths=widths, repeatRows=1 if head else 0)
    sty = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
           ("LEFTPADDING", (0, 0), (-1, -1), 5), ("RIGHTPADDING", (0, 0), (-1, -1), 5), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if head: sty += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e3a8a"))] + [("BACKGROUND", (0, i), (-1, i), colors.HexColor("#f9fafb")) for i in range(2, len(rows), 2)]
    t.setStyle(TableStyle(sty)); return t

def footer(c, d):
    c.saveState(); c.setFont("S", 8); c.setFillColor(colors.HexColor("#6b7280"))
    c.drawString(2 * cm, 1.1 * cm, "Assignment 2 - Lab Equipment Reservation System"); c.drawRightString(A4[0] - 2 * cm, 1.1 * cm, f"Page {d.page}"); c.restoreState()

S = []
# ---------------- cover
S += [Spacer(1, 3.2 * cm), P("Design and Development of an Intelligent Business System", st("t0", fontName="SB", fontSize=13, alignment=TA_CENTER, textColor=colors.HexColor("#6b7280"))),
      Spacer(1, 10), P("Lab Equipment Reservation<br/>and Usage Management System", st("t1", fontName="SB", fontSize=26, leading=32, alignment=TA_CENTER, textColor=colors.HexColor("#1e3a8a"))),
      Spacer(1, 8), P("with a tool-calling Booking Agent", st("t2", fontSize=14, alignment=TA_CENTER)), Spacer(1, 2.2 * cm),
      table([["Assignment", "Second Assignment - Development Report"], ["Name", "Hrithik"], ["Student ID", "____________ (fill in before submitting)"],
             ["Reference topic", "Laboratory Equipment Reservation and Usage Management System"], ["Completion", "Individual, one system per person"],
             ["Stack", "Python 3.12, Flask, SQLite, vanilla JS; built with a programming agent (Claude)"]], [4 * cm, 12.5 * cm], head=False),
      PageBreak()]

# ---------------- 1 intro
S += [P("1. System Introduction", H1),
      P("<b>Target users and scenario.</b> A university teaching/research lab shares expensive instruments (PCR cyclers, confocal and fluorescence microscopes, a centrifuge, an HPLC, a GPU workstation) among students and staff. "
        "Today bookings are made by chat or paper sheets, so double-booking, use of broken equipment and lost fault reports are common. The system serves two roles: "
        "<b>lab users</b> (students/researchers who reserve, check in/out and report faults) and the <b>lab manager</b> (maintains the equipment register and closes repair requests)."),
      P("<b>Problems solved.</b> (1) Prevent conflicting or rule-breaking reservations; (2) when a request cannot be met, immediately offer workable alternatives instead of a bare 'no'; "
        "(3) keep a usage history; (4) turn faults into repair requests that automatically block unsafe equipment and expose the bookings they affect."),
      P("2. Modules and Business Process", H1),
      table([["Module", "Main functions", "Shared data"],
             ["M1 Equipment register", "Add equipment; opening hours; max booking length; status (available / maintenance / retired)", "equipment"],
             ["M2 Reservations", "Create / cancel; conflict, hours and length validation; free-time view; alternatives; check-in / check-out", "reservations -> equipment"],
             ["M3 Usage records", "Created at check-in, completed at check-out; return condition normal / abnormal", "usage_records -> reservations"],
             ["M4 Repair requests", "Report fault; major fault sets equipment to maintenance; resolve restores it; abnormal return auto-creates a request", "repairs -> equipment"],
             ["M5 Booking Agent", "Natural-language booking, availability, cancel, my reservations, fault report; calls 8 tools and shows a tool-call trace", "all of the above + agent_log"]],
            [3.4 * cm, 9.6 * cm, 3.5 * cm]), Spacer(1, 6),
      P("<b>Complete business process (input to result).</b> Alice asks the agent for a PCR cycler -> the agent searches equipment, checks availability, finds the first unit is taken, books the second unit -> "
        "Alice checks in on the day (usage record opens) -> returns the device marked 'abnormal' -> the system closes the usage record, opens a repair request and the manager resolves it -> the device becomes bookable again. "
        "Every step reads or writes the same SQLite tables, so a change in one module is immediately visible in the others (e.g. a major fault removes the device from the booking form and lists affected reservations)."),
      img("fig_arch.png", 15 * cm, 8 * cm, "Figure 1. Architecture and data flow"), PageBreak()]

# ---------------- 3 requirements
S += [P("3. Requirements and Acceptance Criteria", H1),
      P("Acceptance criteria were fixed before implementation and each is covered by an automated test (Section 7)."),
      table([["ID", "Acceptance criterion", "Test(s)"],
             ["AC1", "A reservation overlapping an active one on the same device is rejected; back-to-back bookings are allowed", "T02, T03"],
             ["AC2", "Bookings must respect opening hours, the per-device maximum length, a single day, end &gt; start, and a non-empty user", "T04, T05, T07, T08, T14"],
             ["AC3", "Equipment in maintenance can never be booked; a major fault blocks it and resolving restores it", "T06, T11, A09, A06"],
             ["AC4", "Only the owner can cancel; a cancelled slot is released", "T09, A07"],
             ["AC5", "Lifecycle booked -> in use -> completed writes a usage record; abnormal return opens a repair request", "T10"],
             ["AC6", "On conflict the system proposes valid, diverse alternatives (other unit at the same time, nearest slot before/after)", "T12, T15, T16, A03"],
             ["AC7", "Agent asks one follow-up for missing information, remembers earlier turns, never guesses a device or user, and books nothing when the user declines", "A02, A05, A11, A13, A16"],
             ["AC8", "Business data survives a refresh and a server restart", "T13, A14, screenshot 12"]],
            [1.3 * cm, 12.2 * cm, 3 * cm]), Spacer(1, 6),
      P("4. Agent Design", H1),
      P("<b>Role and goal.</b> 'Lab booking assistant': turn a short natural-language request into a correct, conflict-free reservation (or a clear explanation and options), without ever bypassing the business rules. "
        "The agent is deterministic (rule-based language understanding plus a planner that chooses the next tool from the previous tool's result), which makes every behaviour reproducible and testable offline; "
        "an LLM could replace the intent/slot parser without changing the tools, rules or tests."),
      table([["Tool", "Parameters", "Purpose / returns"],
             ["search_equipment", "query", "Match devices by distinctive name tokens; bare category noun matches all units; unknown modifier matches none"],
             ["check_availability", "equipment_id, start, end", "{ok, problems[]} using the same validator as the API"],
             ["find_alternatives", "equipment_id, start, end", "Up to 3 ranked options (other unit same time, nearest slot before / after)"],
             ["create_reservation", "equipment_id, user, start, end, purpose", "Writes the booking; raises on any rule violation"],
             ["cancel_reservation", "reservation_id, user", "Owner-only cancel"],
             ["list_my_reservations", "user", "Active reservations of the user"],
             ["report_repair", "equipment_id, user, description, severity", "Files repair; major -&gt; maintenance; returns affected bookings"],
             ["free_windows", "equipment_id, date", "Contiguous free ranges on a day"]], [3.6 * cm, 4.6 * cm, 8.3 * cm]),
      Spacer(1, 6), img("fig_agent.png", 15.5 * cm, 7.5 * cm, "Figure 2. Agent decision loop"),
      P("<b>Behaviour boundaries.</b>"), *bullets([
          "Writes only through tools, and tools call the same validator as the UI; the agent cannot override opening hours, length limits, maintenance status or ownership.",
          "Books immediately only when the user explicitly asked to book; alternatives are <i>proposed</i> and booked only after the user picks a number.",
          "Never guesses: unknown device, missing date/time/duration or missing user name triggers one combined follow-up question and nothing is written.",
          "Past times are refused; a request longer than the device limit is explained, not silently shortened.",
          "Out-of-scope messages get a help text describing what the agent can do."]),
      P("<b>Termination conditions.</b> A turn ends on: success (booked / listed / cancelled / filed), a follow-up question, a refusal with explanation, the user declining the options, or a hard limit of <b>6 tool calls per turn</b>. "
        "Every turn (input, tool trace, reply) is stored in the agent_log table."), PageBreak()]

# ---------------- 5 prompts
S += [P("5. Development Process and Key Prompts", H1),
      P("Order followed: define requirements -> split into modules -> implement the basic process -> integrate the agent -> test and improve. "
        "Below are the key prompts issued to the programming agent at each stage, what was produced, and how the result was checked. Test failures and screenshots drive the later prompts."),
      P("Stage 1 - Requirements and solution", H2),
      code(esc("I need to develop a Lab Equipment Reservation and Usage Management System for students and lab managers, with 5 modules\n"
               "(equipment, reservations, usage records, repairs, booking agent). First clarify requirements and list acceptance test cases.\n"
               "Data must be persistent (SQLite). The agent must call tools and decide the next step from tool results; ask follow-up\n"
               "questions if information is missing. Describe the plan, run a check after each phase, then report changes and results.")),
      P("<b>Outcome:</b> agent proposed Flask + SQLite, the 5 modules, the 4-table data model and the 8 acceptance criteria in Section 3. <b>Check:</b> criteria reviewed against the assignment's 'complete process' and 'persistence' requirements."),
      P("Stage 2 - Module development and integration", H2),
      code(esc("Phase 1: implement db.py (schema + seed of 7 devices, one in maintenance) and services.py: validate(), find_conflicts(),\n"
               "create/cancel/check_in/check_out, create_repair/update_repair, free_windows(), alternatives(). Business rules: opening hours,\n"
               "max hours per booking, same-day only, no overlap (adjacent allowed), maintenance blocks booking, owner-only cancel.\n"
               "Phase 2: app.py REST API and a single-page UI with tabs for each module; user must see errors and suggested alternatives.\n"
               "After each phase run it and report what was actually created and what the checks showed.")),
      P("<b>Outcome:</b> files db.py, services.py, app.py, static/index.html, static/app.js. Modules share data through foreign keys (reservations -> equipment, usage_records -> reservations, repairs -> equipment). "
        "<b>Check:</b> service-level tests T01-T16 and manual UI run (Section 6)."),
      P("Stage 3 - Intelligent agent", H2),
      code(esc("Add agent.py: a Booking Agent with tools search_equipment, check_availability, find_alternatives, create_reservation,\n"
               "cancel_reservation, list_my_reservations, report_repair, free_windows. Role: book conflict-free reservations in natural language.\n"
               "It must: keep multi-turn state, ask ONE combined follow-up for missing date/time/duration/equipment/user, try every matching unit\n"
               "for a generic request, offer numbered alternatives on conflict and book only after the user picks one, refuse past times and\n"
               "never override business rules, stop after 6 tool calls, and log every turn with its tool trace. Show the trace in the UI.")),
      P("<b>Outcome:</b> agent.py (tools, parser, planner) and the Agent tab with a live trace. <b>Check:</b> agent tests A01-A16."),
      P("Stage 4 - Debugging and repair (example prompt)", H2),
      code(esc("Test A05 fails: 'Book the electron microscope tomorrow 10:00-12:00' created reservation #1 for the Confocal Microscope.\n"
               "Expected: the agent asks which equipment and writes nothing. Reproduce, fix search_equipment so an unknown modifier can never\n"
               "resolve to a device, then re-run the whole suite and report any regression.")),
      P("Stage 5 - Acceptance and improvement (example prompt)", H2),
      code(esc("Review the screenshots against the acceptance criteria. Alternatives 2 and 3 for the confocal booking (12:00 and 12:30) are\n"
               "near-duplicates; when a broken device has bookings the cascade says 'no alternative' although a neighbouring unit is free later.\n"
               "Improve the ranking, add tests for both cases, re-run all tests and regenerate the screenshots.")),
      PageBreak()]

# ---------------- 6 screenshots
S += [P("6. Screenshots of Core Functions", H1)]
shots = [("01_equipment.png", "Screenshot 1. Equipment register with status; the HPLC is in maintenance and cannot be booked."),
         ("02_conflict_alternatives.png", "Screenshot 2. Manual booking of PCR Cycler A 14:00-16:00 conflicts with Dave's booking; the error is shown and three valid alternatives are offered (other unit at the same time, nearest slots before/after)."),
         ("03_free_time.png", "Screenshot 3. 'Show free time' timeline for the selected device and date."),
         ("04_agent_direct_booking.png", "Screenshot 4. Agent: 'Book a PCR cycler ...' - the trace shows it checked unit A (conflict), then unit B, and created the reservation."),
         ("05_agent_followup_conflict.png", "Screenshot 5. Multi-turn agent: follow-up questions for date, time and duration, then a conflict with Bob's booking and numbered alternatives."),
         ("06_agent_choose_option.png", "Screenshot 6. The user picks Option 1; only now does the agent create the reservation."),
         ("07_agent_repair_cascade.png", "Screenshot 7. 'The fluorescence microscope is broken': a major repair is filed, the device is blocked, and the two affected bookings get replacement suggestions."),
         ("08_agent_boundaries.png", "Screenshot 8. Boundaries: unknown device -> follow-up (nothing booked); device in maintenance -> explained refusal; cancelling someone else's booking -> refused."),
         ("09_usage.png", "Screenshot 9. Usage record created at check-in and closed at an abnormal check-out."),
         ("10_repairs.png", "Screenshot 10. The abnormal return automatically opened a repair request (plus the agent's earlier fault report)."),
         ("11_reservations.png", "Screenshot 11. Reservation list with status tags after the full lifecycle."),
         ("12_after_restart.png", "Screenshot 12. Server stopped and restarted, page reloaded: all reservations, statuses and records are still there (persistence).")]
for n, c in shots: S.append(img(n, 16.3 * cm, 10.2 * cm, c))
S.append(PageBreak())

# ---------------- 7 tests
S += [P("7. Test Results", H1),
      P("32 automated tests (16 service tests T01-T16 and 16 agent tests A01-A16) run against a fresh temporary database with a fixed clock (2026-12-10 09:00) so results are repeatable. "
        "<b>Final result: 32 run, 32 passed, 0 failed</b>. Command: <font name='M'>python tests/test_system.py -v</font>."),
      img("13_test_results.png", 15 * cm, 11.5 * cm, "Screenshot 13. Full test run"),
      P("Selected cases", H2),
      table([["Case", "Input / action", "Expected", "Result"],
             ["T02", "Bob books 15:00-17:00 while Alice holds 14:00-16:00", "Rejected: conflicts with reservation", "Pass"],
             ["T03", "Bob books 16:00-17:00 right after Alice", "Accepted (adjacent)", "Pass"],
             ["T06", "Book the HPLC (maintenance)", "Rejected: not available", "Pass"],
             ["T10", "Check-out before check-in; later abnormal return", "Error; then usage record + auto repair", "Pass"],
             ["T13", "Create booking, reload modules / restart", "Booking still present", "Pass"],
             ["A02", "'I need the confocal' -> 'tomorrow at 10:00' -> 'for 2 hours'", "Two follow-ups then booked 10:00-12:00", "Pass"],
             ["A03", "Conflict, user answers '1'", "Alternative booked for the right user", "Pass"],
             ["A05", "'electron microscope'", "Ask which equipment; nothing written", "Pass (after fix #1)"],
             ["A07", "Alice cancels Bob's reservation", "Refused; Bob can cancel", "Pass"],
             ["A08", "Book today 07:00-08:00 (now 09:00)", "Refused as past", "Pass"],
             ["A12", "Centrifuge 08:00-14:00 (limit 2h)", "Explained, not silently shortened", "Pass"]],
            [1.3 * cm, 6.3 * cm, 5.9 * cm, 3 * cm]),
      PageBreak()]

# ---------------- 8 problems
S += [P("8. Problems Encountered and Improvements", H1),
      P("Each item lists the reproduction, expected vs actual behaviour, the modification requested, and the retest result.")]
probs = [
 ("#1 Wrong device booked (found by test A05)", "Book the electron microscope tomorrow 10:00-12:00", "Ask which equipment; no reservation", "Created reservation #1 on the Confocal Microscope because the word 'microscope' matched",
  "Split name tokens into distinctive (confocal, pcr, hplc ...) and generic (microscope, workstation); an unknown modifier before a generic noun matches nothing.", "A05 passes"),
 ("#2 User name not recognised (test A13)", "'I'm Carol' after being asked for a name", "Name stored, booking completed", "Agent asked for the name again; the regex was case-sensitive on 'I'm'",
  "Made the introduction phrase case-insensitive while still requiring a capitalised name: (?i:i'm|i am|my name is).", "A13 passes"),
 ("#3 Regression from fix #1 (tests A03, A06, A11)", "'the confocal microscope' / 'fluorescence microscope'", "Match exactly one unit", "Both microscopes matched, so the agent booked the wrong one and skipped the conflict",
  "Generic-noun fallback now applies only when no distinctive token matched anywhere. Full suite re-run after every change caught this at once.", "All pass"),
 ("#4 Near-duplicate alternatives (seen in Screenshot 5)", "Confocal 10:00-12:00 taken", "Diverse options", "Options 2 and 3 were 12:00 and 12:30",
  "Alternatives now pick the nearest free slot before and after the request (plus same-time other units); test T15.", "T15 passes"),
 ("#5 Over-pessimistic fault cascade (Screenshot 7, first run)", "Fluorescence microscope broken with a booking at 10:00", "Suggest a neighbouring unit at another time", "'no alternative found'",
  "For unavailable devices alternatives now search other same-category units at nearby times; test T16.", "T16 passes; screenshot regenerated"),
 ("#6 UI: toast hid the header statistics", "Trigger any error", "Counters stay visible", "Red toast covered the counters (Screenshot 2, first run)", "Moved the toast to the bottom-right corner.", "Verified visually"),
]
rows = [["Problem", "Reproduce / expected / actual", "Modification", "Retest"]]
for t, r, e, a, f, rt in probs: rows.append([f"<b>{t}</b>", f"{r}<br/><b>Expected:</b> {e}<br/><b>Actual:</b> {a}", f, rt])
S += [table(rows, [3.4 * cm, 6 * cm, 5 * cm, 2.1 * cm]), Spacer(1, 6),
      P("Lessons: (1) the agent proposed code quickly, but the acceptance tests - not reading the code - exposed the wrong-device bug; (2) every fix was followed by a full re-run, which caught regression #3 immediately; "
        "(3) reviewing screenshots found quality problems (#4, #5) that all tests were passing for.")]

S += [P("9. Usage Boundaries and Known Failure Scenarios", H1)] + bullets([
      "<b>Language coverage:</b> the parser handles English phrases such as 'tomorrow', 'next Friday', '14:00-16:00', '2pm for 2 hours', 'morning/afternoon'. Unusual wording (e.g. 'the day after the holiday', other languages) is not understood; the agent then asks for the missing detail rather than guessing.",
      "<b>Equipment matching:</b> only the registered inventory is known. A device added later is matched by the tokens in its name; very generic names may be ambiguous and cause a wrong follow-up question, never a silent wrong booking.",
      "<b>Identity:</b> there is no login. The user name is a text field, so ownership checks protect against accidents, not against a malicious user. A real deployment needs authentication.",
      "<b>Agent session state</b> (pending options, partial slots) is kept in memory: a server restart during a conversation loses the pending choice. Business data and the agent log are persisted.",
      "<b>Scheduling model:</b> single day per booking, 30-minute search granularity, one time zone, no recurring bookings, no editing of a reservation (cancel and re-book). The 'past time' check uses the server clock.",
      "<b>Concurrency:</b> SQLite with a single-process Flask server; two simultaneous requests could in theory both pass validation. A production version needs a unique/exclusion constraint or a transaction around check-and-insert.",
      "<b>Agent intelligence:</b> it is rule-based, so it cannot reason about novel requests. It is deliberately conservative: when unsure it asks or refuses."])

S += [P("10. How to Run", H1),
      code("pip install flask\npython app.py                    # http://127.0.0.1:5000 (creates lab.db, 7 seeded devices)\npython tests/test_system.py -v   # 32 tests\npython shoot.py                  # rebuild demo data + screenshots (needs playwright)", reflow=False),
      P("Source files: db.py (schema), services.py (business rules), agent.py (agent + tools), app.py (REST API), static/index.html + static/app.js (UI), tests/test_system.py.")]

SimpleDocTemplate("docs/report.pdf", pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm, bottomMargin=1.8 * cm,
                  title="Assignment 2 - Lab Equipment Reservation System", author="Hrithik").build(S, onFirstPage=lambda c, d: None, onLaterPages=footer)
print("pdf built")
