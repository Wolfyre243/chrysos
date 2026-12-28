"""empty first revision

Revision ID: a9ca730f76f6
Revises:
Create Date: 2026-12-28 19:23:31.026678
"""

from collections.abc import Sequence

revision: str = "a9ca730f76f6"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
  pass


def downgrade() -> None:
  pass
