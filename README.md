# QuizFiesta! 🎉

A fun, clean, full-stack trivia arcade built with **Python, Django, HTML, CSS, and JavaScript**.

## Features
- **3 Difficulty Modes**: **Easy**, **Hard**, and **Difficult**
- **Customizable Quiz Size**: **15 questions** by default, adjustable up to **30 questions**
- **Scaled Countdown Timer**: Scales automatically by question count up to **2 minutes** (`1:00` for 15 questions, `2:00` for 30 questions)
- **8 Built-In Categories + DIY Quiz Builder**:
  - Code Quiz, GK Quiz, History Quiz, Bollywood Quiz, Geography Quiz, Animal Quiz, Traditional Quiz, Science & Space
  - Multi-category mix mode + Create Your Own Quiz builder
- **Dual 5-Star Ratings & Endless Level-Ups**:
  - Speed rating out of 5 (5 stars for finishing in ≤ half the time, 4 stars for finishing before time runs out)
  - Accuracy rating out of 5 + exact `X / N` score
  - Persistent player profile with endless level-ups & XP
- **Leaderboard**: Filterable top quiz runs and top-level players

## Quick Start
```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_quizzes
python manage.py runserver
```
Open `http://127.0.0.1:8000/` in your browser.
