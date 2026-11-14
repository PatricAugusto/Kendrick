import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, Mock

from telegram import Chat, Message

from kendrick_bot.shopping.list_store import (
    PurchaseRecord,
    ShoppingListItem,
    ShoppingListStore,
)
from kendrick_bot.shopping.pantry_store import PantryItem, PantryStore
from kendrick_bot.telegram.handlers import (
    AUTHORIZED_USER_IDS_KEY,
    MAIN_MENU_KEYBOARD,
    MENU_ADD_LIST,
    MENU_HISTORY,
    MENU_LIST,
    MENU_MARK_PURCHASED,
    MENU_PANTRY,
    MENU_REMOVE_PANTRY,
    MENU_UPDATE_STOCK,
    PANTRY_STORE_KEY,
    PENDING_MENU_ACTION_KEY,
    PENDING_MENU_ITEM_KEY,
    PENDING_REMOVE_ITEM_KEY,
    SHOPPING_STORE_KEY,
    answer_item_check,
    handle_confirmation_callback,
    show_console,
    show_help,
    start,
)

ALLOWED_USER_ID = 123456


def test_boot_shows_the_persistent_console_menu() -> None:
    update, reply_text = make_update("/boot")

    asyncio.run(start(update, Mock(user_data={})))

    assert "Sistema Kendrick iniciado." in reply_text.await_args.args[0]
    assert reply_text.await_args.kwargs["reply_markup"] is MAIN_MENU_KEYBOARD
    assert [
        button.text
        for row in MAIN_MENU_KEYBOARD.keyboard
        for button in row
    ] == [MENU_LIST, MENU_PANTRY, MENU_HISTORY]


def test_help_only_lists_the_three_public_commands() -> None:
    update, reply_text = make_update("/help")

    asyncio.run(show_help(update, Mock()))

    response = reply_text.await_args.args[0]
    assert "/boot — iniciar o sistema" in response
    assert "/console — abrir o menu principal" in response
    assert "/help — mostrar esta ajuda" in response
    assert "/planejar" not in response
    assert "/comprado" not in response


def test_console_clears_an_in_progress_action() -> None:
    update, reply_text = make_update("/console")
    context = Mock(
        user_data={
            PENDING_MENU_ACTION_KEY: "add_quantity",
            PENDING_MENU_ITEM_KEY: "arroz",
            PENDING_REMOVE_ITEM_KEY: "sal",
        }
    )

    asyncio.run(show_console(update, context))

    assert context.user_data == {}
    assert reply_text.await_args.kwargs["reply_markup"] is MAIN_MENU_KEYBOARD


def test_menu_buttons_show_list_and_stock() -> None:
    shopping = Mock()
    shopping.get_items.return_value = [ShoppingListItem("arroz", Decimal("2"), "kg")]
    pantry = Mock()
    pantry.get_items.return_value = [
        PantryItem("arroz", Decimal("3"), "kg", None)
    ]
    context = make_context(shopping=shopping, pantry=pantry)

    update, reply_text = make_update(MENU_LIST)
    asyncio.run(answer_item_check(update, context))
    assert "arroz: 2 kg" in reply_text.await_args.args[0]
    assert [
        button.text
        for button in reply_text.await_args.kwargs["reply_markup"].inline_keyboard[0]
    ] == [MENU_ADD_LIST, MENU_MARK_PURCHASED]

    update, reply_text = make_update(MENU_PANTRY)
    asyncio.run(answer_item_check(update, context))
    assert "arroz: 3 kg" in reply_text.await_args.args[0]
    assert [
        button.text
        for button in reply_text.await_args.kwargs["reply_markup"].inline_keyboard[0]
    ] == [MENU_UPDATE_STOCK, MENU_REMOVE_PANTRY]


def test_sending_an_item_adds_it_after_a_quantity_is_provided() -> None:
    shopping = Mock()
    shopping.add_quantity.return_value = Decimal("2")
    context = make_context(shopping=shopping)

    update, reply_text = make_update("tomates")
    asyncio.run(answer_item_check(update, context))
    assert "Qual quantidade de tomates" in reply_text.await_args.args[0]

    update, reply_text = make_update("2")
    asyncio.run(answer_item_check(update, context))

    shopping.add_quantity.assert_called_once_with(
        ALLOWED_USER_ID,
        "tomates",
        Decimal("2"),
    )
    assert "tomates adicionado à lista" in reply_text.await_args.args[0]
    assert context.user_data == {}


def test_add_item_button_keeps_the_flow_open_after_invalid_quantity() -> None:
    shopping = Mock()
    shopping.add_quantity.return_value = Decimal("0.5")
    context = make_context(shopping=shopping)

    start_action(context, "list:add")
    update, _ = make_update("leite")
    asyncio.run(answer_item_check(update, context))
    update, reply_text = make_update("muito")
    asyncio.run(answer_item_check(update, context))

    assert "quantidade maior que zero" in reply_text.await_args.args[0]
    assert context.user_data[PENDING_MENU_ACTION_KEY] == "add_quantity"

    update, _ = make_update("0,5")
    asyncio.run(answer_item_check(update, context))
    shopping.add_quantity.assert_called_once_with(
        ALLOWED_USER_ID,
        "leite",
        Decimal("0.5"),
    )


def test_stock_flow_updates_inventory_without_a_command() -> None:
    pantry = Mock()
    pantry.set_stock.return_value = PantryItem("arroz", Decimal("2"), "kg", None)
    context = make_context(pantry=pantry)

    start_action(context, "stock:update")
    update, _ = make_update("arroz")
    asyncio.run(answer_item_check(update, context))
    update, reply_text = make_update("2 kg")
    asyncio.run(answer_item_check(update, context))

    pantry.set_stock.assert_called_once_with(
        ALLOWED_USER_ID,
        "arroz",
        Decimal("2"),
        "kg",
    )
    assert "Estoque de arroz atualizado" in reply_text.await_args.args[0]


def test_purchase_flow_reduces_the_list_and_records_the_purchase() -> None:
    shopping = Mock()
    shopping.get_items.return_value = [
        ShoppingListItem("tomates", Decimal("3"), "kg")
    ]
    shopping.mark_purchased.return_value = Decimal("1")
    context = make_context(shopping=shopping)

    start_action(context, "list:purchase")
    update, _ = make_update("tomates")
    asyncio.run(answer_item_check(update, context))
    update, reply_text = make_update("2")
    asyncio.run(answer_item_check(update, context))

    shopping.mark_purchased.assert_called_once_with(
        ALLOWED_USER_ID,
        "tomates",
        Decimal("2"),
    )
    assert "Restam 1 na lista" in reply_text.await_args.args[0]
    assert context.user_data == {}


def test_removing_stock_requires_a_confirmation_button() -> None:
    pantry = Mock()
    pantry.get_items.return_value = [
        PantryItem("arroz", Decimal("2"), "kg", None)
    ]
    pantry.remove_item.return_value = True
    context = make_context(pantry=pantry)

    start_action(context, "stock:remove")
    update, reply_text = make_update("arroz")
    asyncio.run(answer_item_check(update, context))

    assert "Remover arroz do estoque?" in reply_text.await_args.args[0]
    assert context.user_data[PENDING_REMOVE_ITEM_KEY] == "arroz"
    keyboard = reply_text.await_args.kwargs["reply_markup"]
    assert keyboard.inline_keyboard[0][0].callback_data == "remove:yes"
    assert keyboard.inline_keyboard[0][1].callback_data == "remove:no"

    bot = start_action(context, "remove:yes")

    pantry.remove_item.assert_called_once_with(ALLOWED_USER_ID, "arroz")
    assert "Removi arroz do estoque" in bot.send_message.await_args.kwargs["text"]
    assert PENDING_REMOVE_ITEM_KEY not in context.user_data


def test_history_button_displays_recent_purchases() -> None:
    shopping = Mock()
    shopping.get_history.return_value = [
        PurchaseRecord(
            "tomates",
            Decimal("2"),
            datetime(2026, 11, 14, tzinfo=timezone.utc),
            "kg",
        )
    ]
    context = make_context(shopping=shopping)
    update, reply_text = make_update(MENU_HISTORY)

    asyncio.run(answer_item_check(update, context))

    shopping.get_history.assert_called_once_with(ALLOWED_USER_ID, 30)
    assert "tomates: 2 kg" in reply_text.await_args.args[0]


def test_list_action_button_starts_the_add_item_flow() -> None:
    message = make_telegram_message()
    bot = Mock()
    bot.send_message = AsyncMock()
    message.set_bot(bot)
    query = Mock(
        from_user=Mock(id=ALLOWED_USER_ID),
        message=message,
        data="list:add",
        answer=AsyncMock(),
    )
    context = make_context()
    context.bot_data[AUTHORIZED_USER_IDS_KEY] = frozenset({ALLOWED_USER_ID})

    asyncio.run(handle_confirmation_callback(Mock(callback_query=query), context))

    query.answer.assert_awaited_once_with()
    assert context.user_data[PENDING_MENU_ACTION_KEY] == "add_name"
    assert "Qual item deseja adicionar" in bot.send_message.await_args.kwargs["text"]


def test_confirmation_rejects_an_unauthorized_user() -> None:
    message = make_telegram_message()
    query = Mock(
        from_user=Mock(id=ALLOWED_USER_ID + 1),
        message=message,
        data="remove:yes",
        answer=AsyncMock(),
    )
    update = Mock(callback_query=query)
    context = Mock(
        user_data={PENDING_REMOVE_ITEM_KEY: "arroz"},
        bot_data={AUTHORIZED_USER_IDS_KEY: frozenset({ALLOWED_USER_ID})},
    )

    asyncio.run(handle_confirmation_callback(update, context))

    query.answer.assert_awaited_once_with("Acesso não autorizado.", show_alert=True)


def make_context(
    *,
    shopping: Mock | None = None,
    pantry: Mock | None = None,
) -> Mock:
    return Mock(
        user_data={},
        bot_data={
            SHOPPING_STORE_KEY: shopping or Mock(spec=ShoppingListStore),
            PANTRY_STORE_KEY: pantry or Mock(spec=PantryStore),
            AUTHORIZED_USER_IDS_KEY: frozenset({ALLOWED_USER_ID}),
        },
    )


def make_update(text: str) -> tuple[Mock, AsyncMock]:
    reply_text = AsyncMock()
    message = Mock(text=text, reply_text=reply_text)
    return Mock(message=message, effective_user=Mock(id=ALLOWED_USER_ID)), reply_text


def make_telegram_message() -> Message:
    return Message(
        message_id=1,
        date=datetime.now(timezone.utc),
        chat=Chat(id=ALLOWED_USER_ID, type=Chat.PRIVATE),
        text="confirmation",
    )


def start_action(context: Mock, callback_data: str) -> Mock:
    message = make_telegram_message()
    bot = Mock()
    bot.send_message = AsyncMock()
    message.set_bot(bot)
    query = Mock(
        from_user=Mock(id=ALLOWED_USER_ID),
        message=message,
        data=callback_data,
        answer=AsyncMock(),
    )
    asyncio.run(handle_confirmation_callback(Mock(callback_query=query), context))
    return bot
