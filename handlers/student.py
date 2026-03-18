from aiogram import Router, F, Bot
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, ReplyKeyboardRemove, CallbackQuery
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from sqlalchemy.future import select
from sqlalchemy import update
import os
import asyncio
import time
import json
import random

from database.engine import AsyncSessionLocal
from database.models import User, Homework, Submission
from services.gemini_service import analyze_submission

router = Router()
ADMIN_ID = int(os.getenv("ADMIN_ID", 0))

class Registration(StatesGroup):
    waiting_for_name = State()
    waiting_for_phone = State()

class HomeworkSubmission(StatesGroup):
    waiting_for_code = State()

CONTACT_KB = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="Share Contact", request_contact=True)]],
    resize_keyboard=True
)

STUDENT_KB = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="🚀 Check Homework")],
        [KeyboardButton(text="❌ Cancel Action")]
    ],
    resize_keyboard=True
)

STUDENT_DONE_KB = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="✅ Submit Homework")],
        [KeyboardButton(text="❌ Cancel Action")]
    ],
    resize_keyboard=True
)



@router.message(F.text == "❌ Cancel Action")
@router.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state is None:
        await message.answer("Nothing to cancel.", reply_markup=STUDENT_KB)
        return
    await state.clear()
    
    await message.answer("Action canceled. You can start over.", reply_markup=STUDENT_KB)

@router.message(CommandStart())
async def student_start(message: Message, state: FSMContext):
    if message.from_user.id == ADMIN_ID:
        return # Let admin handler take this
        
    async with AsyncSessionLocal() as session:
        user_query = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
        user = user_query.scalars().first()
        
    if user:
        await message.answer("Welcome back! Use the menu below to interact.", reply_markup=STUDENT_KB)
    else:
        await message.answer("Welcome to the Homework Bot! Please enter your full name:", reply_markup=ReplyKeyboardRemove())
        await state.set_state(Registration.waiting_for_name)

@router.message(Registration.waiting_for_name, F.text)
async def process_name(message: Message, state: FSMContext):
    await state.update_data(full_name=message.text)
    await message.answer(
        "Great! Now please share your phone number using the button below, or type it:",
        reply_markup=CONTACT_KB
    )
    await state.set_state(Registration.waiting_for_phone)

@router.message(Registration.waiting_for_phone)
async def process_phone(message: Message, state: FSMContext):
    phone = message.contact.phone_number if message.contact else message.text
    data = await state.get_data()
    full_name = data.get("full_name")
    
    async with AsyncSessionLocal() as session:
        new_user = User(
            telegram_id=message.from_user.id,
            full_name=full_name,
            phone=phone,
            role="student"
        )
        session.add(new_user)
        await session.commit()
        
    await message.answer(
        f"Registration complete, {full_name}!\n"
        "You can now use the menu to check for homework.",
        reply_markup=STUDENT_KB
    )
    await state.clear()

@router.message(F.text == "🚀 Check Homework")
@router.message(Command("hw"))
async def check_homework(message: Message, state: FSMContext):
    if message.from_user.id == ADMIN_ID: return
    
    async with AsyncSessionLocal() as session:
        hw_query = await session.execute(select(Homework).where(Homework.is_active == True).order_by(Homework.id.desc()))
        active_hws = hw_query.scalars().all()
        
        if not active_hws:
            await message.answer("There are no active homeworks at the moment.", reply_markup=STUDENT_KB)
            return
            
        from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
        kb = []
        for hw in active_hws:
            title = (hw.title or "Untitled")[:30]
            kb.append([InlineKeyboardButton(text=f"📝 {title}", callback_data=f"studenthw_{hw.id}")])
            
        markup = InlineKeyboardMarkup(inline_keyboard=kb)
        await message.answer("Please select the homework you want to submit for:", reply_markup=markup)

@router.callback_query(F.data.startswith("studenthw_"))
async def student_hw_callback(callback: CallbackQuery, state: FSMContext):
    hw_id = int(callback.data.split("_")[1])
    
    async with AsyncSessionLocal() as session:
        hw_query = await session.execute(select(Homework).where(Homework.id == hw_id))
        hw = hw_query.scalars().first()
        
        if not hw or not hw.is_active:
            await callback.answer("This homework is no longer available.")
            return
            
        await callback.message.edit_text(
            f"**Selected:** {hw.title or 'Untitled'}\n\n"
            f"**Task:**\n{hw.description}\n\n"
            "Please send me your complete code or text solution.\n\n"
            "*(If you have a lot of code, you can paste it all or upload a file. "
            "When you are completely finished, press **✅ Submit Homework**.)*"
        )
        
        # Send a dummy message to show the new keyboard
        await callback.message.answer("Awaiting your code...", reply_markup=STUDENT_DONE_KB)
        await state.update_data(hw_id=hw.id, hw_description=hw.description, submission_code="")
        await state.set_state(HomeworkSubmission.waiting_for_code)

@router.message(HomeworkSubmission.waiting_for_code, F.text == "✅ Submit Homework")
async def finish_code_submission(message: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    code_text = data.get("submission_code", "").strip()
    hw_id = data.get("hw_id")
    hw_description = data.get("hw_description")
    
    if len(code_text) < 10:
        await message.answer("Your submission is very short. Please send your full code before clicking Submit.")
        return

    await message.answer("Submission received! AI is analyzing your code. Please wait a few seconds...", reply_markup=ReplyKeyboardRemove())
    
    # Analyze with Gemini
    result = await analyze_submission(hw_description, code_text)
    final_score = result.get("final_score", 0)
    analysis = result.get("analysis", "No analysis available")
    
    # Save submission
    async with AsyncSessionLocal() as session:
        user_query = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
        user = user_query.scalars().first()
        
        new_submission = Submission(
            user_id=user.id,
            homework_id=hw_id,
            code_text=code_text,
            ai_score=final_score,
            final_analysis=analysis,
            status="completed"
        )
        session.add(new_submission)
        await session.flush() 
        submission_id = new_submission.id
        await session.commit()
    
    # Notify Student
    await bot.send_message(
        message.chat.id,
        f"**Final Evaluation:**\n"
        f"⭐️ Score: {final_score}/5\n\n"
        f"📝 AI Analysis:\n{analysis}\n",
        reply_markup=STUDENT_KB
    )
    
    # Notify Admin
    try:
        admin_msg = (
            f"🔔 **New Homework Evaluated**\n\n"
            f"👤 Student: {user.full_name} ({user.phone})\n"
            f"⭐️ Score: {final_score}/5\n\n"
            f"Check database or 'Manage Homeworks -> View Results' for full details."
        )
        await bot.send_message(ADMIN_ID, admin_msg)
    except Exception as e:
        print(f"Failed to notify admin: {e}")
        
    await state.clear()


@router.message(HomeworkSubmission.waiting_for_code, F.text | F.document)
async def process_code_submission(message: Message, state: FSMContext, bot: Bot):
    # This just collects data until 'Submit Homework' is pressed.
    hw_text = ""
    if message.document:
        if message.document.file_size > 50000:
            await message.answer("File is too large. Please send a smaller text file.")
            return
        
        file_id = message.document.file_id
        file = await bot.get_file(file_id)
        downloaded_file = await bot.download_file(file.file_path)
        hw_text = downloaded_file.read().decode('utf-8')
    else:
        if message.text != "✅ Submit Homework":
            hw_text = message.text

    if hw_text:
        data = await state.get_data()
        current_code = data.get("submission_code", "")
        new_code = current_code + "\n\n" + hw_text if current_code else hw_text
        await state.update_data(submission_code=new_code)
        await message.answer("Received part of your code. Keep sending or press **✅ Submit Homework** when finished.")



