from telegram import BotCommand, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from kendrick_bot.config import Settings
from kendrick_bot.shopping.list_store import ShoppingListStore
from kendrick_bot.shopping.pantry_store import PantryStore
from kendrick_bot.telegram.handlers import (
    AUTHORIZED_USER_IDS_KEY,
    PANTRY_STORE_KEY,
    SHOPPING_STORE_KEY,
    answer_item_check,
    show_help,
    show_console,
    handle_confirmation_callback,
    start,
)


def build_application(settings: Settings) -> Application:
    application = (
        Application.builder()
        .token(settings.telegram_bot_token)
        .post_init(set_bot_commands)
        .build()
    )
    application.bot_data[SHOPPING_STORE_KEY] = ShoppingListStore()
    application.bot_data[PANTRY_STORE_KEY] = PantryStore()
    application.bot_data[AUTHORIZED_USER_IDS_KEY] = settings.allowed_user_ids
    authorized_user = filters.ChatType.PRIVATE & filters.User(
        user_id=settings.allowed_user_ids
    )
    application.add_handler(
        MessageHandler(
            filters.UpdateType.MESSAGE & ~authorized_user,
            reject_unauthorized_user,
        ),
        group=-1,
    )
    application.add_handler(CommandHandler("boot", start, filters=authorized_user))
    application.add_handler(CommandHandler("start", start, filters=authorized_user))
    application.add_handler(
        CommandHandler("console", show_console, filters=authorized_user)
    )
    application.add_handler(
        CommandHandler("help", show_help, filters=authorized_user)
    )
    application.add_handler(
        CallbackQueryHandler(
            handle_confirmation_callback,
            pattern=r"^(list:(add|purchase)|stock:(update|remove)|remove:(yes|no))$",
        )
    )
    application.add_handler(
        MessageHandler(
            authorized_user & filters.TEXT & ~filters.COMMAND,
            answer_item_check,
        )
    )
    return application


async def set_bot_commands(application: Application) -> None:
    await application.bot.set_my_commands(
        [
            BotCommand("boot", "Iniciar o Kendrick"),
            BotCommand("console", "Abrir o menu principal"),
            BotCommand("help", "Mostrar a ajuda"),
        ]
    )


async def reject_unauthorized_user(
    update: Update,
    _: ContextTypes.DEFAULT_TYPE,
) -> None:
    if update.message is not None:
        await update.message.reply_text("Acesso não autorizado. Este bot é privado.")
