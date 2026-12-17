"""partido fusionado: a qué partido se unió cada repetido

Revision ID: d7a1c94e2b60
Revises: c3d8f1a2b7e4
Create Date: 2026-12-16 20:50:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'd7a1c94e2b60'
down_revision: Union[str, Sequence[str], None] = 'c3d8f1a2b7e4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table('partido_fusionado',
                    sa.Column('viejo_id', sa.Integer(), autoincrement=False, nullable=False),
                    sa.Column('nuevo_id', sa.Integer(), nullable=False),
                    sa.PrimaryKeyConstraint('viejo_id'))
    op.create_index(op.f('ix_partido_fusionado_nuevo_id'), 'partido_fusionado', ['nuevo_id'])


def downgrade() -> None:
    op.drop_table('partido_fusionado')
