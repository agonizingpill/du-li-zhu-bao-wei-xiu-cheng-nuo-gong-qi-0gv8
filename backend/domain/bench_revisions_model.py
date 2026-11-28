from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, Table

from core.db import metadata


# 每件饰件的工序修订号只增不减。工序内容改回原样时，修订号仍然变化，
# 让已经提交的试算无法被再次采用。
bench_revisions = Table('bench_revisions', metadata,
    Column('piece', String(64), ForeignKey('pieces.code'), primary_key=True),
    Column('revision', Integer, nullable=False),
    Column('updated_at', DateTime(timezone=True), nullable=True),
    CheckConstraint('revision >= 0'),
)
