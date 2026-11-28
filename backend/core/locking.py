from sqlalchemy import text

# One short transaction lock shared by ticket issuance and polish removal so
# concurrent attempts are decided by whichever commits first.
PUBLICATION_LOCK = 108812


def publication_lock(conn):
    """Take the publication lock for the current transaction.

    PostgreSQL advisory locks are the real mechanism in production. Other
    dialects (used by tests) rely on the surrounding transaction instead.
    """
    if conn.dialect.name == 'postgresql':
        conn.execute(text('SELECT pg_advisory_xact_lock(:key)'), {'key': PUBLICATION_LOCK})
