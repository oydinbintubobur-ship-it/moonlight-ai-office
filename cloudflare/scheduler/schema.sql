CREATE TABLE IF NOT EXISTS jobs (
  key         TEXT PRIMARY KEY,          -- дубль ҳимояси: бир калит = бир вазифа
  kind        TEXT NOT NULL,             -- tick | recovery | task
  workflow    TEXT NOT NULL,
  run_at      TEXT NOT NULL,             -- ISO UTC
  status      TEXT NOT NULL DEFAULT 'pending',   -- pending | claimed | dispatched | done | failed
  attempts    INTEGER NOT NULL DEFAULT 0,
  lease_until TEXT,
  dispatched_at TEXT,
  run_url     TEXT,
  error       TEXT,
  note        TEXT,
  updated_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS jobs_status_run ON jobs(status, run_at);

CREATE TABLE IF NOT EXISTS cmds (
  id         TEXT PRIMARY KEY,       -- клиент берган ягона ID: такрор юбориш дубль қилмайди
  kind       TEXT NOT NULL,          -- plan_decision (булутда бажарилади) | local (компьютердаги панел олади)
  body       TEXT NOT NULL,          -- шифрланган буйруқ (Worker ўқий олмайди)
  status     TEXT NOT NULL DEFAULT 'new',   -- new | dispatched | pulled | failed
  created_at TEXT NOT NULL,
  note       TEXT
);
CREATE TABLE IF NOT EXISTS auth_fail (
  ip TEXT PRIMARY KEY, n INTEGER NOT NULL DEFAULT 0, until TEXT, updated_at TEXT NOT NULL
);
