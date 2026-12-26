"""Administrator setup and password authentication."""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.models import User


class AuthenticationError(Exception):
    """Raised when administrator setup cannot be completed."""


class AuthenticationService:
    """Encapsulate password hashing and local user authentication."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._password_hasher = PasswordHasher()

    def has_users(self) -> bool:
        with self._session_factory() as session:
            count = session.scalar(select(func.count()).select_from(User))
            return bool(count)

    def create_initial_admin(self, username: str, password: str) -> User:
        normalized_username = username.strip().casefold()
        if not normalized_username:
            raise AuthenticationError("Enter a username.")
        if len(normalized_username) > 80:
            raise AuthenticationError("Usernames must be 80 characters or fewer.")
        if len(password) < 12:
            raise AuthenticationError("Use a password with at least 12 characters.")

        with self._session_factory() as session:
            if session.scalar(select(func.count()).select_from(User)):
                raise AuthenticationError("The initial administrator is already set up.")

            user = User(
                username=normalized_username,
                password_hash=self._password_hasher.hash(password),
            )
            session.add(user)
            try:
                session.commit()
            except IntegrityError as error:
                session.rollback()
                raise AuthenticationError(
                    "The administrator could not be created. Please try again."
                ) from error
            session.refresh(user)
            return user

    def authenticate(self, username: str, password: str) -> User | None:
        normalized_username = username.strip().casefold()
        with self._session_factory() as session:
            user = session.scalar(
                select(User).where(User.username == normalized_username)
            )
            if user is None or not user.is_active:
                return None

            try:
                password_is_valid = self._password_hasher.verify(
                    user.password_hash,
                    password,
                )
            except (VerifyMismatchError, InvalidHashError):
                return None

            return user if password_is_valid else None
