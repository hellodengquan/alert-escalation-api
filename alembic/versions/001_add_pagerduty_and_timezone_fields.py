"""add_pagerduty_and_timezone_fields

Revision ID: 001
Revises: 
Create Date: 2026-06-15 12:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '001'
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('escalation_rules') as batch_op:
        batch_op.add_column(sa.Column('notify_pagerduty', sa.Boolean(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('respect_business_hours', sa.Boolean(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('timezone', sa.String(length=50), nullable=True))

    with op.batch_alter_table('notification_logs') as batch_op:
        batch_op.add_column(sa.Column('retry_count', sa.Integer(), nullable=False, server_default='0'))


def downgrade() -> None:
    with op.batch_alter_table('notification_logs') as batch_op:
        batch_op.drop_column('retry_count')

    with op.batch_alter_table('escalation_rules') as batch_op:
        batch_op.drop_column('timezone')
        batch_op.drop_column('respect_business_hours')
        batch_op.drop_column('notify_pagerduty')
