"""Group Passport service — cross-group user reputation.

Aggregates a user's activity across all groups Mimoru knows them in and
exposes a compact reputation summary used when the user joins a new group or
their member card is opened.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import GroupPassport
from app.services.people import calculate_reputation, days_since


async def get_or_create_passport(
    session: AsyncSession, user_telegram_id: int
) -> GroupPassport:
    """Return the existing passport for a user, or create a fresh one."""
    passport = await session.scalar(
        select(GroupPassport).where(
            GroupPassport.user_telegram_id == user_telegram_id
        )
    )
    if passport is None:
        passport = GroupPassport(user_telegram_id=user_telegram_id)
        session.add(passport)
        await session.flush()
        # Re-fetch so server-side defaults (and test doubles that wrap the
        # model) are reflected in the returned instance.
        passport = await session.scalar(
            select(GroupPassport).where(
                GroupPassport.user_telegram_id == user_telegram_id
            )
        )
    return passport


async def update_passport_from_group(
    session: AsyncSession,
    user_telegram_id: int,
    *,
    group_id: int,
    messages: int = 0,
    warnings: int = 0,
    mutes: int = 0,
    bans: int = 0,
    complaints: int = 0,
    deleted_messages: int = 0,
    days_in_group: int = 0,
    is_trusted: bool = False,
) -> GroupPassport:
    """Merge this group's contribution into the user's cross-group passport.

    Adds the group's stats to the running totals, recalculates the
    cross-group score/trust, and records the group in ``trusted_in_groups``
    when the user is trusted there.
    """
    passport = await get_or_create_passport(session, user_telegram_id)

    passport.total_messages = (passport.total_messages or 0) + messages
    passport.total_warnings = (passport.total_warnings or 0) + warnings
    passport.total_mutes = (passport.total_mutes or 0) + mutes
    passport.total_bans = (passport.total_bans or 0) + bans
    passport.total_complaints = (passport.total_complaints or 0) + complaints
    passport.total_deleted_messages = (passport.total_deleted_messages or 0) + deleted_messages
    passport.groups_known = max((passport.groups_known or 0), 1)

    trusted = list(passport.trusted_in_groups or [])
    if is_trusted and group_id not in trusted:
        trusted.append(group_id)
    elif not is_trusted and group_id in trusted:
        trusted.remove(group_id)
    passport.trusted_in_groups = trusted

    rep = calculate_reputation(
        messages=passport.total_messages,
        warnings=passport.total_warnings,
        mutes=passport.total_mutes,
        bans=passport.total_bans,
        complaints=passport.total_complaints,
        days_in_group=days_in_group,
        deleted_messages=passport.total_deleted_messages,
    )
    passport.cross_group_score = rep.score
    passport.cross_group_trust = rep.trust
    passport.last_updated_at = datetime.now(UTC)

    await session.flush()
    return passport


async def get_passport_summary(
    session: AsyncSession, user_telegram_id: int
) -> dict | None:
    """Return a compact summary dict for the user's passport, or None."""
    passport = await session.scalar(
        select(GroupPassport).where(
            GroupPassport.user_telegram_id == user_telegram_id
        )
    )
    if passport is None:
        return None
    return {
        "user_telegram_id": passport.user_telegram_id,
        "total_messages": passport.total_messages,
        "total_warnings": passport.total_warnings,
        "total_mutes": passport.total_mutes,
        "total_bans": passport.total_bans,
        "total_complaints": passport.total_complaints,
        "groups_known": passport.groups_known,
        "cross_group_score": passport.cross_group_score,
        "cross_group_trust": passport.cross_group_trust,
        "trusted_in_groups": list(passport.trusted_in_groups or []),
        "last_updated_at": passport.last_updated_at,
    }
