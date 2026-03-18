from aiogram import Router, F, Bot
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, ReplyKeyboardMarkup, KeyboardButton, InlineKeyboardMarkup, InlineKeyboardButton, CallbackQuery, ReplyKeyboardRemove
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import StatesGroup, State
from sqlalchemy.future import select
from sqlalchemy import update, delete
import os
import datetime

from database.engine import AsyncSessionLocal
from database.models import User, Homework, Submission, HomeworkQuestion
# from services.gemini_service import * (not needed here anymore since we don't generate questions)
router = Router()
ADMIN_ID = int(os.getenv("ADMIN_ID", 0))

class AdminStates(StatesGroup):
    waiting_for_homework_title = State()
    waiting_for_homework_description = State()
    waiting_for_update_title = State()
    waiting_for_update_desc = State()
    waiting_for_update_q = State()

ADMIN_KB = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="📝 Create Homework"), KeyboardButton(text="🗂 Manage Homeworks")],
        [KeyboardButton(text="🛑 Stop Checking")]
    ],
    resize_keyboard=True
)

ADMIN_CANCEL_KB = ReplyKeyboardMarkup(
    keyboard=[[KeyboardButton(text="❌ Cancel")]],
    resize_keyboard=True
)

ADMIN_DONE_KB = ReplyKeyboardMarkup(
    keyboard=[
        [KeyboardButton(text="✅ Done Sending")],
        [KeyboardButton(text="❌ Cancel")]
    ],
    resize_keyboard=True
)

@router.message(F.text == "❌ Cancel", F.from_user.id == ADMIN_ID)
@router.message(Command("cancel"), F.from_user.id == ADMIN_ID)
async def admin_cancel_handler(message: Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state is None:
        await message.answer("Nothing to cancel.", reply_markup=ADMIN_KB)
        return
    await state.clear()
    await message.answer("Action canceled. Returning to main menu.", reply_markup=ADMIN_KB)

@router.message(CommandStart(), F.from_user.id == ADMIN_ID)
async def admin_start(message: Message):
    async with AsyncSessionLocal() as session:
        user_query = await session.execute(select(User).where(User.telegram_id == message.from_user.id))
        user = user_query.scalars().first()
        
        if not user:
            new_admin = User(
                telegram_id=message.from_user.id,
                full_name=message.from_user.full_name or "Admin",
                phone="Admin",
                role="admin"
            )
            session.add(new_admin)
            await session.commit()
    
    await message.answer("Hello Admin! Welcome to the control panel.", reply_markup=ADMIN_KB)

@router.message(F.text == "📝 Create Homework", F.from_user.id == ADMIN_ID)
@router.message(Command("new_hw"), F.from_user.id == ADMIN_ID)
async def admin_new_hw_prompt(message: Message, state: FSMContext):
    await message.answer(
        "Please send the TITLE for the new homework.\n",
        reply_markup=ADMIN_CANCEL_KB
    )
    await state.set_state(AdminStates.waiting_for_homework_title)

@router.message(AdminStates.waiting_for_homework_title, F.from_user.id == ADMIN_ID, F.text)
async def admin_new_hw_title(message: Message, state: FSMContext):
    await state.update_data(hw_title=message.text, hw_description="")
    await message.answer(
        "Great! Now please send the complete DESCRIPTION (the task text) for the homework.\n\n"
        "*(If you have a long text, you can paste it all, or upload a file. "
        "When you are completely finished, press **✅ Done Sending**.)*", 
        reply_markup=ADMIN_DONE_KB
    )
    await state.set_state(AdminStates.waiting_for_homework_description)

@router.message(AdminStates.waiting_for_homework_description, F.from_user.id == ADMIN_ID, F.text == "✅ Done Sending")
async def admin_save_new_hw(message: Message, state: FSMContext):
    data = await state.get_data()
    hw_text = data.get("hw_description", "").strip()
    title = data.get("hw_title")
    
    if len(hw_text) < 10:
        await message.answer("The total homework description seems too short. Please send more text before clicking Done.")
        return
        
    await message.answer("Saving homework and generating AI questions... Please wait.", reply_markup=ReplyKeyboardRemove())
    
    async with AsyncSessionLocal() as session:
        # Deactivate previous ones to ensure only one is active at a time initially
        await session.execute(
            update(Homework).where(Homework.is_active == True).values(is_active=False)
        )
        
        # Add new
        new_hw = Homework(title=title, description=hw_text, is_active=True)
        session.add(new_hw)
        await session.commit()
        
    await message.answer(f"Success! '{title}' has been saved and is active.", reply_markup=ADMIN_KB)
    await state.clear()


@router.message(AdminStates.waiting_for_homework_description, F.from_user.id == ADMIN_ID, F.text | F.document)
async def admin_collect_new_hw_desc(message: Message, state: FSMContext, bot: Bot):
    # This just collects data until 'Done Sending' is pressed.
    hw_text = ""
    if message.document:
        if message.document.file_size > 100000:
            await message.answer("File is too large. Please send a smaller text file.")
            return
        
        file_id = message.document.file_id
        file = await bot.get_file(file_id)
        downloaded_file = await bot.download_file(file.file_path)
        hw_text = downloaded_file.read().decode('utf-8')
    else:
        if message.text != "✅ Done Sending":
            hw_text = message.text

    if hw_text:
        data = await state.get_data()
        current_desc = data.get("hw_description", "")
        new_desc = current_desc + "\n\n" + hw_text if current_desc else hw_text
        await state.update_data(hw_description=new_desc)
        await message.answer("Received part of description. Keep sending or press **✅ Done Sending** when finished.")

@router.message(F.text == "🛑 Stop Checking", F.from_user.id == ADMIN_ID)
async def admin_stop_checking(message: Message):
    async with AsyncSessionLocal() as session:
        await session.execute(
            update(Homework).where(Homework.is_active == True).values(is_active=False)
        )
        await session.commit()
    await message.answer("🛑 All homework assessments have been stopped! No homework is currently active.")

@router.message(F.text == "🗂 Manage Homeworks", F.from_user.id == ADMIN_ID)
@router.message(Command("hw_list"), F.from_user.id == ADMIN_ID)
async def admin_manage_hws(message: Message):
    async with AsyncSessionLocal() as session:
        hw_query = await session.execute(select(Homework).order_by(Homework.id.desc()).limit(10))
        hws = hw_query.scalars().all()
        
    if not hws:
        await message.answer("There are no homeworks yet.")
        return
        
    kb = []
    for hw in hws:
        status_emoji = "✅" if hw.is_active else "❌"
        # Truncate title if extremely long
        title = (hw.title or "Untitled")[:30]
        kb.append([InlineKeyboardButton(text=f"{status_emoji} {title}", callback_data=f"hw_{hw.id}")])
        
    markup = InlineKeyboardMarkup(inline_keyboard=kb)
    await message.answer("Select a homework to manage it:", reply_markup=markup)

@router.callback_query(F.data.startswith("hw_"), F.from_user.id == ADMIN_ID)
async def admin_hw_callback(callback: CallbackQuery):
    hw_id = int(callback.data.split("_")[1])
    
    async with AsyncSessionLocal() as session:
        hw_query = await session.execute(select(Homework).where(Homework.id == hw_id))
        hw = hw_query.scalars().first()
        
        if not hw:
            await callback.answer("Homework not found.")
            return
            
        status = "Active" if hw.is_active else "Inactive"
        action_btn_text = "Deactivate" if hw.is_active else "Activate"
        action_data = f"togglehw_{hw.id}"
        
        desc = hw.description[:300] + "..." if len(hw.description) > 300 else hw.description
        
        text = f"**{hw.title or 'Untitled'}**\nStatus: {status}\n\nTask:\n{desc}"
        
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text=action_btn_text, callback_data=action_data)],
            [InlineKeyboardButton(text="👥 View Results", callback_data=f"viewresults_{hw.id}")],
            [InlineKeyboardButton(text="✏️ Update Title", callback_data=f"updatetitle_{hw.id}"),
             InlineKeyboardButton(text="✏️ Update Desc", callback_data=f"updatedesc_{hw.id}")],
            [InlineKeyboardButton(text="🗑 Delete", callback_data=f"deletehw_{hw.id}")],
            [InlineKeyboardButton(text="🔙 Back to List", callback_data="back_hw_list")]
        ])
        
        await callback.message.edit_text(text, reply_markup=markup)
        
@router.callback_query(F.data == "back_hw_list", F.from_user.id == ADMIN_ID)
async def admin_hw_back_callback(callback: CallbackQuery):
    # Basically resend list
    async with AsyncSessionLocal() as session:
        hw_query = await session.execute(select(Homework).order_by(Homework.id.desc()).limit(10))
        hws = hw_query.scalars().all()
        
    kb = []
    for hw in hws:
        status_emoji = "✅" if hw.is_active else "❌"
        title = (hw.title or "Untitled")[:30]
        kb.append([InlineKeyboardButton(text=f"{status_emoji} {title}", callback_data=f"hw_{hw.id}")])
        
    markup = InlineKeyboardMarkup(inline_keyboard=kb)
    await callback.message.edit_text("Select a homework to manage it:", reply_markup=markup)

@router.callback_query(F.data.startswith("togglehw_"), F.from_user.id == ADMIN_ID)
async def admin_toggle_hw(callback: CallbackQuery):
    hw_id = int(callback.data.split("_")[1])
    
    async with AsyncSessionLocal() as session:
        hw_query = await session.execute(select(Homework).where(Homework.id == hw_id))
        hw = hw_query.scalars().first()
        if hw:
            if not hw.is_active:
                await session.execute(update(Homework).where(Homework.is_active == True).values(is_active=False))
            
            hw.is_active = not hw.is_active
            await session.commit()
            
    await callback.answer("Status changed!")
    await admin_hw_callback(callback)

@router.callback_query(F.data.startswith("deletehw_"), F.from_user.id == ADMIN_ID)
async def admin_delete_hw(callback: CallbackQuery):
    hw_id = int(callback.data.split("_")[1])
    
    async with AsyncSessionLocal() as session:
        hw_query = await session.execute(select(Homework).where(Homework.id == hw_id))
        hw = hw_query.scalars().first()
        if hw:
            await session.execute(delete(Submission).where(Submission.homework_id == hw_id))
            await session.execute(delete(HomeworkQuestion).where(HomeworkQuestion.homework_id == hw_id))
            await session.delete(hw)
            await session.commit()
            
    await callback.answer("Deleted!")
    await admin_hw_back_callback(callback)

# ---- UPDATING HOMEWORK FIELDS ----

@router.callback_query(F.data.startswith("updatetitle_"), F.from_user.id == ADMIN_ID)
async def admin_update_title_prompt(callback: CallbackQuery, state: FSMContext):
    hw_id = int(callback.data.split("_")[1])
    await state.update_data(update_hw_id=hw_id)
    await callback.message.answer("Please send the NEW TITLE for this homework.", reply_markup=ADMIN_CANCEL_KB)
    await state.set_state(AdminStates.waiting_for_update_title)

@router.message(AdminStates.waiting_for_update_title, F.from_user.id == ADMIN_ID, F.text)
async def admin_update_title_save(message: Message, state: FSMContext):
    data = await state.get_data()
    hw_id = data.get("update_hw_id")
    
    async with AsyncSessionLocal() as session:
        await session.execute(update(Homework).where(Homework.id == hw_id).values(title=message.text))
        await session.commit()
        
    await message.answer("Homework title updated!", reply_markup=ADMIN_KB)
    await state.clear()

@router.callback_query(F.data.startswith("updatedesc_"), F.from_user.id == ADMIN_ID)
async def admin_update_desc_prompt(callback: CallbackQuery, state: FSMContext):
    hw_id = int(callback.data.split("_")[1])
    await state.update_data(update_hw_id=hw_id, update_hw_desc="")
    await callback.message.answer(
        "Please send the NEW DESCRIPTION for this homework.\n\n"
        "*(You can send multiple messages or upload files. Press **✅ Done Sending** when finished.)*", 
        reply_markup=ADMIN_DONE_KB
    )
    await state.set_state(AdminStates.waiting_for_update_desc)

@router.message(AdminStates.waiting_for_update_desc, F.from_user.id == ADMIN_ID, F.text == "✅ Done Sending")
async def admin_update_desc_save(message: Message, state: FSMContext):
    data = await state.get_data()
    hw_id = data.get("update_hw_id")
    hw_text = data.get("update_hw_desc", "").strip()
    
    if len(hw_text) < 10:
        await message.answer("The homework description seems too short. Please send more text before clicking Done.")
        return

    async with AsyncSessionLocal() as session:
        await session.execute(update(Homework).where(Homework.id == hw_id).values(description=hw_text))
        await session.commit()
        
    await message.answer("Homework description updated!", reply_markup=ADMIN_KB)
    await state.clear()


@router.message(AdminStates.waiting_for_update_desc, F.from_user.id == ADMIN_ID, F.text | F.document)
async def admin_collect_update_desc(message: Message, state: FSMContext, bot: Bot):
    hw_text = ""
    if message.document:
        if message.document.file_size > 100000:
            await message.answer("File is too large. Please send a smaller text file.")
            return
        
        file_id = message.document.file_id
        file = await bot.get_file(file_id)
        downloaded_file = await bot.download_file(file.file_path)
        hw_text = downloaded_file.read().decode('utf-8')
    else:
        if message.text != "✅ Done Sending":
            hw_text = message.text

    if hw_text:
        data = await state.get_data()
        current_desc = data.get("update_hw_desc", "")
        new_desc = current_desc + "\n\n" + hw_text if current_desc else hw_text
        await state.update_data(update_hw_desc=new_desc)
        await message.answer("Received part of description. Keep sending or press **✅ Done Sending** when finished.")

# ---- RESULTS MANAGEMENT ----

@router.callback_query(F.data.startswith("viewresults_"), F.from_user.id == ADMIN_ID)
async def admin_view_results(callback: CallbackQuery):
    hw_id = int(callback.data.split("_")[1])
    
    async with AsyncSessionLocal() as session:
        submissions_query = await session.execute(
            select(Submission, User)
            .join(User, Submission.user_id == User.id)
            .where(Submission.homework_id == hw_id)
            .order_by(Submission.id.desc())
        )
        records = submissions_query.all()
        
    if not records:
        await callback.answer("No submissions found for this homework.")
        return
        
    kb = []
    for sub, user in records:
        score_text = f"{sub.ai_score}/5" if sub.ai_score is not None else "Pending"
        btn_text = f"👤 {user.full_name} | Score: {score_text}"
        kb.append([InlineKeyboardButton(text=btn_text, callback_data=f"studentres_{sub.id}")])
        
    kb.append([InlineKeyboardButton(text="🔙 Back to Homework", callback_data=f"hw_{hw_id}")])
    markup = InlineKeyboardMarkup(inline_keyboard=kb)
    
    await callback.message.edit_text(f"Submissions for Homework ID {hw_id}. Select to view details:", reply_markup=markup)

@router.callback_query(F.data.startswith("studentres_"), F.from_user.id == ADMIN_ID)
async def admin_view_student_result(callback: CallbackQuery):
    sub_id = int(callback.data.split("_")[1])
    
    async with AsyncSessionLocal() as session:
        sub_query = await session.execute(
            select(Submission, User).join(User, Submission.user_id == User.id).where(Submission.id == sub_id)
        )
        record = sub_query.first()
        
    if not record:
        await callback.answer("Submission not found.")
        return
        
    sub, user = record
    
    analysis = sub.final_analysis or "No analysis available."
    score = f"{sub.ai_score}/5" if sub.ai_score is not None else "Pending"
    
    # Send the code as a separate message or document if it's too long, but we'll try to fit it in one text.
    text = (
        f"👤 **Student**: {user.full_name} ({user.phone})\n"
        f"⭐️ **Score**: {score}\n\n"
        f"📝 **AI Analysis**:\n{analysis}\n\n"
        f"💻 **Submitted Content**:\n"
    )
    
    # Telegram message limit is 4096.
    code_text = sub.code_text
    
    if len(text) + len(code_text) > 4000:
        # Too long, split it.
        await callback.message.answer(text)
        
        # Send code in chunks
        for i in range(0, len(code_text), 4000):
            await callback.message.answer(f"```text\n{code_text[i:i+4000]}\n```")
            
        await callback.answer("Result sent via new messages.")
    else:
        text += f"```text\n{code_text}\n```"
        markup = InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Back to Results", callback_data=f"viewresults_{sub.homework_id}")]
        ])
        await callback.message.edit_text(text, reply_markup=markup)
