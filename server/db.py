import json
import sqlite3

from .intent import infer_tags, split_intro
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DB_PATH = DATA_DIR / "pingo.db"

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  email TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL DEFAULT '',
  school TEXT NOT NULL DEFAULT '',
  grade TEXT NOT NULL DEFAULT '',
  city TEXT NOT NULL DEFAULT '',
  major TEXT NOT NULL DEFAULT '',
  role TEXT NOT NULL DEFAULT '',
  skills TEXT NOT NULL DEFAULT '',
  wants TEXT NOT NULL DEFAULT '',
  tags TEXT NOT NULL DEFAULT '[]',
  learn_tags TEXT NOT NULL DEFAULT '[]',
  target_mode TEXT NOT NULL DEFAULT 'topics',
  intro TEXT NOT NULL DEFAULT '',
  experience TEXT NOT NULL DEFAULT '',
  looking_for TEXT NOT NULL DEFAULT '',
  prefer_same_city INTEGER NOT NULL DEFAULT 1,
  xhs TEXT NOT NULL DEFAULT '',
  letter TEXT NOT NULL DEFAULT 'P',
  tone TEXT NOT NULL DEFAULT 'blue',
  referral_code TEXT NOT NULL UNIQUE,
  invited_by_user_id INTEGER,
  is_seed INTEGER NOT NULL DEFAULT 0,
  is_pro INTEGER NOT NULL DEFAULT 0,
  pro_purchased_at TEXT,
  boost_until REAL NOT NULL DEFAULT 0,
  boost_period TEXT NOT NULL DEFAULT '',
  consent_version TEXT NOT NULL DEFAULT '',
  consented_at TEXT,
  content_confirmed_at TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  FOREIGN KEY (invited_by_user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL,
  expires_at REAL NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS login_codes (
  email TEXT PRIMARY KEY,
  code TEXT NOT NULL,
  expires_at REAL NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0,
  invite_code TEXT NOT NULL DEFAULT '',
  accept_terms INTEGER NOT NULL DEFAULT 0,
  sent_at REAL NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS matches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL,
  rank INTEGER NOT NULL,
  candidate_id INTEGER NOT NULL,
  score INTEGER NOT NULL,
  reason TEXT NOT NULL,
  can_share TEXT NOT NULL,
  wants TEXT NOT NULL,
  shared_tags TEXT NOT NULL DEFAULT '[]',
  period TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (user_id, rank),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (candidate_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS contacts (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  from_user_id INTEGER NOT NULL,
  to_user_id INTEGER NOT NULL,
  body TEXT NOT NULL,
  sent INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE (from_user_id, to_user_id),
  FOREIGN KEY (from_user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (to_user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS preferences (
  user_id INTEGER PRIMARY KEY,
  candidate_id INTEGER NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (candidate_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS member_views (
  user_id INTEGER NOT NULL,
  candidate_id INTEGER NOT NULL,
  period TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY (user_id, candidate_id, period),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (candidate_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reporter_user_id INTEGER NOT NULL,
  target_user_id INTEGER,
  reason TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'open',
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  FOREIGN KEY (reporter_user_id) REFERENCES users(id) ON DELETE CASCADE,
  FOREIGN KEY (target_user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS pinpin_payment_requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL UNIQUE,
  order_code TEXT NOT NULL UNIQUE,
  payer_nickname TEXT NOT NULL DEFAULT '',
  amount_cents INTEGER NOT NULL DEFAULT 1000,
  status TEXT NOT NULL DEFAULT 'pending',
  reviewed_by TEXT NOT NULL DEFAULT '',
  reviewed_at TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS import_batches (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_name TEXT NOT NULL,
  source_format TEXT NOT NULL,
  imported_count INTEGER NOT NULL DEFAULT 0,
  skipped_count INTEGER NOT NULL DEFAULT 0,
  imported_by TEXT NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_matches_user ON matches(user_id, rank);
CREATE INDEX IF NOT EXISTS idx_users_seed ON users(is_seed);
CREATE INDEX IF NOT EXISTS idx_views_user_period ON member_views(user_id, period);
CREATE INDEX IF NOT EXISTS idx_pinpin_payment_requests_status ON pinpin_payment_requests(status, created_at);
CREATE INDEX IF NOT EXISTS idx_import_batches_created ON import_batches(created_at);

CREATE TABLE IF NOT EXISTS match_slots (
  period TEXT PRIMARY KEY,
  participant_count INTEGER NOT NULL DEFAULT 0,
  ran_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS jobs (
  id TEXT PRIMARY KEY,
  source TEXT NOT NULL,
  company TEXT NOT NULL,
  title TEXT NOT NULL,
  location TEXT NOT NULL,
  category TEXT NOT NULL,
  remote INTEGER NOT NULL DEFAULT 0,
  url TEXT NOT NULL,
  description TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  checked_at TEXT NOT NULL,
  active INTEGER NOT NULL DEFAULT 1
);
CREATE TABLE IF NOT EXISTS job_portal_listings (
  portal TEXT NOT NULL,
  job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
  PRIMARY KEY(portal,job_id)
);
CREATE INDEX IF NOT EXISTS idx_portal_job ON job_portal_listings(job_id);
CREATE TABLE IF NOT EXISTS talk_topics (
  user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  topic TEXT NOT NULL,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS talk_questions (
  id INTEGER PRIMARY KEY,
  owner_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  question TEXT NOT NULL,
  job_id TEXT REFERENCES jobs(id) ON DELETE SET NULL,
  share_key TEXT UNIQUE,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS exchanges (
  id INTEGER PRIMARY KEY,
  sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  recipient_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  question TEXT NOT NULL,
  job_id TEXT REFERENCES jobs(id) ON DELETE SET NULL,
  question_id INTEGER REFERENCES talk_questions(id) ON DELETE SET NULL,
  status TEXT NOT NULL DEFAULT 'pending',
  answer TEXT NOT NULL DEFAULT '',
  mail_state TEXT NOT NULL DEFAULT 'sending',
  mail_attempt REAL NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  legacy_id INTEGER UNIQUE,
  CHECK(sender_id != recipient_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_exchange_pending ON exchanges(sender_id,recipient_id) WHERE status='pending';
CREATE UNIQUE INDEX IF NOT EXISTS idx_question_answer ON exchanges(question_id,recipient_id) WHERE question_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_exchange_recipient ON exchanges(recipient_id, id);
CREATE INDEX IF NOT EXISTS idx_exchange_sender ON exchanges(sender_id, id);
CREATE TABLE IF NOT EXISTS job_partner_intents (
  job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  purpose TEXT NOT NULL CHECK(purpose IN ('consult','prepare')),
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(job_id,purpose,user_id)
);
CREATE TABLE IF NOT EXISTS exchange_messages (
  id INTEGER PRIMARY KEY,
  exchange_id INTEGER NOT NULL REFERENCES exchanges(id) ON DELETE CASCADE,
  sender_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind TEXT NOT NULL DEFAULT 'text',
  body TEXT NOT NULL,
  client_id TEXT,
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(exchange_id,sender_id,client_id)
);
CREATE INDEX IF NOT EXISTS idx_exchange_messages ON exchange_messages(exchange_id,id);
CREATE TABLE IF NOT EXISTS exchange_reads (
  exchange_id INTEGER NOT NULL REFERENCES exchanges(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  last_read_id INTEGER NOT NULL,
  PRIMARY KEY(exchange_id,user_id)
);
CREATE TABLE IF NOT EXISTS exchange_notes (
  exchange_id INTEGER NOT NULL REFERENCES exchanges(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  next_step TEXT NOT NULL DEFAULT '',
  completed INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(exchange_id,user_id)
);
CREATE TABLE IF NOT EXISTS job_actions (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
  saved INTEGER NOT NULL DEFAULT 0,
  stage TEXT NOT NULL DEFAULT 'none',
  updated_at TEXT NOT NULL DEFAULT (datetime('now')),
  PRIMARY KEY(user_id, job_id)
);
CREATE TABLE IF NOT EXISTS job_sync_runs (
  source TEXT PRIMARY KEY,
  checked_at TEXT NOT NULL,
  count INTEGER NOT NULL DEFAULT 0,
  error TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_jobs_active ON jobs(active, updated_at);

CREATE TABLE IF NOT EXISTS person_relationships (
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  target_kind TEXT NOT NULL CHECK(target_kind IN ('member','archive')),
  target_id INTEGER NOT NULL,
  interested INTEGER NOT NULL DEFAULT 0,
  recommended_at TEXT,
  recommendation_period TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(user_id,target_kind,target_id)
);
CREATE TABLE IF NOT EXISTS person_contact_requests (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  card_id INTEGER NOT NULL,
  message TEXT NOT NULL DEFAULT '',
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','provided','unavailable','cancelled')),
  channel TEXT NOT NULL DEFAULT '',
  contact TEXT NOT NULL DEFAULT '',
  reply TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE(user_id,card_id)
);
CREATE INDEX IF NOT EXISTS idx_contact_requests_status ON person_contact_requests(status,id);
CREATE TABLE IF NOT EXISTS hidden_archive_cards (
  card_id INTEGER PRIMARY KEY
);
CREATE TABLE IF NOT EXISTS archive_flags (
  card_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  reason TEXT NOT NULL,
  note TEXT NOT NULL DEFAULT '',
  PRIMARY KEY(card_id,user_id)
);
CREATE TABLE IF NOT EXISTS job_experiences (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  company TEXT NOT NULL,
  category TEXT NOT NULL,
  role_title TEXT NOT NULL,
  year INTEGER NOT NULL,
  body TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','published','rejected')),
  reviewed_by TEXT NOT NULL DEFAULT '',
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_experiences_scope ON job_experiences(company,category,status);
CREATE TABLE IF NOT EXISTS job_experience_reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  experience_id INTEGER NOT NULL REFERENCES job_experiences(id) ON DELETE CASCADE,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  reason TEXT NOT NULL,
  resolved INTEGER NOT NULL DEFAULT 0,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  UNIQUE(experience_id,user_id)
);
"""

MIGRATIONS = {
    "job_experiences": {"kind": "TEXT NOT NULL DEFAULT 'work'", "job_id": "TEXT NOT NULL DEFAULT ''"},
    "job_experience_reports": {"resolved": "INTEGER NOT NULL DEFAULT 0"},
    "jobs": {"kind": "TEXT NOT NULL DEFAULT 'intern'", "region": "TEXT NOT NULL DEFAULT 'other'"},
    "job_sync_runs": {"complete": "INTEGER NOT NULL DEFAULT 1", "reported_total": "INTEGER",
                      "pages": "INTEGER NOT NULL DEFAULT 0", "listed_count": "INTEGER NOT NULL DEFAULT 0"},
    "users": {
        "ask_scope": "TEXT NOT NULL DEFAULT 'matches'",
        "major": "TEXT NOT NULL DEFAULT ''",
        "learn_tags": "TEXT NOT NULL DEFAULT '[]'",
        "target_mode": "TEXT NOT NULL DEFAULT 'topics'",
        "experience": "TEXT NOT NULL DEFAULT ''",
        "looking_for": "TEXT NOT NULL DEFAULT ''",
        "prefer_same_city": "INTEGER NOT NULL DEFAULT 1",
        "xhs": "TEXT NOT NULL DEFAULT ''",
        "is_pro": "INTEGER NOT NULL DEFAULT 0",
        "pro_purchased_at": "TEXT",
        "boost_until": "REAL NOT NULL DEFAULT 0",
        "boost_period": "TEXT NOT NULL DEFAULT ''",
        "consent_version": "TEXT NOT NULL DEFAULT ''",
        "consented_at": "TEXT",
        "content_confirmed_at": "TEXT",
        "updated_at": "TEXT NOT NULL DEFAULT ''",
        "pool_status": "TEXT NOT NULL DEFAULT 'active'",
        "rounds_used": "INTEGER NOT NULL DEFAULT 0",
        "cycle_ended_on": "TEXT NOT NULL DEFAULT ''",
        "verify_token": "TEXT NOT NULL DEFAULT ''",
        "reminder_count": "INTEGER NOT NULL DEFAULT 0",
        "last_round_period": "TEXT NOT NULL DEFAULT ''",
    },
    "exchanges": {"purpose": "TEXT NOT NULL DEFAULT 'consult'", "allow_email": "INTEGER NOT NULL DEFAULT 1"},
    "matches": {"period": "TEXT NOT NULL DEFAULT ''"},
    "sessions": {"expires_at": "REAL NOT NULL DEFAULT 0"},
    "login_codes": {
        "attempts": "INTEGER NOT NULL DEFAULT 0",
        "invite_code": "TEXT NOT NULL DEFAULT ''",
        "accept_terms": "INTEGER NOT NULL DEFAULT 0",
        "sent_at": "REAL NOT NULL DEFAULT 0",
    },
}


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    return conn


def _add_missing_columns(conn: sqlite3.Connection) -> None:
    for table, columns in MIGRATIONS.items():
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        for name, declaration in columns.items():
            if name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {declaration}")


def init_db() -> None:
    with connect() as conn:
        legacy_jobs = not conn.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='job_portal_listings'").fetchone()
        conn.executescript(SCHEMA)
        _add_missing_columns(conn)
        conn.execute("""INSERT OR IGNORE INTO person_relationships
            (user_id,target_kind,target_id,recommended_at,recommendation_period)
            SELECT user_id,'member',candidate_id,CURRENT_TIMESTAMP,period FROM matches""")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_interview_job ON job_experiences(job_id,kind,status)")
        if legacy_jobs:
            # Older releases only imported internships from the campus portal.
            conn.execute("INSERT OR IGNORE INTO job_portal_listings SELECT 'campus',id FROM jobs WHERE source='bytedance' AND active=1")
            conn.execute("UPDATE jobs SET region='china' WHERE location LIKE '中国大陆%'")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_public ON jobs(source,active,region,kind,updated_at,id)")
        conn.execute("""INSERT OR IGNORE INTO exchanges
            (legacy_id,sender_id,recipient_id,question,status,mail_state,created_at,updated_at)
            SELECT id,from_user_id,to_user_id,body,'historical',
                   CASE WHEN sent=1 THEN 'sent' ELSE 'failed' END,created_at,created_at
            FROM contacts WHERE from_user_id<>to_user_id""")
        # Old onboarding duplicated one sentence. Keep the original intro for the owner to edit.
        legacy = conn.execute("""SELECT id,intro,role,tags FROM users WHERE intro!=''
            AND experience=intro AND looking_for=intro""").fetchall()
        for row in legacy:
            offer, ask = split_intro(row["intro"])
            tags = infer_tags(offer)
            role = row["role"]
            try:
                old_tags = json.loads(row["tags"] or "[]")
            except (TypeError, ValueError):
                old_tags = []
            if isinstance(old_tags, list) and old_tags and role == old_tags[0]:
                role = ""
            conn.execute("""UPDATE users SET experience=?,skills=?,looking_for=?,wants=?,role=?,tags=?,learn_tags=?
                WHERE id=?""", (offer, offer, ask, ask, role, json.dumps(tags), json.dumps(infer_tags(ask)), row["id"]))
