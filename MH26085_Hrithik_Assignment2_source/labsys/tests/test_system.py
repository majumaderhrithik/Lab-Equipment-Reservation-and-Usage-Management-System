import os, sys, tempfile, unittest, json
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["LAB_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
import db, services as S, agent as A
TODAY = datetime(2026, 12, 10, 9, 0); S.NOW = lambda: TODAY
D = "2026-12-11"                                   # "tomorrow"
def fresh():
    if os.path.exists(db.DB_PATH): os.remove(db.DB_PATH)
    db.init(); A.SESSIONS.clear()
def eid(name): return db.q("SELECT id FROM equipment WHERE name=?", (name,), one=True)["id"]
def say(msg, user=None, sid="t"): return A.Agent(sid, today=TODAY).run(msg, user)

class ServiceTests(unittest.TestCase):
    def setUp(self): fresh(); self.pcr = eid("PCR Thermal Cycler A")
    def test_T01_book_free_slot(self): self.assertTrue(S.create_reservation(self.pcr, "Alice", f"{D} 14:00", f"{D} 16:00"))
    def test_T02_overlap_rejected(self):
        S.create_reservation(self.pcr, "Alice", f"{D} 14:00", f"{D} 16:00")
        with self.assertRaisesRegex(S.BizError, "conflicts"): S.create_reservation(self.pcr, "Bob", f"{D} 15:00", f"{D} 17:00")
    def test_T03_adjacent_allowed(self):
        S.create_reservation(self.pcr, "Alice", f"{D} 14:00", f"{D} 16:00")
        self.assertTrue(S.create_reservation(self.pcr, "Bob", f"{D} 16:00", f"{D} 17:00"))
    def test_T04_exceeds_max_hours(self):
        with self.assertRaisesRegex(S.BizError, "exceeds"): S.create_reservation(self.pcr, "Alice", f"{D} 09:00", f"{D} 14:00")
    def test_T05_outside_hours(self):
        with self.assertRaisesRegex(S.BizError, "opening hours"): S.create_reservation(self.pcr, "Alice", f"{D} 06:00", f"{D} 08:00")
    def test_T06_maintenance_rejected(self):
        with self.assertRaisesRegex(S.BizError, "not available"): S.create_reservation(eid("HPLC System"), "Alice", f"{D} 10:00", f"{D} 12:00")
    def test_T07_cross_day_rejected(self):
        with self.assertRaisesRegex(S.BizError, "single day"): S.create_reservation(eid("GPU Workstation (A100)"), "Alice", f"{D} 22:00", "2026-12-12 02:00")
    def test_T08_end_before_start(self):
        with self.assertRaisesRegex(S.BizError, "after start"): S.create_reservation(self.pcr, "Alice", f"{D} 16:00", f"{D} 14:00")
    def test_T09_cancel_permissions(self):
        r = S.create_reservation(self.pcr, "Alice", f"{D} 14:00", f"{D} 16:00")
        with self.assertRaisesRegex(S.BizError, "owner"): S.cancel_reservation(r, "Bob")
        S.cancel_reservation(r, "Alice"); self.assertEqual(S.get_reservation(r)["status"], "cancelled")
        self.assertTrue(S.create_reservation(self.pcr, "Bob", f"{D} 14:00", f"{D} 16:00"))   # slot released
    def test_T10_lifecycle_and_abnormal_return(self):
        r = S.create_reservation(self.pcr, "Alice", f"{D} 14:00", f"{D} 16:00")
        with self.assertRaises(S.BizError): S.check_out(r)                                    # cannot return before check-in
        S.check_in(r); self.assertEqual(S.get_reservation(r)["status"], "in_use")
        S.check_out(r, "abnormal", "Lid will not close")
        self.assertEqual(S.get_reservation(r)["status"], "completed")
        self.assertEqual(len(S.list_usage()), 1); self.assertEqual(len(S.list_repairs()), 1)
    def test_T11_major_repair_blocks_and_resolve_restores(self):
        rid = S.create_repair(self.pcr, "Alice", "Heater failed", "major")
        self.assertEqual(S.get_equipment(self.pcr)["status"], "maintenance")
        with self.assertRaises(S.BizError): S.create_reservation(self.pcr, "Bob", f"{D} 10:00", f"{D} 12:00")
        S.update_repair(rid, "resolved"); self.assertEqual(S.get_equipment(self.pcr)["status"], "available")
    def test_T12_alternatives_ranking(self):
        S.create_reservation(self.pcr, "Alice", f"{D} 14:00", f"{D} 16:00")
        a = S.alternatives(self.pcr, f"{D} 14:00", f"{D} 16:00")
        self.assertEqual(a[0]["kind"], "other_equipment"); self.assertEqual(a[0]["equipment_name"], "PCR Thermal Cycler B")
        self.assertTrue(all(not S.validate(o["equipment_id"], o["start"], o["end"]) for o in a))  # every suggestion is bookable
    def test_T15_alternatives_are_diverse_before_and_after(self):
        S.create_reservation(self.pcr, "Alice", f"{D} 14:00", f"{D} 16:00")
        S.set_equipment_status(eid("PCR Thermal Cycler B"), "maintenance")           # force same-equipment alternatives only
        a = S.alternatives(self.pcr, f"{D} 14:00", f"{D} 16:00")
        self.assertEqual([o["start"][11:] for o in a], ["12:00", "16:00"])             # nearest before + nearest after, no near-duplicates
    def test_T16_alternatives_for_broken_device_use_neighbour_unit(self):
        S.set_equipment_status(self.pcr, "maintenance"); S.create_reservation(eid("PCR Thermal Cycler B"), "Bob", f"{D} 10:00", f"{D} 12:00")
        a = S.alternatives(self.pcr, f"{D} 10:00", f"{D} 12:00")
        self.assertTrue(a and all(o["equipment_name"] == "PCR Thermal Cycler B" for o in a)); self.assertEqual({o["start"][11:] for o in a}, {"08:00", "12:00"})   # equal distance before/after
    def test_T13_persistence_across_restart(self):
        S.create_reservation(self.pcr, "Alice", f"{D} 14:00", f"{D} 16:00")
        import importlib; importlib.reload(db); importlib.reload(S); S.NOW = lambda: TODAY      # simulate process restart
        db.init(); self.assertEqual(len(S.list_reservations()), 1)
    def test_T14_empty_user_rejected(self):
        with self.assertRaises(S.BizError): S.create_reservation(self.pcr, "  ", f"{D} 14:00", f"{D} 16:00")

class AgentTests(unittest.TestCase):
    def setUp(self): fresh()
    def test_A01_direct_booking(self):
        r = say("Book PCR cycler A tomorrow 14:00-16:00", "Alice")
        self.assertIn("Booked #1", r["reply"]); self.assertEqual([t["tool"] for t in r["trace"]], ["search_equipment", "check_availability", "create_reservation"])
    def test_A02_followup_questions_multi_turn(self):
        r = say("I need the confocal microscope", "Alice"); self.assertIn("still need", r["reply"]); self.assertIn("which date", r["reply"])
        r = say("tomorrow at 10:00", "Alice"); self.assertIn("end time or duration", r["reply"])
        r = say("for 2 hours", "Alice"); self.assertIn("Booked #1", r["reply"]); self.assertIn("10:00 - 12:00", r["reply"])
    def test_A03_conflict_then_choose_option(self):
        S.create_reservation(eid("Confocal Microscope"), "Bob", f"{D} 10:00", f"{D} 12:00")
        r = say("Book the confocal microscope tomorrow 10:00-12:00", "Alice")
        self.assertIn("Alternatives", r["reply"]); self.assertEqual(r["awaiting"], "choice"); self.assertGreaterEqual(len(r["options"]), 1)
        r2 = say("1", "Alice"); self.assertIn("Booked #2", r2["reply"])
        self.assertEqual(S.get_reservation(2)["user_name"], "Alice")
    def test_A04_generic_pcr_picks_free_unit(self):
        S.create_reservation(eid("PCR Thermal Cycler A"), "Bob", f"{D} 14:00", f"{D} 16:00")
        r = say("Book a PCR cycler tomorrow 14:00-16:00", "Alice")
        self.assertIn("PCR Thermal Cycler B", r["reply"]); self.assertIn("Booked", r["reply"])
    def test_A05_unknown_equipment_asks(self):
        r = say("Book the electron microscope tomorrow 10:00-12:00", "Alice"); self.assertIn("which equipment", r["reply"]); self.assertEqual(S.list_reservations(), [])
    def test_A06_repair_cascade(self):
        S.create_reservation(eid("Fluorescence Microscope"), "Bob", f"{D} 10:00", f"{D} 12:00")
        r = say("The fluorescence microscope is broken", "Alice")
        self.assertIn("maintenance", r["reply"]); self.assertIn("#1 Bob", r["reply"]); self.assertIn("suggest", r["reply"])
        self.assertEqual(S.get_equipment(eid("Fluorescence Microscope"))["status"], "maintenance")
    def test_A07_cannot_cancel_others(self):
        S.create_reservation(eid("High-Speed Centrifuge"), "Bob", f"{D} 10:00", f"{D} 11:00")
        r = say("cancel #1", "Alice"); self.assertIn("owner", r["reply"]); self.assertEqual(S.get_reservation(1)["status"], "booked")
        r = say("cancel #1", "Bob"); self.assertIn("cancelled", r["reply"])
    def test_A08_past_time_refused(self):
        r = say("Book PCR cycler A today 07:00-08:00", "Alice"); self.assertIn("past", r["reply"]); self.assertEqual(S.list_reservations(), [])
    def test_A09_maintenance_equipment_explained(self):
        r = say("Book the HPLC tomorrow 10:00-12:00", "Alice"); self.assertIn("not available", r["reply"]); self.assertEqual(S.list_reservations(), [])
    def test_A10_availability_windows(self):
        S.create_reservation(eid("High-Speed Centrifuge"), "Bob", f"{D} 10:00", f"{D} 11:00")
        r = say("Is the centrifuge free tomorrow?", "Alice"); self.assertIn("08:00-10:00", r["reply"]); self.assertIn("11:00-22:00", r["reply"])
    def test_A11_decline_options_books_nothing(self):
        S.create_reservation(eid("Confocal Microscope"), "Bob", f"{D} 10:00", f"{D} 12:00")
        say("Book the confocal microscope tomorrow 10:00-12:00", "Alice"); r = say("no", "Alice")
        self.assertIn("did not book", r["reply"]); self.assertEqual(len(S.list_reservations()), 1)
    def test_A12_exceed_limit_not_silently_changed(self):
        r = say("Book the centrifuge tomorrow 08:00-14:00", "Alice"); self.assertIn("exceeds", r["reply"]); self.assertEqual(S.list_reservations(), [])
    def test_A13_missing_name_asks(self):
        r = say("Book PCR cycler A tomorrow 14:00-16:00"); self.assertIn("your name", r["reply"]); self.assertEqual(S.list_reservations(), [])
        r = say("I'm Carol"); self.assertIn("Booked #1", r["reply"]); self.assertEqual(S.get_reservation(1)["user_name"], "Carol")
    def test_A16_generic_category_noun_tries_all_units(self):
        S.create_reservation(eid("Confocal Microscope"), "Bob", f"{D} 10:00", f"{D} 12:00")
        r = say("Book a microscope tomorrow 10:00-12:00", "Alice"); self.assertIn("Fluorescence Microscope", r["reply"]); self.assertIn("Booked", r["reply"])
    def test_A14_agent_log_persisted(self): say("help"); self.assertEqual(len(db.q("SELECT * FROM agent_log")), 1)
    def test_A15_my_reservations(self):
        say("Book PCR cycler A tomorrow 14:00-16:00", "Alice"); r = say("show my reservations", "Alice"); self.assertIn("PCR Thermal Cycler A", r["reply"])

if __name__ == "__main__":
    unittest.main(verbosity=2)
