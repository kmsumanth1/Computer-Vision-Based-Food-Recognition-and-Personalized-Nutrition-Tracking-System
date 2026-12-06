import os
from sqlalchemy import MetaData, Table, create_engine

from app.core.config import get_settings

local = create_engine(get_settings().database_url)
remote = create_engine(os.environ["REMOTE_DATABASE_URL"], pool_pre_ping=True)

print("local host :", local.url.host)
print("remote host:", remote.url.host)
assert local.url.host in ("127.0.0.1", "localhost"), "Local URL is not local, stopping."
assert "tidbcloud" in remote.url.host, "Remote URL is not TiDB, stopping."

meta = MetaData()
table = Table("nutrition_chunks", meta, autoload_with=local)
meta.create_all(remote, tables=[table])

with local.connect() as src:
    rows = [dict(r._mapping) for r in src.execute(table.select())]
print("rows to copy:", len(rows))

with remote.begin() as dst:
    dst.execute(table.delete())
    for i in range(0, len(rows), 50):
        dst.execute(table.insert(), rows[i:i + 50])

print("done")