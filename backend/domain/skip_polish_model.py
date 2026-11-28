from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, JSON, String, Table

from core.db import metadata


# 省去抛光的试算凭证。试算时锁定工序修订号与工序快照，确认必须在同一修订号上完成，
# 这样即使工序先增后改回原样，旧试算也无法被再次采用。
skip_polish_trials = Table('skip_polish_trials', metadata,
    Column('code', String(64), primary_key=True),
    Column('piece', String(64), ForeignKey('pieces.code'), nullable=False),
    Column('backlog', Integer, nullable=False),
    Column('revision', Integer, nullable=False),
    Column('signature', String(64), nullable=False),
    Column('state', String(32), nullable=False),
    Column('token', String(64), nullable=False, unique=True),
    Column('keep_upper_days', Integer, nullable=True),
    Column('skip_upper_days', Integer, nullable=True),
    Column('earlier_days', Integer, nullable=True),
    Column('comparison', JSON, nullable=True),
    Column('estimate', String(64), ForeignKey('lead_windows.code'), nullable=True, unique=True),
    Column('detail', String(160), nullable=True),
    Column('confirmed_at', DateTime(timezone=True), nullable=True),
    CheckConstraint('backlog between 0 and 24'),
    CheckConstraint('revision >= 0'),
    CheckConstraint("state in ('试算中','待确认','已拒绝','已确认')"),
    CheckConstraint('keep_upper_days IS NULL OR keep_upper_days >= 1'),
    CheckConstraint('skip_upper_days IS NULL OR skip_upper_days >= 1'),
)
