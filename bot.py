import asyncio
import sqlite3
import re
import os
from datetime import datetime, timezone, timedelta
from aiohttp import web
from aiogram import Bot, Dispatcher
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

TOKEN = os.getenv("BOT_TOKEN")

bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

conn = sqlite3.connect("tasks.db")
cur = conn.cursor()
cur.execute("CREATE TABLE IF NOT EXISTS constant_tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, text TEXT, weekday INTEGER, time TEXT)")
cur.execute("CREATE TABLE IF NOT EXISTS deadline_tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, chat_id INTEGER, text TEXT, end_date TEXT, time TEXT, per_day INTEGER)")
cur.execute("CREATE TABLE IF NOT EXISTS sent_log (task_id INTEGER, task_type TEXT, sent_date TEXT, sent_time TEXT)")
conn.commit()

WEEKDAYS = ["Понедельник","Вторник","Среда","Четверг","Пятница","Суббота","Воскресенье"]

class AddConstant(StatesGroup):
    text = State(); weekday = State(); time = State()

class AddDeadline(StatesGroup):
    text = State(); end_date = State(); time = State(); per_day = State()

def valid_time(s): return re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", s)
def valid_date(s):
    try: datetime.strptime(s, "%Y-%m-%d"); return True
    except: return False

@dp.message(Command("start"))
async def start(m: Message):
    await m.answer("Привет! 📅\n/add_const — постоянная задача\n/add_deadline — до срока\n/list — список\n/del <id> — удалить")

@dp.message(Command("add_const"))
async def add_const(m: Message, state: FSMContext):
    await state.set_state(AddConstant.text)
    await m.answer("Текст задачи:")

@dp.message(AddConstant.text)
async def c_text(m: Message, state: FSMContext):
    await state.update_data(text=m.text); await state.set_state(AddConstant.weekday)
    await m.answer("День недели цифрой (0=Пн ... 6=Вс):")

@dp.message(AddConstant.weekday)
async def c_wd(m: Message, state: FSMContext):
    try: wd = int(m.text); assert 0 <= wd <= 6
    except: await m.answer("Число 0-6:"); return
    await state.update_data(weekday=wd); await state.set_state(AddConstant.time)
    await m.answer("Время ЧЧ:ММ:")

@dp.message(AddConstant.time)
async def c_time(m: Message, state: FSMContext):
    if not valid_time(m.text): await m.answer("Формат ЧЧ:ММ:"); return
    d = await state.get_data()
    cur.execute("INSERT INTO constant_tasks (chat_id,text,weekday,time) VALUES (?,?,?,?)",(m.chat.id,d["text"],d["weekday"],m.text)); conn.commit()
    await state.clear(); await m.answer(f"✅ {d['text']} — {WEEKDAYS[d['weekday']]} {m.text}")

@dp.message(Command("add_deadline"))
async def add_dl(m: Message, state: FSMContext):
    await state.set_state(AddDeadline.text); await m.answer("Текст задачи:")

@dp.message(AddDeadline.text)
async def d_text(m: Message, state: FSMContext):
    await state.update_data(text=m.text); await state.set_state(AddDeadline.end_date)
    await m.answer("Дата окончания ГГГГ-ММ-ДД:")

@dp.message(AddDeadline.end_date)
async def d_date(m: Message, state: FSMContext):
    if not valid_date(m.text): await m.answer("Формат ГГГГ-ММ-ДД:"); return
    await state.update_data(end_date=m.text); await state.set_state(AddDeadline.time)
    await m.answer("Время ЧЧ:ММ:")

@dp.message(AddDeadline.time)
async def d_time(m: Message, state: FSMContext):
    if not valid_time(m.text): await m.answer("Формат ЧЧ:ММ:"); return
    await state.update_data(time=m.text); await state.set_state(AddDeadline.per_day)
    await m.answer("Сколько раз в день (1-10):")

@dp.message(AddDeadline.per_day)
async def d_pd(m: Message, state: FSMContext):
    try: n = int(m.text); assert 1 <= n <= 10
    except: await m.answer("Число 1-10:"); return
    d = await state.get_data()
    cur.execute("INSERT INTO deadline_tasks (chat_id,text,end_date,time,per_day) VALUES (?,?,?,?,?)",(m.chat.id,d["text"],d["end_date"],d["time"],n)); conn.commit()
    await state.clear(); await m.answer(f"✅ {d['text']} до {d['end_date']} в {d['time']} ({n} раз/день)")

@dp.message(Command("list"))
async def lst(m: Message):
    cur.execute("SELECT id,text,weekday,time FROM constant_tasks WHERE chat_id=?",(m.chat.id,))
    cs = cur.fetchall()
    cur.execute("SELECT id,text,end_date,time,per_day FROM deadline_tasks WHERE chat_id=?",(m.chat.id,))
    ds = cur.fetchall()
    t = "🔁 Постоянные:\n" + ("\n".join(f"#{i} {x} ({WEEKDAYS[w]} {tm})" for i,x,w,tm in cs) if cs else "нет")
    t += "\n\n⏳ До срока:\n" + ("\n".join(f"#{i} {x} (до {e}, {tm}, {p}/день)" for i,x,e,tm,p in ds) if ds else "нет")
    await m.answer(t)

@dp.message(Command("del"))
async def dele(m: Message):
    p = m.text.split()
    if len(p)<2 or not p[1].isdigit(): await m.answer("/del <id>"); return
    i = int(p[1])
    cur.execute("DELETE FROM constant_tasks WHERE id=? AND chat_id=?",(i,m.chat.id))
    cur.execute("DELETE FROM deadline_tasks WHERE id=? AND chat_id=?",(i,m.chat.id)); conn.commit()
    await m.answer(f"Удалено #{i}")

async def scheduler():
    while True:
        now = datetime.now(timezone(timedelta(hours=3)))
        today = now.strftime("%Y-%m-%d"); ct = now.strftime("%H:%M"); wd = now.weekday()
        cur.execute("SELECT id,chat_id,text,time FROM constant_tasks WHERE weekday=?",(wd,))
        for i,c,x,tm in cur.fetchall():
            if tm == ct:
                cur.execute("SELECT 1 FROM sent_log WHERE task_id=? AND task_type='const' AND sent_date=? AND sent_time=?",(i,today,ct))
                if not cur.fetchone():
                    await bot.send_message(c,f"🔔 {x}")
                    cur.execute("INSERT INTO sent_log VALUES (?,?,?,?)",(i,'const',today,ct)); conn.commit()
        cur.execute("SELECT id,chat_id,text,end_date,time,per_day FROM deadline_tasks")
        for i,c,x,e,tm,pd in cur.fetchall():
            if today > e or tm != ct: continue
            cur.execute("SELECT COUNT(*) FROM sent_log WHERE task_id=? AND task_type='deadline' AND sent_date=?",(i,today))
            if cur.fetchone()[0] < pd:
                cur.execute("SELECT 1 FROM sent_log WHERE task_id=? AND task_type='deadline' AND sent_date=? AND sent_time=?",(i,today,ct))
                if not cur.fetchone():
                    await bot.send_message(c,f"⏰ {x} (до {e})")
                    cur.execute("INSERT INTO sent_log VALUES (?,?,?,?)",(i,'deadline',today,ct)); conn.commit()
        await asyncio.sleep(60)

# --- веб-сервер для Render ---
async def handle(request):
    return web.Response(text="Bot is alive")

async def web_server():
    app = web.Application()
    app.router.add_get("/", handle)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

async def main():
    asyncio.create_task(scheduler())
    asyncio.create_task(web_server())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
