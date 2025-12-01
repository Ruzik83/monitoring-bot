# bot.py
import asyncio
from datetime import datetime, timezone
from aiogram import Bot, Dispatcher
from aiogram.types import ChatMemberUpdated, Message
from aiogram.filters import Command
from sqlalchemy import select
from database import AsyncSessionLocal, init_db
from models import MemberEvent, ReportOwner
from scheduler import incr_hourly_join, hourly_worker, daily_report_worker
from config import BOT_TOKEN, TIMEZONE
from zoneinfo import ZoneInfo
from sqlalchemy import Column, Integer, String, TIMESTAMP

TZ = ZoneInfo(TIMEZONE)

async def handle_chat_member(update: ChatMemberUpdated):
    """
    Handle user join/leave events and record them in the database.
    This version handles both naive and offset-aware datetimes.
    """
    try:
        user = update.new_chat_member.user
        chat = update.chat
        old_status = update.old_chat_member.status if update.old_chat_member else None
        new_status = update.new_chat_member.status if update.new_chat_member else None
    except Exception:
        return

    joined_states = {"member", "administrator", "creator"}
    left_states = {"left", "kicked", "banned"}

    now_utc = datetime.now(timezone.utc)  # offset-aware

    async with AsyncSessionLocal() as db:
        # ------------------------
        # Join detected
        # ------------------------
        if (old_status in left_states or old_status is None) and (new_status in joined_states):
            full_name = (user.full_name or "").strip()
            rec = MemberEvent(
                telegram_id=user.id,
                full_name=full_name,
                joined_at=now_utc,  # offset-aware
                chat_id=chat.id
            )
            db.add(rec)
            await db.flush()
            # update hourly stats if needed
            # await incr_hourly_join(db, chat.id, now_utc)  # uncomment if using hourly stats
            await db.commit()

        # ------------------------
        # Leave detected
        # ------------------------
        elif (old_status in joined_states) and (new_status in left_states):
            stmt = select(MemberEvent).where(
                MemberEvent.telegram_id == user.id,
                MemberEvent.chat_id == chat.id,
                MemberEvent.left_at == None
            ).order_by(MemberEvent.joined_at.desc())
            q = await db.execute(stmt)
            rec = q.scalar_one_or_none()
            if rec:
                rec.left_at = now_utc  # offset-aware
#bu bot bahodirov rozimurod tomonidan ishlab chiqilgan
                # Make joined_at offset-aware if naive
                joined = rec.joined_at
                if joined.tzinfo is None:
                    joined = joined.replace(tzinfo=timezone.utc)

                rec.duration_seconds = int((rec.left_at - joined).total_seconds())
                await db.commit()

# Command handlers
async def cmd_setowner(message: Message):
    """
    In a group: admin runs /setowner
    This sets the message.from_user.id as the owner for this chat.
    """
    chat = message.chat
    user = message.from_user
    # allow only group chats
    if chat.type not in ("group", "supergroup"):
        await message.reply("Bu komanda guruh ichida ishlaydi.")
        return

    # Check user is admin in group — quick approach: try get_chat_member
    bot = message.bot
    try:
        member = await bot.get_chat_member(chat.id, user.id)
        if not (member.is_chat_admin() or member.is_chat_creator()):
            await message.reply("Faqat guruh adminlari bu komandani ishlata oladi.")
            return
    except Exception:
        await message.reply("Adminligini tekshirishda xato bo'ldi.")
        return

    async with AsyncSessionLocal() as db:
        # upsert ReportOwner
        stmt = select(ReportOwner).where(ReportOwner.chat_id == chat.id)
        r = (await db.execute(stmt)).scalar_one_or_none()
        if r:
            r.owner_id = user.id
        else:
            ro = ReportOwner(chat_id=chat.id, owner_id=user.id)
            db.add(ro)
        await db.commit()
    await message.reply("✅ Siz ushbu guruh uchun hisobot oluvchi (owner) sifatida belgilandingiz.")

async def cmd_getowner(message: Message):
    chat = message.chat
    async with AsyncSessionLocal() as db:
        stmt = select(ReportOwner).where(ReportOwner.chat_id == chat.id)
        r = (await db.execute(stmt)).scalar_one_or_none()
        if r:
            await message.reply(f"🔔 Hisobot oluvchi: <a href='tg://user?id={r.owner_id}'>user</a> (id: {r.owner_id})")
        else:
            await message.reply("Hisobot oluvchi (owner) hali belgilanmagan. /setowner bilan o'zingizni belgilang.")

async def start_bot():
    # init db
    await init_db()

    bot = Bot(token=BOT_TOKEN, parse_mode="HTML")
    dp = Dispatcher()

    # register handlers
    dp.chat_member.register(handle_chat_member)
    dp.message.register(cmd_setowner, Command(commands=["setowner"]))
    dp.message.register(cmd_getowner, Command(commands=["getowner"]))

    # background tasks
    asyncio.create_task(hourly_worker())
    asyncio.create_task(daily_report_worker(bot))

    print("Bot started. Polling...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(start_bot())
    except (KeyboardInterrupt, SystemExit):
        print("Shutting down...")
