from contextlib import contextmanager
import json
from time import time

from src.common.db import is_postgres, open_sqlite, open_store_pool
from src.common.errors import Conflict, NotFound


def _v1(query, now):
    query("""CREATE TABLE IF NOT EXISTS dossiers (
        id TEXT PRIMARY KEY, source_key TEXT NOT NULL UNIQUE, version TEXT NOT NULL,
        status TEXT NOT NULL, body TEXT NOT NULL, isolated INTEGER NOT NULL, url TEXT
    )""")
    query("""CREATE TABLE IF NOT EXISTS approvals (
        dossier_id TEXT NOT NULL, version TEXT NOT NULL, actor TEXT NOT NULL,
        decision TEXT NOT NULL, reason TEXT NOT NULL, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        PRIMARY KEY (dossier_id, version)
    )""")
    query("""CREATE TABLE IF NOT EXISTS outbox (
        key TEXT PRIMARY KEY, dossier_id TEXT NOT NULL REFERENCES dossiers(id),
        status TEXT NOT NULL, url TEXT
    )""")
    query("""CREATE TABLE IF NOT EXISTS progress (
        dossier_id TEXT NOT NULL, seq INTEGER NOT NULL, body TEXT NOT NULL,
        PRIMARY KEY (dossier_id, seq)
    )""")


def _v2(query, now):
    """작업 대기열, 발행 재시도, 이벤트 번호, 보관 기한을 계산할 시각을 다뤄요."""
    for table, column in (
        ("dossiers", "attempts INTEGER NOT NULL DEFAULT 0"),
        ("dossiers", "lease_until BIGINT NOT NULL DEFAULT 0"),
        ("dossiers", "created_at BIGINT NOT NULL DEFAULT 0"),
        ("dossiers", "updated_at BIGINT NOT NULL DEFAULT 0"),
        ("dossiers", "event_seq INTEGER NOT NULL DEFAULT 0"),
        ("outbox", "created_at BIGINT NOT NULL DEFAULT 0"),
        ("outbox", "attempts INTEGER NOT NULL DEFAULT 0"),
        ("outbox", "lease_until BIGINT NOT NULL DEFAULT 0"),
        ("outbox", "ambiguous INTEGER NOT NULL DEFAULT 0"),
        ("outbox", "last_error TEXT"),
        ("outbox", "reconciled_by TEXT"),
    ):
        query(f"ALTER TABLE {table} ADD COLUMN {column}")
    query("UPDATE dossiers SET created_at = ?, updated_at = ?", (now, now))
    query("UPDATE outbox SET created_at = ?", (now,))
    query("UPDATE dossiers SET event_seq = (SELECT COALESCE(MAX(seq), 0) FROM progress WHERE progress.dossier_id = dossiers.id)")
    # 예전 코드가 'sending' 상태로 남긴 항목은 Notion에 도착했을 수 있어요. 다시 보내기 전에 먼저 조회해요.
    query("UPDATE outbox SET ambiguous = 1 WHERE status = 'sending'")
    query("CREATE INDEX IF NOT EXISTS dossiers_queue ON dossiers (status, lease_until, created_at)")
    query("CREATE INDEX IF NOT EXISTS outbox_queue ON outbox (status, lease_until, created_at)")


# 새 단계를 뒤에 추가해요. 이미 배포한 단계는 수정하지 않아요.
MIGRATIONS = (_v1, _v2)
# 열 이름을 반환할 카드의 키로 바꿔요. 그래프에서 "attempts"는 토론 횟수이므로 작업 시도 횟수에는 다른 이름을 써요.
PUBLIC = {"id": "id", "version": "version", "status": "status", "url": "url", "isolated": "isolated",
          "attempts": "screening_attempts", "created_at": "created_at", "updated_at": "updated_at"}
RESTARTABLE = ("screening_failed", "deleted")
RETAINED = ("screening", "queued", "deleted")


class Store:
    """SQL에서 ?는 값을 넣을 자리로만 쓰고, 문자 그대로의 ?나 %는 넣지 않아요. 그래서 한 가지 변환 방식으로 PostgreSQL도 지원해요."""

    def __init__(self, location: str, pool_size: int = 10, clock=time):
        self.location = location
        self.clock = clock
        self.postgres = is_postgres(location)
        self.pool = None
        if self.postgres:
            self.pool = open_store_pool(location, pool_size)
        else:
            connection = open_sqlite(location)
            connection.execute("PRAGMA journal_mode = WAL")
            connection.close()
        self.migrate()

    def close(self):
        if self.pool:
            self.pool.close()

    @contextmanager
    def transaction(self, write=False):
        if self.postgres:
            with self.pool.connection() as connection:
                yield lambda sql, args=(): connection.execute(sql.replace("?", "%s"), args)
            return
        connection = open_sqlite(self.location)
        try:
            with connection:
                connection.execute("PRAGMA foreign_keys = ON")
                if write:
                    # 읽고 갱신하는 과정에 다른 작업이 끼어들지 못하도록 쓰기 잠금을 먼저 잡아요.
                    connection.execute("BEGIN IMMEDIATE")
                yield connection.execute
        finally:
            connection.close()

    def migrate(self):
        with self.transaction(write=True) as query:
            if self.postgres:
                query("SELECT pg_advisory_xact_lock(4801)")
            query("CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL)")
            row = query("SELECT MAX(version) AS version FROM schema_version").fetchone()
            current = row["version"] or 0
            for number, step in enumerate(MIGRATIONS, 1):
                if number > current:
                    step(query, int(self.clock()))
                    query("INSERT INTO schema_version (version) VALUES (?)", (number,))

    def ping(self):
        with self.transaction() as query:
            query("SELECT 1").fetchone()

    def exists(self, thread_id):
        with self.transaction() as query:
            return query("SELECT 1 FROM dossiers WHERE id = ?", (thread_id,)).fetchone() is not None

    def reserve(self, thread_id, source_key, body, isolated):
        """새 심사를 대기열에 넣어요. 같은 키의 카드가 실패했거나 삭제됐다면 다시 대기열에 넣어요."""
        now = int(self.clock())
        with self.transaction(write=True) as query:
            result = query(
                "INSERT INTO dossiers (id, source_key, version, status, body, isolated, url, attempts,"
                " lease_until, created_at, updated_at, event_seq)"
                " VALUES (?, ?, '1', 'screening', ?, ?, NULL, 0, 0, ?, ?, 0) ON CONFLICT DO NOTHING",
                (thread_id, source_key, json.dumps(body), int(isolated), now, now),
            )
            if result.rowcount:
                return True
            return bool(query(
                "UPDATE dossiers SET status = 'screening', body = ?, attempts = 0, lease_until = 0, url = NULL,"
                " updated_at = ?, version = CASE WHEN status = 'deleted'"
                " THEN CAST(CAST(version AS INTEGER) + 1 AS TEXT) ELSE version END"
                " WHERE id = ? AND status IN ('screening_failed', 'deleted')",
                (json.dumps(body), now, thread_id),
            ).rowcount)

    def claim_screening(self, now, lease):
        with self.transaction(write=True) as query:
            row = query(
                "SELECT id FROM dossiers WHERE status = 'screening' AND lease_until <= ?"
                " ORDER BY created_at, id LIMIT 1", (now,),
            ).fetchone()
            if row is None:
                return None
            claimed = query(
                "UPDATE dossiers SET attempts = attempts + 1, lease_until = ?"
                " WHERE id = ? AND status = 'screening' AND lease_until <= ?"
                " RETURNING id, body, attempts, isolated",
                (now + lease, row["id"], now),
            ).fetchone()
            return {**dict(claimed), "body": json.loads(claimed["body"])} if claimed else None

    def release_screening(self, thread_id, retry_at):
        with self.transaction(write=True) as query:
            query("UPDATE dossiers SET lease_until = ? WHERE id = ? AND status = 'screening'", (retry_at, thread_id))

    def write(self, thread_id, status, body, *, retry_at=0, attempt=None):
        with self.transaction(write=True) as query:
            condition = " AND status = 'screening' AND attempts = ?" if attempt is not None else ""
            params = (status, json.dumps(body), retry_at, int(self.clock()), thread_id)
            return bool(query(
                "UPDATE dossiers SET status = ?, body = ?, lease_until = ?, updated_at = ?"
                " WHERE id = ? AND status <> 'deleted'" + condition,
                (*params, attempt) if attempt is not None else params,
            ).rowcount)

    def read(self, thread_id=None):
        with self.transaction() as query:
            if thread_id is None:
                rows = query("SELECT * FROM dossiers ORDER BY created_at DESC, id").fetchall()
                return [self.public(row) for row in rows]
            row = query("SELECT * FROM dossiers WHERE id = ?", (thread_id,)).fetchone()
            if row is None:
                raise NotFound("Review not found")
            result = self.public(row)
            approvals = [dict(item) for item in query(
                "SELECT version, actor, decision, reason, created_at FROM approvals WHERE dossier_id = ?"
                " ORDER BY CAST(version AS INTEGER)", (thread_id,),
            ).fetchall()]
            result["approvals"] = approvals
            current = [item for item in approvals if item["version"] == row["version"]]
            if current:
                result["approval"] = current[0]
            publication = query(
                "SELECT status, attempts, last_error, reconciled_by FROM outbox WHERE dossier_id = ?"
                " ORDER BY created_at DESC LIMIT 1", (thread_id,),
            ).fetchone()
            if publication:
                result["publication"] = dict(publication)
            return result

    @staticmethod
    def public(row):
        return {**json.loads(row["body"]), **{name: row[column] for column, name in PUBLIC.items()}}

    def event(self, thread_id, node):
        with self.transaction(write=True) as query:
            row = query(
                "UPDATE dossiers SET event_seq = event_seq + 1 WHERE id = ? AND status <> 'deleted' RETURNING event_seq",
                (thread_id,),
            ).fetchone()
            if row:
                query("INSERT INTO progress (dossier_id, seq, body) VALUES (?, ?, ?)",
                      (thread_id, row["event_seq"], json.dumps({"step": node})))

    def events(self, thread_id, after):
        with self.transaction() as query:
            rows = query(
                "SELECT seq, body FROM progress WHERE dossier_id = ? AND seq > ? ORDER BY seq",
                (thread_id, after),
            ).fetchall()
            return [(row["seq"], json.loads(row["body"])) for row in rows]

    def decide(self, thread_id, version, actor, approve, reason):
        decision = "approved" if approve else "rejected"
        now = int(self.clock())
        with self.transaction(write=True) as query:
            changed = query(
                "UPDATE dossiers SET status = ?, updated_at = ?"
                " WHERE id = ? AND version = ? AND status = 'pending_approval' AND isolated = 0",
                ("queued" if approve else "rejected", now, thread_id, version),
            )
            if not changed.rowcount:
                row = query("SELECT version, isolated FROM dossiers WHERE id = ?", (thread_id,)).fetchone()
                if row is None:
                    raise NotFound("Review not found")
                previous = query(
                    "SELECT actor, decision, reason FROM approvals WHERE dossier_id = ? AND version = ?",
                    (thread_id, version),
                ).fetchone()
                if row["version"] == version and not row["isolated"] and previous and dict(previous) == {
                    "actor": actor, "decision": decision, "reason": reason,
                }:
                    return
                raise Conflict("Card version or approval state changed")
            query("INSERT INTO approvals (dossier_id, version, actor, decision, reason) VALUES (?, ?, ?, ?, ?)",
                  (thread_id, version, actor, decision, reason))
            if approve:
                query(
                    "INSERT INTO outbox (key, dossier_id, status, url, created_at, attempts, lease_until, ambiguous)"
                    " VALUES (?, ?, 'queued', NULL, ?, 0, 0, 0)",
                    (f"{thread_id}-{version}", thread_id, now),
                )

    def reopen(self, thread_id, version):
        with self.transaction(write=True) as query:
            changed = query(
                "UPDATE dossiers SET status = 'pending_approval', updated_at = ?,"
                " version = CAST(CAST(version AS INTEGER) + 1 AS TEXT)"
                " WHERE id = ? AND version = ? AND status = 'rejected' AND isolated = 0",
                (int(self.clock()), thread_id, version),
            )
            if changed.rowcount:
                return
            if query("SELECT 1 FROM dossiers WHERE id = ?", (thread_id,)).fetchone() is None:
                raise NotFound("Review not found")
            raise Conflict("Only the current version of a rejected card can be reopened")

    def claim_publication(self, now, lease):
        """오래된 항목부터 처리해요. 'sending' 상태에서 작업 기한이 지난 항목은 멈춘 워커가 남긴 것이므로 발행 여부를 알 수 없다고 표시해요."""
        with self.transaction(write=True) as query:
            row = query(
                "SELECT key, status FROM outbox WHERE status IN ('queued', 'sending') AND lease_until <= ?"
                " ORDER BY created_at, key LIMIT 1", (now,),
            ).fetchone()
            if row is None:
                return None
            claimed = query(
                "UPDATE outbox SET status = 'sending', attempts = attempts + 1, lease_until = ?,"
                " ambiguous = CASE WHEN status = 'sending' THEN 1 ELSE ambiguous END"
                " WHERE key = ? AND status = ? AND lease_until <= ?"
                " RETURNING key, dossier_id, attempts, ambiguous",
                (now + lease, row["key"], row["status"], now),
            ).fetchone()
            return dict(claimed) if claimed else None

    def retry_publication(self, key, retry_at, error, ambiguous):
        with self.transaction(write=True) as query:
            query(
                "UPDATE outbox SET status = 'queued', lease_until = ?, last_error = ?,"
                " ambiguous = CASE WHEN ? = 1 THEN 1 ELSE ambiguous END WHERE key = ? AND status = 'sending'",
                (retry_at, error[:300], int(ambiguous), key),
            )

    def finish(self, key, thread_id, status, url=None, error=None, actor=None):
        with self.transaction(write=True) as query:
            changed = query(
                "UPDATE outbox SET status = ?, url = ?, lease_until = 0,"
                " last_error = COALESCE(?, last_error), reconciled_by = COALESCE(?, reconciled_by)"
                " WHERE key = ? AND status IN ('sending', 'check_required')",
                (status, url, error and error[:300], actor, key),
            )
            if changed.rowcount:
                query("UPDATE dossiers SET status = ?, url = ?, updated_at = ? WHERE id = ? AND status <> 'deleted'",
                      (status, url, int(self.clock()), thread_id))

    def pending_resolution(self, thread_id):
        with self.transaction() as query:
            row = query(
                "SELECT key, dossier_id, status, attempts, ambiguous FROM outbox"
                " WHERE dossier_id = ? AND status IN ('sending', 'check_required')", (thread_id,),
            ).fetchone()
            if not row:
                raise Conflict("No ambiguous publication to reconcile")
            return dict(row)

    def erase(self, thread_id):
        """지원자 정보와 진행 기록을 지워요. 승인·반려 결정은 감사 기록으로 남겨요."""
        with self.transaction(write=True) as query:
            row = query("SELECT body FROM dossiers WHERE id = ?", (thread_id,)).fetchone()
            if row is None:
                raise NotFound("Review not found")
            body = json.loads(row["body"])
            kept = {key: body[key] for key in ("role", "rubric", "parent") if key in body}
            query("UPDATE dossiers SET status = 'deleted', body = ?, lease_until = 0, updated_at = ? WHERE id = ?",
                  (json.dumps(kept), int(self.clock()), thread_id))
            query("DELETE FROM progress WHERE dossier_id = ?", (thread_id,))
            query("DELETE FROM outbox WHERE dossier_id = ? AND status = 'queued'", (thread_id,))

    def expired(self, before):
        with self.transaction() as query:
            rows = query(
                "SELECT id FROM dossiers WHERE updated_at < ? AND status NOT IN (?, ?, ?) ORDER BY updated_at",
                (before, *RETAINED),
            ).fetchall()
            return [row["id"] for row in rows]
