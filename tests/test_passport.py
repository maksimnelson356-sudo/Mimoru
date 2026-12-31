"""Tests for Group Passport service (app/services/passport.py).

These run in the fast (no-DB) gate and exercise passport creation, group
stats merge, cross-group reputation calculation, and summary output using a
lightweight fake session.
"""

from __future__ import annotations

from app.services.passport import (
    get_passport_summary,
    get_or_create_passport,
    update_passport_from_group,
)


class _FakePassport:
    def __init__(self, user_id: int) -> None:
        self.user_telegram_id = user_id
        self.trusted_in_groups: list[int] = []
        self.total_messages = 0
        self.total_warnings = 0
        self.total_mutes = 0
        self.total_bans = 0
        self.total_complaints = 0
        self.total_deleted_messages = 0
        self.groups_known = 0
        self.cross_group_score = 50
        self.cross_group_trust = "normal"
        self.last_updated_at = None
        self._flushed = False

    async def flush(self) -> None:
        self._flushed = True


class _FakeSession:
    def __init__(self) -> None:
        self.passports: dict[int, _FakePassport] = {}
        self.added: list = []
        self.committed = False

    async def scalar(self, query):
        # Tests only ever deal with one user at a time; return any stored
        # passport so get_or_create_passport can find an existing one.
        if self.passports:
            return next(iter(self.passports.values()))
        return None

    async def execute(self, query):
        class _Result:
            def __init__(self, row):
                self._row = row

            def scalar_one(self):
                return self._row

        if self.passports:
            return _Result(next(iter(self.passports.values())))
        return _Result(None)

    def add(self, obj) -> None:
        self.added.append(obj)
        if hasattr(obj, "user_telegram_id"):
            uid = obj.user_telegram_id
            # Initialise attributes on the real SQLAlchemy model so the
            # caller sees sensible defaults (mapped_column defaults are not
            # applied on plain instantiation).
            for attr in (
                "total_messages", "total_warnings", "total_mutes", "total_bans",
                "total_complaints", "total_deleted_messages", "groups_known",
                "cross_group_score", "cross_group_trust",
            ):
                val = getattr(obj, attr, None)
                if val is None:
                    setattr(obj, attr, [] if attr == "trusted_in_groups" else 0)
            trusted = list(getattr(obj, "trusted_in_groups", None) or [])
            fake = _FakePassport(uid)
            fake.total_messages = obj.total_messages
            fake.total_warnings = obj.total_warnings
            fake.total_mutes = obj.total_mutes
            fake.total_bans = obj.total_bans
            fake.total_complaints = obj.total_complaints
            fake.total_deleted_messages = obj.total_deleted_messages
            fake.groups_known = obj.groups_known
            fake.cross_group_score = obj.cross_group_score
            fake.cross_group_trust = obj.cross_group_trust
            fake.trusted_in_groups = trusted
            self.passports[uid] = fake

    async def commit(self) -> None:
        self.committed = True

    async def rollback(self) -> None:
        pass

    def in_transaction(self) -> bool:
        return False

    async def flush(self) -> None:
        pass


import asyncio  # noqa: E402


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


def test_get_or_create_passport_creates_new() -> None:
    session = _FakeSession()
    passport = _run(get_or_create_passport(session, 12345))
    assert passport.user_telegram_id == 12345
    assert passport.groups_known == 0


def test_get_or_create_passport_returns_existing() -> None:
    session = _FakeSession()
    first = _run(get_or_create_passport(session, 12345))
    second = _run(get_or_create_passport(session, 12345))
    assert first.user_telegram_id == second.user_telegram_id == 12345


def test_update_passport_from_group_adds_stats() -> None:
    session = _FakeSession()
    passport = _run(
        update_passport_from_group(
            session,
            12345,
            group_id=100,
            messages=500,
            warnings=0,
            mutes=0,
            bans=0,
            complaints=0,
            deleted_messages=0,
            days_in_group=60,
            is_trusted=True,
        )
    )
    assert passport.total_messages == 500
    assert passport.total_warnings == 0
    assert passport.total_mutes == 0
    assert passport.groups_known == 1
    assert 100 in passport.trusted_in_groups
    # Score should be boosted by messages and days with no penalties.
    assert passport.cross_group_score > 50
    assert passport.cross_group_trust in {"trusted", "normal"}


def test_update_passport_removes_trusted_when_not_trusted() -> None:
    session = _FakeSession()
    returned = _run(
        update_passport_from_group(
            session,
            12345,
            group_id=100,
            is_trusted=True,
        )
    )
    assert 100 in returned.trusted_in_groups
    returned2 = _run(
        update_passport_from_group(
            session,
            12345,
            group_id=100,
            is_trusted=False,
        )
    )
    assert 100 not in returned2.trusted_in_groups


def test_get_passport_summary_returns_dict() -> None:
    session = _FakeSession()
    _run(
        update_passport_from_group(
            session,
            12345,
            group_id=100,
            messages=300,
            warnings=1,
            days_in_group=30,
            is_trusted=True,
        )
    )
    summary = _run(get_passport_summary(session, 12345))
    assert summary is not None
    assert summary["user_telegram_id"] == 12345
    assert summary["total_messages"] == 300
    assert summary["groups_known"] == 1
    assert summary["cross_group_trust"] in {"trusted", "normal"}
    assert 100 in summary["trusted_in_groups"]


def test_get_passport_summary_none_when_missing() -> None:
    session = _FakeSession()
    summary = _run(get_passport_summary(session, 99999))
    assert summary is None
