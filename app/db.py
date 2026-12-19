"""SQLite 数据层：建库、连接、通用查询。"""
from __future__ import annotations

import json
import os
import sqlite3
import sys
import threading
from datetime import datetime
from typing import Any, Iterable, Optional

# 资源根（静态文件/图标）：冻结后在 _MEIPASS 里
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RES_DIR = getattr(sys, "_MEIPASS", BASE_DIR)
# 数据根（题库/图片/字体）：冻结后取 exe 所在目录，整个文件夹可随身带
DATA_ROOT = os.environ.get("QUIZ_BASE_DIR") or BASE_DIR
DATA_DIR = os.path.join(DATA_ROOT, "data")
MEDIA_DIR = os.path.join(DATA_DIR, "media")
DB_PATH = os.path.join(DATA_DIR, "quiz.db")

_lock = threading.Lock()
_conn: Optional[sqlite3.Connection] = None

SCHEMA = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS subjects (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  name        TEXT NOT NULL UNIQUE,
  note        TEXT DEFAULT '',
  sort        INTEGER DEFAULT 0,
  created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS papers (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  subject_id   INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
  title        TEXT NOT NULL,
  source_file  TEXT,
  source_type  TEXT,
  total_score  REAL DEFAULT 0,
  score_enabled INTEGER DEFAULT 0,
  score_rules  TEXT DEFAULT '{}',
  meta         TEXT DEFAULT '{}',
  created_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_papers_subject ON papers(subject_id);

CREATE TABLE IF NOT EXISTS questions (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  paper_id    INTEGER NOT NULL REFERENCES papers(id) ON DELETE CASCADE,
  subject_id  INTEGER NOT NULL,
  seq         INTEGER DEFAULT 0,
  qtype       TEXT NOT NULL DEFAULT 'single',
  stem        TEXT NOT NULL DEFAULT '',
  options     TEXT NOT NULL DEFAULT '[]',
  answer      TEXT DEFAULT '',
  answer_norm TEXT DEFAULT '',
  analysis    TEXT DEFAULT '',
  score       REAL DEFAULT 0,
  tags        TEXT DEFAULT '',
  extra       TEXT DEFAULT '',
  material    TEXT DEFAULT '',
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_q_paper ON questions(paper_id);
CREATE INDEX IF NOT EXISTS idx_q_subject ON questions(subject_id);

CREATE TABLE IF NOT EXISTS sessions (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  subject_id  INTEGER,
  paper_id    INTEGER,
  mode        TEXT NOT NULL,
  title       TEXT DEFAULT '',
  config      TEXT DEFAULT '{}',
  qids        TEXT DEFAULT '[]',
  total       INTEGER DEFAULT 0,
  score       REAL DEFAULT 0,
  max_score   REAL DEFAULT 0,
  status      TEXT DEFAULT 'open',
  started_at  TEXT NOT NULL,
  finished_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_subject ON sessions(subject_id);

CREATE TABLE IF NOT EXISTS attempts (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id  INTEGER NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
  question_id INTEGER NOT NULL,
  subject_id  INTEGER,
  user_answer TEXT DEFAULT '',
  correct     INTEGER,
  self_grade  TEXT DEFAULT '',
  spent_ms    INTEGER DEFAULT 0,
  flagged     INTEGER DEFAULT 0,
  answered_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_att_session ON attempts(session_id);
CREATE INDEX IF NOT EXISTS idx_att_question ON attempts(question_id);

CREATE TABLE IF NOT EXISTS favorites (
  question_id INTEGER PRIMARY KEY,
  created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS notes (
  question_id INTEGER PRIMARY KEY,
  body        TEXT DEFAULT '',
  updated_at  TEXT
);

-- AI 服务（OpenAI 兼容协议：DeepSeek/Kimi/通义/OpenAI/本地 ollama 都能填）
CREATE TABLE IF NOT EXISTS ai_providers (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  name        TEXT NOT NULL,
  base_url    TEXT NOT NULL DEFAULT 'https://api.openai.com/v1',
  api_key     TEXT NOT NULL DEFAULT '',
  model       TEXT NOT NULL DEFAULT 'gpt-4o-mini',
  temperature REAL DEFAULT 0.3,
  max_tokens  INTEGER DEFAULT 2048,
  is_default  INTEGER DEFAULT 0,
  created_at  TEXT NOT NULL
);

-- AI 返回过的讲解/批改，按题缓存，省 token
CREATE TABLE IF NOT EXISTS ai_notes (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  question_id INTEGER NOT NULL,
  kind        TEXT NOT NULL DEFAULT 'explain',
  provider    TEXT DEFAULT '',
  content     TEXT DEFAULT '',
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ai_notes_q ON ai_notes(question_id, kind);

-- 科目下的视频收藏（B 站为主，其它站点留 url 直链）
CREATE TABLE IF NOT EXISTS videos (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  subject_id  INTEGER NOT NULL REFERENCES subjects(id) ON DELETE CASCADE,
  title       TEXT NOT NULL DEFAULT '',
  url         TEXT NOT NULL DEFAULT '',
  bvid        TEXT DEFAULT '',
  page        INTEGER DEFAULT 1,
  note        TEXT DEFAULT '',
  local_path  TEXT DEFAULT '',
  sort        INTEGER DEFAULT 0,
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_videos_subject ON videos(subject_id);

-- 简单键值设置（外观、AI 预设、Z-Library 个人域名与 Cookie 等）
CREATE TABLE IF NOT EXISTS settings (
  key         TEXT PRIMARY KEY,
  value       TEXT DEFAULT '',
  updated_at  TEXT
);

-- 本地书库（自己上传的 PDF/EPUB/TXT，或从 Gutenberg 下载的公版书）
CREATE TABLE IF NOT EXISTS books (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  title       TEXT NOT NULL DEFAULT '',
  author      TEXT DEFAULT '',
  format      TEXT DEFAULT 'pdf',
  path        TEXT DEFAULT '',
  size        INTEGER DEFAULT 0,
  source      TEXT DEFAULT 'upload',
  subject_id  INTEGER,
  note        TEXT DEFAULT '',
  read_pos    TEXT DEFAULT '',
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_books_subject ON books(subject_id);

-- ===== AI 学习库（v2）：学习树 / 资料 / 笔记 / 进度 / 文本索引 / AI 缓存 =====
CREATE TABLE IF NOT EXISTS tree_nodes (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  parent_id   INTEGER,
  kind        TEXT NOT NULL DEFAULT 'subject',  -- subject / branch / textbook / chapter
  title       TEXT NOT NULL DEFAULT '',
  sort        INTEGER DEFAULT 0,
  meta        TEXT DEFAULT '{}',                -- 如 {"subject_id":1,"page":12,"index":..}
  created_at  TEXT NOT NULL,
  updated_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_nodes_parent ON tree_nodes(parent_id);

CREATE TABLE IF NOT EXISTS resources (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  node_id     INTEGER NOT NULL,
  kind        TEXT NOT NULL DEFAULT 'link',     -- pdf / file / video / link
  title       TEXT NOT NULL DEFAULT '',
  platform    TEXT DEFAULT '',                  -- bilibili / mooc / local ...
  url         TEXT DEFAULT '',
  local_path  TEXT DEFAULT '',
  meta        TEXT DEFAULT '{}',
  sort        INTEGER DEFAULT 0,
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_resources_node ON resources(node_id);

CREATE TABLE IF NOT EXISTS study_notes (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  node_id     INTEGER NOT NULL,
  resource_id INTEGER,
  time_sec    REAL,
  title       TEXT DEFAULT '',
  content     TEXT DEFAULT '',
  tags        TEXT DEFAULT '',
  created_at  TEXT NOT NULL,
  updated_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_study_notes_node ON study_notes(node_id);

CREATE TABLE IF NOT EXISTS study_progress (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  node_id      INTEGER NOT NULL,
  resource_id  INTEGER NOT NULL,
  position_sec REAL DEFAULT 0,
  duration_sec REAL DEFAULT 0,
  updated_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_progress_res ON study_progress(resource_id);

CREATE TABLE IF NOT EXISTS study_ai_cache (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  node_id     INTEGER NOT NULL,
  kind        TEXT NOT NULL DEFAULT 'summary',
  provider    TEXT DEFAULT '',
  content     TEXT DEFAULT '',
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ai_cache_node ON study_ai_cache(node_id, kind);

CREATE TABLE IF NOT EXISTS text_chunks (
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  node_id     INTEGER NOT NULL,                 -- 归属节点（教材/资料所在节点）
  resource_id INTEGER,
  source_title TEXT DEFAULT '',
  locator     TEXT DEFAULT '',                  -- 如「第 12 页」「第 3 节」
  text        TEXT NOT NULL DEFAULT '',
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_chunks_node ON text_chunks(node_id);
"""


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def get_conn() -> sqlite3.Connection:
    global _conn
    if _conn is None:
        os.makedirs(DATA_DIR, exist_ok=True)
        os.makedirs(MEDIA_DIR, exist_ok=True)
        _conn = sqlite3.connect(DB_PATH, check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(SCHEMA)
        _migrate(_conn)
        _conn.commit()
    return _conn


# 老库就地补列：新增字段一律写在这里，别指望 CREATE TABLE IF NOT EXISTS 会改老表
_MIGRATIONS = [
    ("questions", "answer_src", "TEXT DEFAULT ''"),
    ("questions", "extra", "TEXT DEFAULT ''"),
    ("questions", "material", "TEXT DEFAULT ''"),
    ("papers", "node_id", "INTEGER"),
    ("videos", "node_id", "INTEGER"),
]


def _migrate(conn: sqlite3.Connection) -> None:
    for table, col, decl in _MIGRATIONS:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(%s)" % table)}
        if col not in cols:
            conn.execute("ALTER TABLE %s ADD COLUMN %s %s" % (table, col, decl))


def init() -> None:
    get_conn()


def q(sql: str, args: Iterable[Any] = ()) -> list[sqlite3.Row]:
    with _lock:
        return get_conn().execute(sql, tuple(args)).fetchall()


def q1(sql: str, args: Iterable[Any] = ()) -> Optional[sqlite3.Row]:
    rows = q(sql, args)
    return rows[0] if rows else None


def ex(sql: str, args: Iterable[Any] = ()) -> int:
    with _lock:
        conn = get_conn()
        cur = conn.execute(sql, tuple(args))
        conn.commit()
        return cur.lastrowid or 0


def exmany(sql: str, rows: Iterable[Iterable[Any]]) -> None:
    with _lock:
        conn = get_conn()
        conn.executemany(sql, [tuple(r) for r in rows])
        conn.commit()


def row_to_dict(row: Optional[sqlite3.Row]) -> Optional[dict]:
    return dict(row) if row else None


def rows_to_list(rows: Iterable[sqlite3.Row]) -> list[dict]:
    return [dict(r) for r in rows]


def load_json(s: str, default: Any) -> Any:
    if not s:
        return default
    try:
        return json.loads(s)
    except Exception:
        return default
