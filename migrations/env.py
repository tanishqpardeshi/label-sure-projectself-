from alembic import context
from backend.core import database
from backend.models import Base
with database.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=database.dialect.name == 'sqlite')
    with context.begin_transaction():
        context.run_migrations()
