"""sin descargas: las trae ms-carga-datos, que lleva su propio registro

Revision ID: b7d3f1a82c46
Revises: a4c6e2f90d18
Create Date: 2026-12-17 09:50:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = 'b7d3f1a82c46'
down_revision: Union[str, Sequence[str], None] = 'a4c6e2f90d18'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_table('ingestion_run')


def downgrade() -> None:
    op.create_table('ingestion_run',
                    sa.Column('id', sa.Integer(), nullable=False),
                    sa.Column('source', sa.String(length=24), nullable=False),
                    sa.Column('task', sa.String(length=60), nullable=False),
                    sa.Column('started_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
                    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
                    sa.Column('status', sa.String(length=10), nullable=False),
                    sa.Column('rows', sa.Integer(), nullable=True),
                    sa.Column('error', sa.Text(), nullable=True),
                    sa.PrimaryKeyConstraint('id'))
    op.create_index(op.f('ix_ingestion_run_source'), 'ingestion_run', ['source'], unique=False)
