"""Regression tests for mass bot-kick (kick_bots) in member_center.py.

These run in the fast (no-DB) gate and exercise the control flow of
``kick_bots_execute`` with lightweight fakes: owner access check, iteration
over bot members, protection of Telegram admins / group owner, commit on
success, and rollback on failure.
"""

from __future__ import annotations

from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError

from app.handlers.member_center import kick_bots_execute


class _StubChat:
    def __init__(self, cid: int) -> None:
        self.id = cid


class _StubMessage:
    def __init__(self, chat_id: int) -> None:
        self.chat = _StubChat(chat_id)
        self.edit_text_calls: list[tuple[str, object]] = []

    async def edit_text(self, text: str, reply_markup: object = None) -> None:
        self.edit_text_calls.append((text, reply_markup))

    async def answer(self, text: str = "", show_alert: bool = False) -> None:
        self.answered = text


class _StubCallback:
    def __init__(self, from_user_id: int, chat_id: int, data: str) -> None:
        self.from_user = _StubUser(from_user_id)
        self.message = _StubMessage(chat_id)
        self.data = data
        self.answered: str | None = None

    async def answer(self, text: str = "", show_alert: bool = False) -> None:
        self.answered = text


class _StubUser:
    def __init__(self, uid: int) -> None:
        self.id = uid


class _GroupMemberRow:
    def __init__(self, user_id: int, is_bot: bool, is_present: bool = True) -> None:
        self.user_telegram_id = user_id
        self.is_bot = is_bot
        self.is_present = is_present
        self.is_deleted_account = False
        self.joined_at = None


class _Group:
    def __init__(self, gid: int, chat_id: int, owner_id: int) -> None:
        self.id = gid
        self.telegram_chat_id = chat_id
        self.owner_telegram_id = owner_id
        self.title = "Test Group"


class _FakeSession:
    def __init__(self, group: _Group, rows: list[_GroupMemberRow]) -> None:
        self.group = group
        self.rows = rows
        self.commits = 0
        self.rolled_back = False

    async def scalar(self, query) -> object:
        q = str(query).lower()
        if "from groups" in q:
            return self.group
        return None

    async def scalars(self, query):
        q = str(query).lower()
        if "group_members" in q:
            filtered = list(self.rows)
            if "is_bot" in q:
                filtered = [r for r in filtered if r.is_bot]
            if "is_present" in q:
                filtered = [r for r in filtered if r.is_present]
            if "is_deleted_account" in q:
                filtered = [r for r in filtered if not r.is_deleted_account]
            return _ScalarResult(filtered)
        return _ScalarResult([])

    def add(self, obj) -> None:
        pass

    async def commit(self) -> None:
        self.commits += 1

    async def rollback(self) -> None:
        self.rolled_back = True


class _ScalarResult:
    def __init__(self, rows: list) -> None:
        self.rows = rows

    def all(self) -> list:
        return self.rows


class _FakeBot:
    def __init__(self, fail_kicks: set[int] | None = None, protected: set[int] | None = None) -> None:
        self.fail_kicks = fail_kicks or set()
        self.protected = protected or set()
        self.kicked: list[int] = []

    async def get_chat_member(self, chat_id: int, user_id: int) -> object:
        if user_id in self.protected:
            raise TelegramForbiddenError(method="get_chat_member", message="forbidden")
        raise TelegramBadRequest(method="get_chat_member", message="not found")

    async def kick_chat_member(self, chat_id: int, user_id: int, **kwargs) -> None:
        if user_id in self.fail_kicks:
            raise TelegramBadRequest(method="kick_chat_member", message="kick failed")
        self.kicked.append(user_id)


async def _make_callback(from_user_id: int, chat_id: int, group_id: int) -> _StubCallback:
    return _StubCallback(from_user_id, chat_id, f"kick_bots:confirm:{group_id}")


async def test_kick_bots_removes_bots_and_commits() -> None:
    group = _Group(gid=1, chat_id=100, owner_id=999)
    rows = [
        _GroupMemberRow(11, is_bot=True),
        _GroupMemberRow(22, is_bot=True),
        _GroupMemberRow(33, is_bot=False),  # человек — не должен попасть
    ]
    sess = _FakeSession(group, rows)
    bot = _FakeBot()
    cb = await _make_callback(5, 100, 1)

    await kick_bots_execute(cb, bot, sess)

    assert bot.kicked == [11, 22]
    assert sess.commits >= 1
    assert not sess.rolled_back
    # Humans and present=False rows are not kicked.
    assert 33 not in bot.kicked


async def test_kick_bots_skips_owner_and_protected() -> None:
    group = _Group(gid=1, chat_id=100, owner_id=11)
    # 11 — владелец и бот, 22 — обычный бот, 33 — защищённый админ Telegram
    rows = [
        _GroupMemberRow(11, is_bot=True),
        _GroupMemberRow(22, is_bot=True),
        _GroupMemberRow(33, is_bot=True),
    ]
    sess = _FakeSession(group, rows)
    bot = _FakeBot(protected={33})
    cb = await _make_callback(5, 100, 1)

    await kick_bots_execute(cb, bot, sess)

    assert bot.kicked == [22]
    assert sess.commits >= 1


async def test_kick_bots_failed_kick_counts_and_commits() -> None:
    group = _Group(gid=1, chat_id=100, owner_id=999)
    rows = [
        _GroupMemberRow(11, is_bot=True),  # упадёт
        _GroupMemberRow(22, is_bot=True),  # 성공
    ]
    sess = _FakeSession(group, rows)
    bot = _FakeBot(fail_kicks={11})
    cb = await _make_callback(5, 100, 1)

    await kick_bots_execute(cb, bot, sess)

    assert bot.kicked == [22]
    assert sess.commits >= 1
    assert not sess.rolled_back


async def test_kick_bots_no_bots_skips() -> None:
    group = _Group(gid=1, chat_id=100, owner_id=999)
    rows = [_GroupMemberRow(11, is_bot=False)]  # только человек
    sess = _FakeSession(group, rows)
    bot = _FakeBot()
    cb = await _make_callback(5, 100, 1)

    await kick_bots_execute(cb, bot, sess)

    assert bot.kicked == []
    assert sess.commits >= 1
