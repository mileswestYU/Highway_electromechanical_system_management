"""Import a SQLite snapshot into empty project tables, or verify a previous import."""
import argparse
import sqlite3
from datetime import date, datetime
from pathlib import Path

import psycopg
from psycopg import sql

TABLES = ("EquipmentInfo", "MaintainInfo")


def normalize(row):
    values = dict(row)
    if "commissioned_on" in values:
        raw = values["commissioned_on"]
        values["commissioned_on"] = date.fromisoformat(raw) if raw else None
    else:
        values["maintained_at"] = datetime.strptime(values["maintained_at"], "%Y-%m-%d %H:%M:%S")
    return tuple(values.values())


def migrate(path, verify):
    source = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
    source.row_factory = sqlite3.Row
    try:
        source.execute("BEGIN")
        if source.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Orphaned SQLite records")
        with psycopg.connect() as db:
            db.execute('LOCK TABLE "EquipmentInfo", "MaintainInfo" IN SHARE ROW EXCLUSIVE MODE')
            for table in TABLES:
                target = sql.Identifier(table)
                columns = [r[1] for r in source.execute(f'PRAGMA table_info("{table}")')]
                fields = sql.SQL(", ").join(map(sql.Identifier, columns))
                rows = [normalize(r) for r in source.execute(f'SELECT * FROM "{table}" ORDER BY id')]
                if not verify:
                    if db.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(target)).fetchone():
                        raise ValueError(f"{table} contains data, import cancelled")
                    with db.cursor().copy(sql.SQL("COPY {} ({}) FROM STDIN").format(target, fields)) as stream:
                        for row in rows:
                            stream.write_row(row)
                result = db.execute(sql.SQL("SELECT {} FROM {} ORDER BY id").format(fields, target))
                if rows != result.fetchall():
                    raise ValueError(f"Mismatch in {table}")
                print(f"{table}: {len(rows)} rows, {len(columns)} columns verified")
                if not verify:
                    seq = source.execute("SELECT seq FROM sqlite_sequence WHERE name=?", (table,)).fetchone()
                    last = max(seq[0] if seq else 0, rows[-1][0] if rows else 0)
                    # RESTART is transactional and keeps deleted SQLite IDs reserved.
                    db.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN id RESTART WITH {}").format(
                        target, sql.Literal(last + 1)))
    finally:
        source.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    migrate(args.snapshot, args.verify)
