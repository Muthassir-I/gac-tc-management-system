"""Administrator setup and password authentication."""

from time import monotonic

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, sessionmaker
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

from app.models import ActivityLog, Role, User


class AuthenticationError(Exception):
    """Raised when administrator setup cannot be completed."""


class AuthenticationService:
    """Encapsulate password hashing and local user authentication."""

    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory
        self._password_hasher = PasswordHasher()
        self._failed_attempts: dict[str, tuple[int, float]] = {}

    def has_users(self) -> bool:
        with self._session_factory() as session:
            count = session.scalar(select(func.count()).select_from(User))
            return bool(count)

    def create_initial_admin(
        self,
        username: str,
        password: str,
        display_name: str = "Administrator",
    ) -> User:
        normalized_username = username.strip().casefold()
        normalized_display_name = display_name.strip() or "Administrator"
        if not normalized_username:
            raise AuthenticationError("Enter a username.")
        if len(normalized_username) > 80:
            raise AuthenticationError("Usernames must be 80 characters or fewer.")
        if len(normalized_display_name) > 120:
            raise AuthenticationError("Names must be 120 characters or fewer.")
        if len(password) < 12:
            raise AuthenticationError("Use a password with at least 12 characters.")

        with self._session_factory() as session:
            if session.scalar(select(func.count()).select_from(User)):
                raise AuthenticationError("The initial administrator is already set up.")

            role = session.scalar(
                select(Role).where(Role.code == "administrator")
            )
            if role is None:
                raise AuthenticationError(
                    "The administrator role is not initialized."
                )
            user = User(
                username=normalized_username,
                display_name=normalized_display_name,
                password_hash=self._password_hasher.hash(password),
                role=role,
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
        if not normalized_username:
            return None
        now = monotonic()
        attempts, locked_until = self._failed_attempts.get(normalized_username, (0, 0))
        if locked_until > now:
            self._record_login_failure(
                normalized_username,
                None,
                "Account temporarily locked",
            )
            return None

        with self._session_factory() as session:
            user = session.scalar(
                select(User)
                .options(joinedload(User.role))
                .where(User.username == normalized_username)
            )
            if user is None or not user.is_active:
                next_attempts = attempts + 1
                self._failed_attempts[normalized_username] = (next_attempts, 0)
                self._apply_lockout(normalized_username, next_attempts, now)
                session.add(
                    ActivityLog(
                        user_id=user.id if user else None,
                        event_type="LOGIN_FAILED",
                        details=f"Failed login for {normalized_username}",
                    )
                )
                session.commit()
                return None

            try:
                password_is_valid = self._password_hasher.verify(
                    user.password_hash,
                    password,
                )
            except (VerifyMismatchError, InvalidHashError):
                password_is_valid = False

            if not password_is_valid:
                next_attempts = attempts + 1
                self._failed_attempts[normalized_username] = (next_attempts, 0)
                self._apply_lockout(normalized_username, next_attempts, now)
                session.add(
                    ActivityLog(
                        user_id=user.id,
                        event_type="LOGIN_FAILED",
                        details=f"Failed login for {normalized_username}",
                    )
                )
                session.commit()
                return None

            self._failed_attempts.pop(normalized_username, None)
            session.add(
                ActivityLog(
                    user_id=user.id,
                    event_type="LOGIN_SUCCESS",
                    details="User signed in",
                )
            )
            session.commit()
            return user

    def logout(self, user_id: int) -> None:
        with self._session_factory() as session:
            session.add(
                ActivityLog(
                    user_id=user_id,
                    event_type="LOGOUT",
                    details="User signed out",
                )
            )
            session.commit()

    def _apply_lockout(self, username: str, attempts: int, now: float) -> None:
        if attempts >= 5:
            self._failed_attempts[username] = (attempts, now + 300)

    def _record_login_failure(
        self,
        username: str,
        user_id: int | None,
        reason: str,
    ) -> None:
        with self._session_factory() as session:
            session.add(
                ActivityLog(
                    user_id=user_id,
                    event_type="LOGIN_FAILED",
                    details=f"{reason}: {username}",
                )
            )
            session.commit()
