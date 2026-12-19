import asyncio
import sqlite3
import re
from datetime import datetime
from aiogram import Bot, Dispatcher, F
from aiogram.filters import Command
from aiogram.types import Message
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

TOKEN = "8259297544:AAETUZgCWDPNKy2jDBISE3vIdCq96HHjZNY"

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
