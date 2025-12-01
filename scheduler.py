# scheduler.py
import asyncio
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import select, func
from database import AsyncSessionLocal
from models import HourlyStat, MemberEvent, DailyReportLog, ReportOwner
from config import TIMEZONE


TZ = ZoneInfo(TIMEZONE)
#bu bot bahodirov rozimurod tomonidan ishlab chiqilgan
async def incr_hourly_join(db_session, chat_id: int, when_utc):
    """
    Increment or create HourlyStat row for the given chat and hour.
    when_utc: timezone-aware UTC datetime
    Hour is stored as UTC datetime representing the start of that local hour converted to UTC.
    """
    # convert UTC to local timezone
    local = when_utc.astimezone(TZ)  # TZ global: ZoneInfo(TIMEZONE)
    
    # soat boshini olish
    hour_local_start = local.replace(minute=0, second=0, microsecond=0)
    
    # UTC ga qaytarish (DB da UTC saqlaymiz)
    hour_utc_start = hour_local_start.astimezone(timezone.utc)

    # DB da shu soat mavjudligini tekshirish
    q = select(HourlyStat).where(
        HourlyStat.chat_id == chat_id,
        HourlyStat.hour_start == hour_utc_start
    )
    res = (await db_session.execute(q)).scalar_one_or_none()
    
    if res:
        res.joins = (res.joins or 0) + 1  # mavjud bo'lsa +1
    else:
        hs = HourlyStat(chat_id=chat_id, hour_start=hour_utc_start, joins=1)
        db_session.add(hs)
    
    await db_session.flush()

async def hourly_worker():
    """
    Placeholder hourly worker (not strictly required; joins increment on-the-fly).
    Kept for future use such as aggregation or cleanup.
    """
    while True:
        now = datetime.now(timezone.utc)
        next_hour = (now.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1))
        wait = (next_hour - now).total_seconds()
        await asyncio.sleep(wait)
        # nothing now; loop continues

async def daily_report_worker(bot):
    """
    Run daily at 23:59 local TIMEZONE. For each chat in DB, compute today's stats and
    send the text report to the chat owner (if set), otherwise send to the chat itself.
    """
    while True:
        now_utc = datetime.now(timezone.utc)
        local_now = now_utc.astimezone(TZ)
        target_local = local_now.replace(hour=23, minute=59, second=0, microsecond=0)
        if local_now >= target_local:
            target_local = target_local + timedelta(days=1)
        target_utc = target_local.astimezone(timezone.utc)
        wait = (target_utc - now_utc).total_seconds()
        await asyncio.sleep(wait)

        # compute start/end of that local day in UTC
        report_date_local = (target_local.date())  # the date that just ended (we wake at 23:59 of that date)
        start_local_dt = datetime(report_date_local.year, report_date_local.month, report_date_local.day, 0, 0, tzinfo=TZ)
        end_local_dt = start_local_dt + timedelta(days=1)
        start_utc = start_local_dt.astimezone(timezone.utc)
        end_utc = end_local_dt.astimezone(timezone.utc)

        async with AsyncSessionLocal() as db:
            # find distinct chat_ids from MemberEvent table
            rows = await db.execute(select(func.distinct(MemberEvent.chat_id)))
            chat_ids = [r[0] for r in rows.fetchall()]

            for chat_id in chat_ids:
                # total joins today
                q_join = select(func.count()).where(
                    MemberEvent.chat_id == chat_id,
                    MemberEvent.joined_at >= start_utc,
                    MemberEvent.joined_at < end_utc
                )
                joins_count = (await db.execute(q_join)).scalar_one() or 0

                # hourly stats in interval
                q_hours = select(HourlyStat).where(
                    HourlyStat.chat_id == chat_id,
                    HourlyStat.hour_start >= start_utc,
                    HourlyStat.hour_start < end_utc
                )
                hour_rows = (await db.execute(q_hours)).scalars().all()
                if hour_rows:
                    max_hour = max(hour_rows, key=lambda r: r.joins)
                    min_hour = min(hour_rows, key=lambda r: r.joins)
                else:
                    max_hour = None
                    min_hour = None

                # left count today
                q_left = select(func.count()).where(
                    MemberEvent.chat_id == chat_id,
                    MemberEvent.left_at >= start_utc,
                    MemberEvent.left_at < end_utc
                )
                left_count = (await db.execute(q_left)).scalar_one() or 0

                # still in group (left_at is null)
                q_still = select(func.count()).where(
                    MemberEvent.chat_id == chat_id,
                    MemberEvent.left_at == None
                )
                still_count = (await db.execute(q_still)).scalar_one() or 0

                # Compose report text using local times
                lines = []
                lines.append(f"📊 Kunlik hisobot ({report_date_local.isoformat()}):")
                lines.append(f"➡️ Bugun guruhga qo‘shilganlar: {joins_count} ta")

                if max_hour:
                    local_h = max_hour.hour_start.astimezone(TZ)
                    lines.append(f"🔼 Eng ko‘p qo‘shilgan soat: {local_h.hour:02d}:00 — {max_hour.joins} ta")
                else:
                    lines.append("🔼 Eng ko‘p qo‘shilgan soat: ma'lumot yo‘q")

                if min_hour:
                    local_h2 = min_hour.hour_start.astimezone(TZ)
                    lines.append(f"🔽 Eng kam qo‘shilgan soat: {local_h2.hour:02d}:00 — {min_hour.joins} ta")
                else:
                    lines.append("🔽 Eng kam qo‘shilgan soat: ma'lumot yo‘q")

                lines.append(f"↩️ Guruhdan chiqqanlar soni: {left_count} ta")
                lines.append(f"👥 Hozir guruhda bo‘lganlar (DB bo‘yicha): {still_count} ta")

                report_text = "\n".join(lines)

                # find owner for this chat
                q_owner = await db.execute(select(ReportOwner).where(ReportOwner.chat_id == chat_id))
                owner = q_owner.scalar_one_or_none()
                target = owner.owner_id if owner else chat_id

                try:
                    await bot.send_message(target, report_text)
                except Exception:
                    # ignore send errors, but continue
                    pass

                # Save report
                log = DailyReportLog(chat_id=chat_id, date=start_utc, report_text=report_text)
                db.add(log)

            await db.commit()
