import unicodedata
from datetime import timezone
from decimal import Decimal, InvalidOperation

from telegram import (
    Chat,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import ContextTypes

from kendrick_bot.shopping.list_store import (
    InsufficientListedQuantity,
    ShoppingListStore,
)
from kendrick_bot.shopping.pantry_store import (
    PantryInvalidQuantity,
    PantryStore,
    PantryUnitMismatch,
)

SHOPPING_STORE_KEY = "shopping_list_store"
PANTRY_STORE_KEY = "pantry_store"
AUTHORIZED_USER_IDS_KEY = "authorized_user_ids"
PENDING_MENU_ACTION_KEY = "pending_menu_action"
PENDING_MENU_ITEM_KEY = "pending_menu_item"
PENDING_REMOVE_ITEM_KEY = "pending_remove_item"

MENU_LIST = "🛒 Lista"
MENU_PANTRY = "📦 Estoque"
MENU_ADD_LIST = "➕ Adicionar item"
MENU_UPDATE_STOCK = "🔧 Atualizar estoque"
MENU_MARK_PURCHASED = "✅ Compra realizada"
MENU_REMOVE_PANTRY = "🗑 Remover do estoque"
MENU_HISTORY = "📜 Logs"

MAIN_MENU_KEYBOARD = ReplyKeyboardMarkup(
    [
        [MENU_LIST, MENU_PANTRY],
        [MENU_HISTORY],
    ],
    resize_keyboard=True,
    is_persistent=True,
    input_field_placeholder="Selecione uma ação no console",
)

HELP_TEXT = (
    "📟 Console do Kendrick\n\n"
    "Use as três áreas do console: Lista, Estoque e Logs. Dentro de Lista e "
    "Estoque, os botões mostram as ações disponíveis.\n\n"
    "Comandos:\n"
    "/boot — iniciar o sistema\n"
    "/console — abrir o menu principal\n"
    "/help — mostrar esta ajuda\n\n"
    "Para sair de uma etapa em andamento, abra o /console."
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return

    _clear_menu_action(context)
    await update.message.reply_text(
        "⚡ Sistema Kendrick iniciado.\n\n"
        "Abra o console para gerenciar sua lista e seu estoque.",
        reply_markup=MAIN_MENU_KEYBOARD,
    )


async def show_console(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return

    _clear_menu_action(context)
    await update.message.reply_text(
        "📟 Console pronto. Selecione uma operação:",
        reply_markup=MAIN_MENU_KEYBOARD,
    )


async def show_help(update: Update, _: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return

    await update.message.reply_text(
        HELP_TEXT,
        reply_markup=MAIN_MENU_KEYBOARD,
    )


async def show_list(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if update.message is None:
        return

    user = update.effective_user
    if user is None:
        raise RuntimeError("Não foi possível identificar o usuário da mensagem.")
    store: ShoppingListStore = context.bot_data[SHOPPING_STORE_KEY]
    items = store.get_items(user.id)
    if not items:
        await update.message.reply_text(
            "🛒 Sua lista está vazia.\n\n"
            "Use o botão “Adicionar item” ou envie o nome de um item.",
            reply_markup=_list_actions_keyboard(),
        )
        return

    lines = [
        f"- {item.name}: {_format_quantity(item.quantity)}"
        + (f" {item.unit}" if item.unit else "")
        for item in items
    ]
    await update.message.reply_text(
        "🛒 Sua lista de compras\n\n" + "\n".join(lines),
        reply_markup=_list_actions_keyboard(),
    )


async def show_pantry(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if update.message is None:
        return

    user = update.effective_user
    if user is None:
        raise RuntimeError("Não foi possível identificar o usuário da mensagem.")
    store: PantryStore = context.bot_data[PANTRY_STORE_KEY]
    items = store.get_items(user.id)
    if not items:
        await update.message.reply_text(
            "Seu estoque ainda está vazio. Use “Atualizar estoque” no console "
            "para cadastrar o primeiro item.",
            reply_markup=_pantry_actions_keyboard(),
        )
        return

    lines = [
        f"- {item.name}: {_format_quantity(item.quantity)} {item.unit}"
        for item in items
    ]
    await update.message.reply_text(
        "📦 Seu estoque\n\n" + "\n".join(lines),
        reply_markup=_pantry_actions_keyboard(),
    )


async def show_purchase_history(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if update.message is None:
        return

    user = update.effective_user
    if user is None:
        raise RuntimeError("Não foi possível identificar o usuário da mensagem.")
    days = 30
    store: ShoppingListStore = context.bot_data[SHOPPING_STORE_KEY]
    records = store.get_history(user.id, days)
    if not records:
        await update.message.reply_text(
            f"🧾 Nenhuma compra registrada nos últimos {days} dias."
        )
        return

    lines = [
        f"{record.purchased_at.astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} — "
        f"{record.name}: {_format_quantity(record.quantity)}"
        + (f" {record.unit}" if record.unit else "")
        for record in records
    ]
    suffix = (
        "\nMostrando até as 20 compras mais recentes."
        if len(records) == 20
        else ""
    )
    await update.message.reply_text(
        f"🧾 Compras dos últimos {days} dias\n\n"
        + "\n".join(f"- {line}" for line in lines)
        + suffix
    )


async def answer_item_check(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    if update.message is None or update.message.text is None:
        return

    text = update.message.text.strip()
    if text == MENU_LIST:
        _clear_menu_action(context)
        await show_list(update, context)
        return
    if text == MENU_PANTRY:
        _clear_menu_action(context)
        await show_pantry(update, context)
        return
    if text == MENU_HISTORY:
        _clear_menu_action(context)
        await show_purchase_history(update, context)
        return

    action = context.user_data.get(PENDING_MENU_ACTION_KEY)
    if action is None:
        if not _valid_item_name(text):
            await update.message.reply_text(
                "Escolha uma ação no console ou envie o nome de um item para "
                "adicioná-lo à lista."
            )
            return
        context.user_data[PENDING_MENU_ITEM_KEY] = text
        context.user_data[PENDING_MENU_ACTION_KEY] = "add_quantity"
        await update.message.reply_text(
            f"Qual quantidade de {text} deseja adicionar à lista? "
            "Informe um número, como 2 ou 0,5."
        )
        return

    user = update.effective_user
    if user is None:
        raise RuntimeError("Não foi possível identificar o usuário da mensagem.")

    item_name = context.user_data.get(PENDING_MENU_ITEM_KEY)
    if action == "add_name":
        if not _valid_item_name(text):
            await update.message.reply_text("Informe o nome do item (até 100 caracteres).")
            return
        context.user_data[PENDING_MENU_ITEM_KEY] = text
        context.user_data[PENDING_MENU_ACTION_KEY] = "add_quantity"
        await update.message.reply_text(
            f"Qual quantidade de {text} deseja adicionar? "
            "Informe um número, como 2 ou 0,5."
        )
        return

    if action == "add_quantity":
        quantity = _parse_decimal(text)
        if not isinstance(item_name, str) or quantity is None or quantity <= 0:
            await update.message.reply_text(
                "Informe uma quantidade maior que zero, como 2 ou 0,5."
            )
            return
        store: ShoppingListStore = context.bot_data[SHOPPING_STORE_KEY]
        try:
            total = store.add_quantity(user.id, item_name, quantity)
        except ValueError:
            await update.message.reply_text(
                "Não consegui adicionar essa quantidade. Confira o valor e tente "
                "novamente."
            )
            return
        _clear_menu_action(context)
        await update.message.reply_text(
            f"✅ {item_name} adicionado à lista. "
            f"Quantidade total: {_format_quantity(total)}."
        )
        return

    if action == "stock_name":
        if not _valid_item_name(text):
            await update.message.reply_text("Informe o nome do item (até 100 caracteres).")
            return
        context.user_data[PENDING_MENU_ITEM_KEY] = text
        context.user_data[PENDING_MENU_ACTION_KEY] = "stock_quantity"
        await update.message.reply_text(
            f"Informe o estoque atual de {text} no formato quantidade e unidade, "
            "como “2 kg” ou “6 unidades”."
        )
        return

    if action == "stock_quantity":
        values = text.split()
        quantity = _parse_decimal(values[0]) if len(values) == 2 else None
        unit = values[1] if len(values) == 2 else ""
        if (
            not isinstance(item_name, str)
            or quantity is None
            or quantity < 0
            or not _valid_unit(unit)
        ):
            await update.message.reply_text(
                "Informe a quantidade e unidade, como “2 kg” ou “6 unidades”."
            )
            return
        store: PantryStore = context.bot_data[PANTRY_STORE_KEY]
        try:
            item = store.set_stock(user.id, item_name, quantity, unit)
        except PantryInvalidQuantity:
            await update.message.reply_text(
                "Quantidade inválida. Informe um estoque entre zero e "
                "999999999999, com no máximo seis casas decimais."
            )
            return
        except PantryUnitMismatch:
            await update.message.reply_text(
                f"{item_name} já usa outra unidade. Remova o item do estoque "
                "antes de trocar a unidade."
            )
            return
        _clear_menu_action(context)
        await update.message.reply_text(
            f"🔧 Estoque de {item.name} atualizado: "
            f"{_format_quantity(item.quantity)} {item.unit}."
        )
        return

    if action == "purchase_name":
        store: ShoppingListStore = context.bot_data[SHOPPING_STORE_KEY]
        item = next(
            (
                listed
                for listed in store.get_items(user.id)
                if listed.name.casefold() == text.casefold()
            ),
            None,
        )
        if item is None:
            await update.message.reply_text(
                f"{text} não está na lista. Abra “Lista” para conferir os itens."
            )
            return
        context.user_data[PENDING_MENU_ITEM_KEY] = item.name
        context.user_data[PENDING_MENU_ACTION_KEY] = "purchase_quantity"
        await update.message.reply_text(
            f"Quanto de {item.name} você comprou? Há "
            f"{_format_quantity(item.quantity)}"
            + (f" {item.unit}" if item.unit else "")
            + " na lista."
        )
        return

    if action == "purchase_quantity":
        quantity = _parse_decimal(text)
        if not isinstance(item_name, str) or quantity is None or quantity <= 0:
            await update.message.reply_text(
                "Informe uma quantidade maior que zero, como 2 ou 0,5."
            )
            return
        if await _mark_purchase_quantity(update, context, user.id, item_name, quantity):
            _clear_menu_action(context)
        return

    if action == "remove_name":
        if not _valid_item_name(text):
            await update.message.reply_text("Informe o nome do item (até 100 caracteres).")
            return
        store: PantryStore = context.bot_data[PANTRY_STORE_KEY]
        item = next(
            (
                stocked
                for stocked in store.get_items(user.id)
                if stocked.name.casefold() == text.casefold()
            ),
            None,
        )
        if item is None:
            await update.message.reply_text(f"{text} não está cadastrado no estoque.")
            return
        _clear_menu_action(context)
        context.user_data[PENDING_REMOVE_ITEM_KEY] = item.name
        await update.message.reply_text(
            f"Remover {item.name} do estoque?",
            reply_markup=_yes_no_keyboard("remove"),
        )
        return

    await update.message.reply_text(
        "Não entendi essa resposta. Use /console para voltar ao menu."
    )


async def handle_confirmation_callback(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
) -> None:
    query = update.callback_query
    if query is None:
        return

    authorized_user_ids: frozenset[int] = context.bot_data[
        AUTHORIZED_USER_IDS_KEY
    ]
    if (
        query.from_user.id not in authorized_user_ids
        or query.message is None
        or query.message.chat.type != Chat.PRIVATE
    ):
        await query.answer("Acesso não autorizado.", show_alert=True)
        return
    if not isinstance(query.message, Message):
        await query.answer("Não consegui acessar esta confirmação.", show_alert=True)
        return

    menu_actions = {
        "list:add": ("add_name", "Qual item deseja adicionar à lista?"),
        "list:purchase": ("purchase_name", "Qual item da lista você comprou?"),
        "stock:update": ("stock_name", "Qual item deseja atualizar no estoque?"),
        "stock:remove": ("remove_name", "Qual item deseja remover do estoque?"),
    }
    if query.data in menu_actions:
        action, prompt = menu_actions[query.data]
        await query.answer()
        await _begin_menu_action(query.message, context, action, prompt)
        return

    item_name = context.user_data.pop(PENDING_REMOVE_ITEM_KEY, None)
    if query.data not in {"remove:yes", "remove:no"} or not isinstance(item_name, str):
        await query.answer("Essa confirmação não está mais ativa.", show_alert=True)
        return

    await query.answer()
    if query.data == "remove:no":
        await query.message.reply_text("Tudo certo — mantive o item no estoque.")
        return

    store: PantryStore = context.bot_data[PANTRY_STORE_KEY]
    if not store.remove_item(query.from_user.id, item_name):
        await query.message.reply_text(
            f"{item_name} não está mais cadastrado no estoque."
        )
        return
    await query.message.reply_text(f"Removi {item_name} do estoque.")


async def _begin_menu_action(
    message: Message,
    context: ContextTypes.DEFAULT_TYPE,
    action: str,
    prompt: str,
) -> None:
    _clear_menu_action(context)
    context.user_data[PENDING_MENU_ACTION_KEY] = action
    await message.reply_text(
        f"{prompt}\n\nUse /console para cancelar.",
        reply_markup=MAIN_MENU_KEYBOARD,
    )


async def _mark_purchase_quantity(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    user_id: int,
    item_name: str,
    quantity: Decimal,
) -> bool:
    if update.message is None:
        return False
    store: ShoppingListStore = context.bot_data[SHOPPING_STORE_KEY]
    try:
        remaining_quantity = store.mark_purchased(user_id, item_name, quantity)
    except InsufficientListedQuantity:
        await update.message.reply_text(
            f"Não é possível marcar {_format_quantity(quantity)} de {item_name} "
            "como comprado: a quantidade excede o que está na lista."
        )
        return False
    except ValueError:
        await update.message.reply_text(
            "Quantidade inválida ou fora do limite permitido."
        )
        return False

    if remaining_quantity is None:
        await update.message.reply_text(f"{item_name} não está na lista de compras.")
    elif remaining_quantity == 0:
        await update.message.reply_text(
            f"✅ Marquei {item_name} como comprado e removi da lista."
        )
    else:
        await update.message.reply_text(
            f"Marquei {_format_quantity(quantity)} de {item_name} como comprado. "
            f"Restam {_format_quantity(remaining_quantity)} na lista."
        )
    return True


def _clear_menu_action(context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.pop(PENDING_MENU_ACTION_KEY, None)
    context.user_data.pop(PENDING_MENU_ITEM_KEY, None)
    context.user_data.pop(PENDING_REMOVE_ITEM_KEY, None)


def _yes_no_keyboard(action: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("✅ Sim, remover", callback_data=f"{action}:yes"),
                InlineKeyboardButton("Não", callback_data=f"{action}:no"),
            ]
        ]
    )


def _list_actions_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(MENU_ADD_LIST, callback_data="list:add"),
                InlineKeyboardButton(
                    MENU_MARK_PURCHASED,
                    callback_data="list:purchase",
                ),
            ]
        ]
    )


def _pantry_actions_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    MENU_UPDATE_STOCK,
                    callback_data="stock:update",
                ),
                InlineKeyboardButton(
                    MENU_REMOVE_PANTRY,
                    callback_data="stock:remove",
                ),
            ]
        ]
    )


def _valid_item_name(item_name: str) -> bool:
    return (
        0 < len(item_name.strip()) <= 100
        and not any(ord(character) < 32 for character in item_name)
    )


def _valid_unit(unit: str) -> bool:
    return (
        0 < len(unit.strip()) <= 20
        and all(
            character.isalnum() or character in "._-"
            for character in unit.strip()
        )
    )


def _parse_decimal(value: str) -> Decimal | None:
    try:
        number = Decimal(value.replace(",", "."))
    except InvalidOperation:
        return None
    return number if number.is_finite() else None


def _format_quantity(quantity: Decimal) -> str:
    return format(quantity.normalize(), "f")
