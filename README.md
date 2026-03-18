# 🤖 AI-Powered Homework Management Bot

A powerful Telegram bot designed to manage student homework, built with Python and AI integrations (Gemini), streamlining the submission and grading process.

## 🌟 Features

- **Automated Grading:** Uses Gemini AI to directly analyze student code submissions, providing a score (0-5) and detailed feedback.
- **Easy Submissions:** Streamlined workflow for students to submit code smoothly.
- **Administrator Dashboard:** Detailed results of student submissions for specific homework assignments.
- **PostgreSQL Database:** Securely stores student submissions, grades, and homework details.

## 🛠 Tech Stack

- **Python 3**
- **Aiogram / python-telegram-bot** (Telegram Integration)
- **psycopg2** (PostgreSQL Database Interaction)
- **Gemini AI API** (For code evaluation)

## 🚀 Setup & Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/akob1r21/testbot.git
   cd testbot
   ```

2. **Create and activate a virtual environment:**
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies:**
    ```bash
    pip install -r requirements.txt
    ```

4. **Environment Variables:**
   Create a `.env` file in the root directory and add your credentials:
   ```env
   BOT_TOKEN=your_telegram_bot_token
   DATABASE_URL=your_postgresql_database_url
   GEMINI_API_KEY=your_gemini_api_key
   ```

5. **Run the Initialization Script (Optional):**
   ```bash
   bash create_db.sh
   ```

6. **Start the bot:**
   ```bash
   python main.py
   ```

## 📝 License

This project is open-source and available under the MIT License.
