"""sin apuestas: son de ms-apuestas, con su propia base; y fuera las tablas de las capturas y los agentes

Revision ID: e8b3d05f7c11
Revises: d7a1c94e2b60
Create Date: 2026-12-16 21:20:00

"""
from typing import Sequence, Union

from alembic import op

revision: str = 'e8b3d05f7c11'
down_revision: Union[str, Sequence[str], None] = 'd7a1c94e2b60'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# En este orden: cada una antes que la tabla a la que apunta
TABLAS = ('review_vote', 'pick_review', 'ai_note', 'odds_capture', 'user_bet_leg', 'user_bet', 'pick', 'app_user')


def upgrade() -> None:
    for tabla in TABLAS:
        op.drop_table(tabla)


def downgrade() -> None:
    raise NotImplementedError("Los datos borrados no vuelven: restaura una copia de nucleo_db anterior.")
