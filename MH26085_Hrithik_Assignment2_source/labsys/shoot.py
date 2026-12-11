import os, sys, time, subprocess, json, urllib.request
from datetime import datetime, timedelta
ROOT = os.path.dirname(os.path.abspath(__file__)); os.chdir(ROOT)
DBF = os.path.join(ROOT, "demo.db"); os.environ["LAB_DB"] = DBF
if os.path.exists(DBF): os.remove(DBF)
sys.path.insert(0, ROOT)
import db, services as S
db.init()
tom = (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%d")
eid = lambda n: db.q("SELECT id FROM equipment WHERE name=?", (n,), one=True)["id"]
S.create_reservation(eid("Confocal Microscope"), "Bob", f"{tom} 10:00", f"{tom} 12:00", "cell imaging")
S.create_reservation(eid("PCR Thermal Cycler A"), "Dave", f"{tom} 14:00", f"{tom} 16:00", "gene amplification")
S.create_reservation(eid("High-Speed Centrifuge"), "Eve", f"{tom} 09:00", f"{tom} 10:00", "sample prep")
S.create_reservation(eid("Fluorescence Microscope"), "Frank", f"{tom} 13:00", f"{tom} 15:00", "staining check")

def start():
    p = subprocess.Popen([sys.executable, "app.py"], env=os.environ.copy(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(50):
        try: urllib.request.urlopen("http://127.0.0.1:5000/api/stats"); return p
        except Exception: time.sleep(0.2)
    raise SystemExit("server did not start")
def post(path, body):
    r = urllib.request.Request("http://127.0.0.1:5000/api/" + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r).read())

from playwright.sync_api import sync_playwright
srv = start(); SH = "docs/shots/"
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 860})
    pg.goto("http://127.0.0.1:5000/#equip"); pg.wait_for_timeout(600)
    pg.screenshot(path=SH + "01_equipment.png", full_page=True)
    # manual booking with conflict -> alternatives
    pg.click("nav button[data-k=book]"); pg.fill("#who", "Alice")
    pg.select_option("#b-eq", label="PCR Thermal Cycler A (Bio Lab 201)")
    pg.fill("#b-date", tom); pg.fill("#b-s", "14:00"); pg.fill("#b-e", "16:00"); pg.fill("#b-p", "PCR for project X")
    pg.click("text=Reserve"); pg.wait_for_timeout(700)
    pg.screenshot(path=SH + "02_conflict_alternatives.png", full_page=True)
    pg.click("text=Show free time"); pg.wait_for_timeout(500)
    pg.screenshot(path=SH + "03_free_time.png", full_page=True)
    # agent: generic PCR request -> tries A (conflict) then B
    pg.click("nav button[data-k=ag]"); pg.wait_for_timeout(300)
    pg.fill("#ag-in", "Book a PCR cycler tomorrow 14:00-16:00 for my gene amplification experiment"); pg.press("#ag-in", "Enter"); pg.wait_for_timeout(900)
    pg.screenshot(path=SH + "04_agent_direct_booking.png", full_page=True)
    # agent: multi-turn follow-up then conflict -> options -> confirm
    pg.click("text=New chat")
    for m in ["I need the confocal microscope", "tomorrow at 10:00", "for 2 hours"]:
        pg.fill("#ag-in", m); pg.press("#ag-in", "Enter"); pg.wait_for_timeout(700)
    pg.screenshot(path=SH + "05_agent_followup_conflict.png", full_page=True)
    pg.click("text=Option 1"); pg.wait_for_timeout(800)
    pg.screenshot(path=SH + "06_agent_choose_option.png", full_page=True)
    # agent: repair cascade
    pg.click("text=New chat")
    pg.fill("#ag-in", "The fluorescence microscope is broken, the lamp will not turn on"); pg.press("#ag-in", "Enter"); pg.wait_for_timeout(900)
    pg.screenshot(path=SH + "07_agent_repair_cascade.png", full_page=True)
    # agent: boundary cases
    pg.click("text=New chat")
    for m in ["Book the electron microscope tomorrow 10:00-12:00", "Book the HPLC tomorrow 10:00-12:00", "cancel #2"]:
        pg.fill("#ag-in", m); pg.press("#ag-in", "Enter"); pg.wait_for_timeout(700)
    pg.screenshot(path=SH + "08_agent_boundaries.png", full_page=True)
    b.close()

# lifecycle via API: check-in Dave's PCR booking, abnormal return -> usage record + auto repair
rid = db.q("SELECT id FROM reservations WHERE user_name='Dave'", one=True)["id"]
post(f"reservations/{rid}/checkin", {}); post(f"reservations/{rid}/checkout", {"condition": "abnormal", "remark": "Heated lid does not close"})
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 700})
    for tab, name in (("use", "09_usage"), ("rep", "10_repairs"), ("book", "11_reservations")):
        pg.goto(f"http://127.0.0.1:5000/#{tab}"); pg.reload(); pg.wait_for_timeout(600); pg.screenshot(path=SH + name + ".png", full_page=True)
    b.close()
# persistence: kill server, restart, reload page
srv.terminate(); srv.wait(); time.sleep(0.5); srv = start()
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1280, "height": 700})
    pg.goto("http://127.0.0.1:5000/#book"); pg.reload(); pg.wait_for_timeout(700); pg.screenshot(path=SH + "12_after_restart.png", full_page=True); b.close()
srv.terminate(); print("shots:", sorted(os.listdir(SH)))
