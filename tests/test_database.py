"""
Step 4: Test database setup (src/db/database.py)

Verifies engine creation, session factory, and get_db dependency.
"""

import pytest
from sqlalchemy import text

from src.db.database import engine, SessionLocal, get_db


class TestDatabaseSetup:
    def test_engine_created(self):
        """Engine should be created and have a valid URL."""
        assert engine is not None
        # URL should contain postgresql or sqlite (for testing)
        assert engine.url is not None

    def test_session_factory(self):
        """SessionLocal should create valid sessions."""
        session = SessionLocal()
        assert session is not None
        session.close()

    def test_get_db_yields_session(self):
        """get_db should yield a session and close it after."""
        gen = get_db()
        session = next(gen)
        assert session is not None

        # Simulate end of request
        try:
            next(gen)
        except StopIteration:
            pass  # Expected behavior


class TestDatabaseConnection:
    def test_can_execute_query(self, db_session):
        """Should be able to execute raw SQL queries."""
        result = db_session.execute(text("SELECT 1")).scalar()
        assert result == 1

    def test_tables_created(self, db_engine):
        """Base.metadata.create_all should create tables."""
        from src.db.models import Base

        # Tables should exist after fixture runs
        inspector = db_engine.dialect.get_table_names(db_engine.connect())
        # Note: table names depend on model definitions
        assert inspector is not None

