"""add_tenant_and_auto_resolve_fields

Revision ID: 003
Revises: 002
Create Date: 2026-06-15 14:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = '003'
down_revision = '002'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'tenants',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('slug', sa.String(length=50), nullable=False),
        sa.Column('description', sa.Text(), nullable=True),
        sa.Column('settings', sa.Text(), nullable=True),
        sa.Column('is_active', sa.Boolean(), nullable=False, server_default='1'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_tenants_id'), 'tenants', ['id'], unique=False)
    op.create_index(op.f('ix_tenants_name'), 'tenants', ['name'], unique=True)
    op.create_index(op.f('ix_tenants_slug'), 'tenants', ['slug'], unique=True)

    op.add_column('duty_schedules', sa.Column('tenant_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_duty_schedules_tenant_id', 'duty_schedules', 'tenants', ['tenant_id'], ['id'])
    op.create_index(op.f('ix_duty_schedules_tenant_id'), 'duty_schedules', ['tenant_id'], unique=False)

    op.add_column('escalation_rules', sa.Column('tenant_id', sa.Integer(), nullable=True))
    op.add_column('escalation_rules', sa.Column('auto_resolve_timeout', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_escalation_rules_tenant_id', 'escalation_rules', 'tenants', ['tenant_id'], ['id'])
    op.create_index(op.f('ix_escalation_rules_tenant_id'), 'escalation_rules', ['tenant_id'], unique=False)

    op.add_column('alert_records', sa.Column('tenant_id', sa.Integer(), nullable=True))
    op.add_column('alert_records', sa.Column('auto_resolve_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('alert_records', sa.Column('auto_resolved', sa.Boolean(), nullable=False, server_default='0'))
    op.create_foreign_key('fk_alert_records_tenant_id', 'alert_records', 'tenants', ['tenant_id'], ['id'])
    op.create_index(op.f('ix_alert_records_tenant_id'), 'alert_records', ['tenant_id'], unique=False)

    op.add_column('users', sa.Column('tenant_id', sa.Integer(), nullable=True))
    op.create_foreign_key('fk_users_tenant_id', 'users', 'tenants', ['tenant_id'], ['id'])
    op.create_index(op.f('ix_users_tenant_id'), 'users', ['tenant_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_users_tenant_id'), table_name='users')
    op.drop_constraint('fk_users_tenant_id', 'users', type_='foreignkey')
    op.drop_column('users', 'tenant_id')

    op.drop_index(op.f('ix_alert_records_tenant_id'), table_name='alert_records')
    op.drop_constraint('fk_alert_records_tenant_id', 'alert_records', type_='foreignkey')
    op.drop_column('alert_records', 'auto_resolved')
    op.drop_column('alert_records', 'auto_resolve_at')
    op.drop_column('alert_records', 'tenant_id')

    op.drop_index(op.f('ix_escalation_rules_tenant_id'), table_name='escalation_rules')
    op.drop_constraint('fk_escalation_rules_tenant_id', 'escalation_rules', type_='foreignkey')
    op.drop_column('escalation_rules', 'auto_resolve_timeout')
    op.drop_column('escalation_rules', 'tenant_id')

    op.drop_index(op.f('ix_duty_schedules_tenant_id'), table_name='duty_schedules')
    op.drop_constraint('fk_duty_schedules_tenant_id', 'duty_schedules', type_='foreignkey')
    op.drop_column('duty_schedules', 'tenant_id')

    op.drop_index(op.f('ix_tenants_slug'), table_name='tenants')
    op.drop_index(op.f('ix_tenants_name'), table_name='tenants')
    op.drop_index(op.f('ix_tenants_id'), table_name='tenants')
    op.drop_table('tenants')
