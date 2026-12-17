"""lote recibido: los de ms-carga-datos que ya se guardaron

Revision ID: a4c6e2f90d18
Revises: e8b3d05f7c11
Create Date: 2026-12-16 21:50:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'a4c6e2f90d18'
down_revision: Union[str, Sequence[str], None] = 'e8b3d05f7c11'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('lote_recibido',
                    sa.Column('id', sa.Uuid(), nullable=False),
                    sa.Column('tipo', sa.String(length=12), nullable=False),
                    sa.Column('recibido_en', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
                    sa.PrimaryKeyConstraint('id'))


def downgrade() -> None:
    op.drop_table('lote_recibido')
