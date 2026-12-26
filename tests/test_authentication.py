import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import (
    create_database_engine,
    create_session_factory,
    initialize_database,
)
from app.models import User
from app.services.authentication import AuthenticationError, AuthenticationService


class AuthenticationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary_directory = TemporaryDirectory()
        self.addCleanup(self.temporary_directory.cleanup)
        self.engine = create_database_engine(
            Settings(data_dir=Path(self.temporary_directory.name)).database_url
        )
        self.addCleanup(self.engine.dispose)
        initialize_database(self.engine)
        self.session_factory = create_session_factory(self.engine)
        self.authentication = AuthenticationService(self.session_factory)

    def test_initial_admin_password_is_hashed_and_case_insensitive_login_works(self) -> None:
        user = self.authentication.create_initial_admin(
            "  OfficeAdmin  ",
            "a-secure-test-password",
        )

        with Session(self.engine) as session:
            saved_user = session.scalar(select(User).where(User.id == user.id))
            self.assertNotEqual(saved_user.password_hash, "a-secure-test-password")
            self.assertTrue(saved_user.password_hash.startswith("$argon2"))

        authenticated = self.authentication.authenticate(
            "OFFICEADMIN",
            "a-secure-test-password",
        )
        self.assertIsNotNone(authenticated)
        self.assertEqual(authenticated.id, user.id)

    def test_invalid_credentials_and_inactive_users_are_rejected(self) -> None:
        user = self.authentication.create_initial_admin(
            "admin",
            "a-secure-test-password",
        )
        self.assertIsNone(self.authentication.authenticate("admin", "wrong-password"))

        with Session(self.engine) as session:
            saved_user = session.get(User, user.id)
            saved_user.is_active = False
            session.commit()

        self.assertIsNone(
            self.authentication.authenticate("admin", "a-secure-test-password")
        )

    def test_first_admin_setup_enforces_password_policy_and_single_account(self) -> None:
        with self.assertRaises(AuthenticationError):
            self.authentication.create_initial_admin("admin", "too-short")

        self.authentication.create_initial_admin(
            "admin",
            "a-secure-test-password",
        )
        with self.assertRaises(AuthenticationError):
            self.authentication.create_initial_admin(
                "second",
                "another-secure-password",
            )


if __name__ == "__main__":
    unittest.main()
