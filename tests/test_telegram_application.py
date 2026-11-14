import asyncio
from unittest.mock import AsyncMock, Mock, patch
from datetime import datetime, timezone

from telegram import BotCommand, Chat, Message, MessageEntity, Update, User
from telegram.ext import CallbackQueryHandler, CommandHandler, MessageHandler

from kendrick_bot.config import Settings
from kendrick_bot.shopping.list_store import ShoppingListStore
from kendrick_bot.shopping.pantry_store import PantryStore
from kendrick_bot.telegram.application import (
    build_application,
    reject_unauthorized_user,
    set_bot_commands,
)
from kendrick_bot.telegram.handlers import (
    AUTHORIZED_USER_IDS_KEY,
    PANTRY_STORE_KEY,
    SHOPPING_STORE_KEY,
    answer_item_check,
    show_help,
    show_console,
    start,
    handle_confirmation_callback,
)

ALLOWED_USER_ID = 123456


def test_build_application_registers_start_handler() -> None:
    application = Mock()
    application.bot_data = {}
    shopping_store = Mock(spec=ShoppingListStore)
    pantry_store = Mock(spec=PantryStore)
    builder = Mock()
    builder.token.return_value = builder
    builder.post_init.return_value = builder
    builder.build.return_value = application
    settings = Settings(
        telegram_bot_token="test-token",
        allowed_user_ids=frozenset({ALLOWED_USER_ID}),
    )

    with patch(
        "kendrick_bot.telegram.application.Application.builder",
        return_value=builder,
    ) as application_builder, patch(
        "kendrick_bot.telegram.application.ShoppingListStore",
        return_value=shopping_store,
    ), patch(
        "kendrick_bot.telegram.application.PantryStore",
        return_value=pantry_store,
    ):
        result = build_application(settings)

    application_builder.assert_called_once_with()
    builder.token.assert_called_once_with("test-token")
    builder.post_init.assert_called_once_with(set_bot_commands)
    assert result is application
    assert application.bot_data[SHOPPING_STORE_KEY] is shopping_store
    assert application.bot_data[PANTRY_STORE_KEY] is pantry_store
    assert application.bot_data[AUTHORIZED_USER_IDS_KEY] == frozenset(
        {ALLOWED_USER_ID}
    )

    handlers = [call.args[0] for call in application.add_handler.call_args_list]
    callback_handlers = [
        handler for handler in handlers if isinstance(handler, CallbackQueryHandler)
    ]
    assert len(callback_handlers) == 1
    assert callback_handlers[0].callback is handle_confirmation_callback
    assert callback_handlers[0].pattern.fullmatch("list:add")
    assert callback_handlers[0].pattern.fullmatch("stock:remove")
    assert callback_handlers[0].pattern.fullmatch("remove:yes")
    assert not callback_handlers[0].pattern.fullmatch("plan:yes")
    command_handlers = {
        next(iter(handler.commands)): handler
        for handler in handlers
        if isinstance(handler, CommandHandler)
    }
    assert set(command_handlers) == {"boot", "start", "console", "help"}
    assert command_handlers["boot"].callback is start
    assert command_handlers["start"].callback is start
    assert command_handlers["console"].callback is show_console
    assert command_handlers["help"].callback is show_help

    message_handlers = [handler for handler in handlers if isinstance(handler, MessageHandler)]
    assert len(message_handlers) == 2
    unauthorized_handler = next(
        handler for handler in message_handlers
        if handler.callback is reject_unauthorized_user
    )
    authorized_message_handler = next(
        handler for handler in message_handlers
        if handler.callback is answer_item_check
    )
    assert application.add_handler.call_args_list[0].kwargs == {"group": -1}

    allowed_update = make_update(ALLOWED_USER_ID)
    unauthorized_update = make_update(ALLOWED_USER_ID + 1)
    group_update = make_update(ALLOWED_USER_ID, chat_type=Chat.GROUP)
    assert authorized_message_handler.check_update(allowed_update)
    assert not authorized_message_handler.check_update(unauthorized_update)
    assert not authorized_message_handler.check_update(group_update)
    assert unauthorized_handler.check_update(unauthorized_update)
    assert unauthorized_handler.check_update(group_update)
    for handler in command_handlers.values():
        assert handler.filters.check_update(make_update(ALLOWED_USER_ID))
        assert not handler.filters.check_update(make_update(ALLOWED_USER_ID + 1))
        assert not handler.filters.check_update(
            make_update(ALLOWED_USER_ID, chat_type=Chat.GROUP)
        )


def test_set_bot_commands_advertises_only_the_console_commands() -> None:
    application = Mock()
    application.bot.set_my_commands = AsyncMock()

    asyncio.run(set_bot_commands(application))

    application.bot.set_my_commands.assert_awaited_once_with(
        [
            BotCommand("boot", "Iniciar o Kendrick"),
            BotCommand("console", "Abrir o menu principal"),
            BotCommand("help", "Mostrar a ajuda"),
        ]
    )


def make_update(
    user_id: int,
    *,
    chat_type: str = Chat.PRIVATE,
    text: str = "tomates",
) -> Update:
    user = User(id=user_id, is_bot=False, first_name="Test")
    chat = Chat(id=user_id, type=chat_type)
    message = Message(
        message_id=1,
        date=datetime.now(timezone.utc),
        chat=chat,
        from_user=user,
        text=text,
        entities=(
            [
                MessageEntity(
                    type=MessageEntity.BOT_COMMAND,
                    offset=0,
                    length=text.index(" ") if " " in text else len(text),
                )
            ]
            if text.startswith("/")
            else None
        ),
    )
    return Update(update_id=1, message=message)
