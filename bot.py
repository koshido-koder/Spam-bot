import asyncio
import logging
import os
import time
from collections import defaultdict

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.types import Message

BOT_TOKEN = os.getenv("BOT_TOKEN", "ВАШ_ТОКЕН")
OWNER_ID = int(os.getenv("OWNER_ID", "123456789"))   # ваш Telegram ID (узнать у @userinfobot)
RATE_LIMIT_SECONDS = 15                               # пауза между сообщениями от одного человека
MAX_MESSAGES_PER_DAY = 10                             # лимит сообщений в сутки от одного человека

dp = Dispatcher()

# message_id сообщения у вас -> user_id отправителя (чтобы отвечать через reply)
forwarded_map: dict[int, int] = {}
last_sent: dict[int, float] = defaultdict(float)
daily_count: dict[int, int] = defaultdict(int)
daily_reset_ts = time.time()
blocked: set[int] = set()


def reset_daily_if_needed():
    global daily_reset_ts
    if time.time() - daily_reset_ts > 86400:
        daily_count.clear()
        daily_reset_ts = time.time()


@dp.message(CommandStart())
async def start(message: Message):
    await message.answer(
        "Привет! Напишите сообщение, и я передам его владельцу. "
        "Пожалуйста, не отправляйте спам — такие сообщения блокируются."
    )


# ---------- Ответы владельца пользователям ----------
@dp.message(F.from_user.id == OWNER_ID, F.reply_to_message)
async def owner_reply(message: Message, bot: Bot):
    user_id = forwarded_map.get(message.reply_to_message.message_id)
    if not user_id:
        await message.answer("Не нашёл, кому это адресовать. Ответьте реплаем на пересланное сообщение.")
        return
    await bot.copy_message(chat_id=user_id, from_chat_id=message.chat.id, message_id=message.message_id)
    await message.answer("✅ Отправлено")


# ---------- Команды владельца ----------
@dp.message(F.from_user.id == OWNER_ID, Command("block"))
async def cmd_block(message: Message, command):
    if command.args and command.args.isdigit():
        blocked.add(int(command.args))
        await message.answer(f"Заблокирован {command.args}")


@dp.message(F.from_user.id == OWNER_ID, Command("unblock"))
async def cmd_unblock(message: Message, command):
    if command.args and command.args.isdigit():
        blocked.discard(int(command.args))
        await message.answer(f"Разблокирован {command.args}")


# ---------- Входящие от людей ----------
@dp.message(F.from_user.id != OWNER_ID)
async def incoming(message: Message, bot: Bot):
    uid = message.from_user.id
    now = time.time()
    reset_daily_if_needed()

    if uid in blocked:
        return  # молча игнорируем

    if now - last_sent[uid] < RATE_LIMIT_SECONDS:
        await message.answer("Слишком часто. Подождите немного.")
        return

    if daily_count[uid] >= MAX_MESSAGES_PER_DAY:
        await message.answer("Достигнут дневной лимит сообщений.")
        return

    last_sent[uid] = now
    daily_count[uid] += 1

    name = message.from_user.full_name
    username = f"@{message.from_user.username}" if message.from_user.username else "без username"
    header = f"📩 От: {name} ({username}), id: {uid}"

    await bot.send_message(OWNER_ID, header)
    fwd = await bot.forward_message(chat_id=OWNER_ID, from_chat_id=message.chat.id, message_id=message.message_id)
    forwarded_map[fwd.message_id] = uid

    await message.answer("Сообщение доставлено. Ответ придёт сюда.")


async def main():
    logging.basicConfig(level=logging.INFO)
    bot = Bot(BOT_TOKEN)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
