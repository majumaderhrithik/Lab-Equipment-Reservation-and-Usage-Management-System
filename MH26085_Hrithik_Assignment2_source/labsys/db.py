"""SQLite persistence layer for the Lab Equipment Reservation system."""
import sqlite3, os
from datetime import datetime

DB_PATH = os.environ.get("LAB_DB", os.path.join(os.path.dirname(__file__), "lab.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS equipment(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, category TEXT NOT NULL, location TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'available',      -- available | maintenance | retired
  max_hours INTEGER NOT NULL DEFAULT 4,           -- max single booking length
  open_hour INTEGER NOT NULL DEFAULT 8, close_hour INTEGER NOT NULL DEFAULT 22,
  note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS reservations(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  equipment_id INTEGER NOT NULL REFERENCES equipment(id),
  user_name TEXT NOT NULL, purpose TEXT DEFAULT '',
  start_time TEXT NOT NULL, end_time TEXT NOT NULL,   -- 'YYYY-MM-DD HH:MM'
  status TEXT NOT NULL DEFAULT 'booked',              -- booked | in_use | completed | cancelled
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS usage_records(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reservation_id INTEGER NOT NULL REFERENCES reservations(id),
  equipment_id INTEGER NOT NULL, user_name TEXT NOT NULL,
  check_in TEXT, check_out TEXT, condition TEXT DEFAULT 'normal', remark TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS repairs(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  equipment_id INTEGER NOT NULL REFERENCES equipment(id),
  reporter TEXT NOT NULL, description TEXT NOT NULL,
  severity TEXT NOT NULL DEFAULT 'minor',             -- minor | major
  status TEXT NOT NULL DEFAULT 'open',                -- open | in_progress | resolved
  created_at TEXT NOT NULL, resolved_at TEXT);
CREATE TABLE IF NOT EXISTS agent_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, user_input TEXT, trace TEXT, reply TEXT);
"""

SEED = [
 ("PCR Thermal Cycler A","Molecular Biology","Bio Lab 201",4,8,22),
 ("PCR Thermal Cycler B","Molecular Biology","Bio Lab 201",4,8,22),
 ("Confocal Microscope","Imaging","Imaging Center 105",3,9,18),
 ("Fluorescence Microscope","Imaging","Imaging Center 106",4,9,18),
 ("High-Speed Centrifuge","Sample Prep","Bio Lab 203",2,8,22),
 ("HPLC System","Analytical Chemistry","Chem Lab 310",6,8,20),
 ("GPU Workstation (A100)","Computing","CS Lab 402",8,0,24),
]

def now(): return datetime.now().strftime("%Y-%m-%d %H:%M")

def conn():
    c = sqlite3.connect(DB_PATH); c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON"); return c

def init(seed=True):
    c = conn(); c.executescript(SCHEMA)
    if seed and c.execute("SELECT COUNT(*) FROM equipment").fetchone()[0] == 0:
        c.executemany("INSERT INTO equipment(name,category,location,max_hours,open_hour,close_hour) VALUES(?,?,?,?,?,?)", SEED)
        c.execute("UPDATE equipment SET status='maintenance', note='Rotor replacement' WHERE name='HPLC System'")
    c.commit(); c.close()

def q(sql, args=(), one=False):
    c = conn(); r = c.execute(sql, args).fetchall(); c.close()
    r = [dict(x) for x in r]
    return (r[0] if r else None) if one else r

def x(sql, args=()):
    c = conn(); cur = c.execute(sql, args); c.commit(); i = cur.lastrowid; c.close(); return i
