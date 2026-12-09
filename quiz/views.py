import json
import random
import time
import uuid

from django.db import transaction
from django.db.models import Count, F, Q
from django.http import JsonResponse
from django.shortcuts import render
from django.utils.text import slugify
from django.views.decorators.http import require_GET, require_POST

from .data import seed_quiz_bank
from .models import Category, PlayerProfile, Question, QuizAttempt

AVATAR_CHOICES = ["🦊", "🐼", "🦁", "🐸", "🦄", "🐙", "🤖", "🧙", "🚀", "🦖", "🐝", "😎"]

CORRECT_QUIPS = [
    "Boom! Brain cells firing on all cylinders! ⚡",
    "Nailed it! Even Google is jealous right now. 🔍",
    "Big brain energy detected! 🧠✨",
    "Smooth like butter! Keep rolling! 🧈",
    "100% certified genius move! 🎯",
    "Too easy for you, huh? 😎",
]

WRONG_QUIPS = [
    "Ooh, sneaky trap! Shake it off and smash the next one! 💪",
    "Plot twist! That option was wearing a disguise. 🥸",
    "Almost! Your brain tripped on a banana peel. 🍌",
    "Nice try! Consider that a warm-up stretch. 🤸",
    "Nope, not today—save that fact for trivia night! 📝",
]


def _ensure_seeded():
    """Auto-seed built-in categories/questions once if the database is empty."""
    if not Category.objects.filter(is_custom=False).exists():
        seed_quiz_bank()


def _get_or_create_player(request):
    """Retrieve or create a persistent PlayerProfile bound to the user's session."""
    if not request.session.session_key:
        request.session.create()
    player_key = request.session.get("player_key")
    if player_key:
        player = PlayerProfile.objects.filter(player_key=player_key).first()
        if player:
            return player

    player_key = uuid.uuid4().hex
    request.session["player_key"] = player_key
    adjectives = ["Speedy", "Witty", "Cosmic", "Clever", "Turbo", "Sunny", "Ninja", "Lucky"]
    nouns = ["Fox", "Panda", "Wizard", "Otter", "Falcon", "Coder", "Spark", "Kiwi"]
    name = f"{random.choice(adjectives)} {random.choice(nouns)}"
    player = PlayerProfile.objects.create(
        player_key=player_key,
        display_name=name,
        avatar=random.choice(AVATAR_CHOICES),
    )
    return player


def _serialize_player(player):
    return {
        "id": player.id,
        "display_name": player.display_name,
        "avatar": player.avatar,
        "level": player.level,
        "level_title": player.level_title,
        "xp": player.xp,
        "total_quizzes": player.total_quizzes,
        "total_correct": player.total_correct,
        "total_answered": player.total_answered,
        "accuracy_percent": player.accuracy_percent,
        "best_stars": player.best_stars,
    }


def _serialize_categories():
    categories = Category.objects.annotate(
        easy_count=Count("questions", filter=Q(questions__difficulty="easy")),
        hard_count=Count("questions", filter=Q(questions__difficulty="hard")),
        difficult_count=Count("questions", filter=Q(questions__difficulty="difficult")),
    )
    return [
        {
            "slug": c.slug,
            "name": c.name,
            "emoji": c.emoji,
            "tagline": c.tagline,
            "accent_color": c.accent_color,
            "is_custom": c.is_custom,
            "counts": {
                "easy": c.easy_count,
                "hard": c.hard_count,
                "difficult": c.difficult_count,
            },
        }
        for c in categories
    ]


def _serialize_leaderboard(category_slug="all", difficulty="all", limit=25):
    attempts = QuizAttempt.objects.select_related("player")
    if category_slug and category_slug != "all":
        attempts = attempts.filter(category_slug=category_slug)
    if difficulty and difficulty != "all":
        attempts = attempts.filter(difficulty=difficulty)

    top_runs = []
    for idx, att in enumerate(attempts[:limit], start=1):
        top_runs.append(
            {
                "rank": idx,
                "player_name": att.player.display_name,
                "avatar": att.player.avatar,
                "player_level": att.level_after,
                "category_label": att.category_label,
                "category_slug": att.category_slug,
                "difficulty": att.difficulty,
                "correct_count": att.correct_count,
                "question_count": att.question_count,
                "accuracy_pct": round((att.correct_count / max(att.question_count, 1)) * 100),
                "time_taken_seconds": att.time_taken_seconds,
                "time_limit_seconds": att.time_limit_seconds,
                "speed_stars": att.speed_stars,
                "accuracy_stars": att.accuracy_stars,
                "overall_stars": att.overall_stars,
                "xp_earned": att.xp_earned,
                "created_at": att.created_at.strftime("%b %d, %H:%M"),
            }
        )

    top_players = [
        {
            "rank": idx,
            "display_name": p.display_name,
            "avatar": p.avatar,
            "level": p.level,
            "level_title": p.level_title,
            "xp": p.xp,
            "total_quizzes": p.total_quizzes,
            "accuracy_percent": p.accuracy_percent,
            "best_stars": p.best_stars,
        }
        for idx, p in enumerate(
            PlayerProfile.objects.filter(total_quizzes__gt=0).order_by("-level", "-xp", "-best_stars")[:15],
            start=1,
        )
    ]
    return {"top_runs": top_runs, "top_players": top_players}


def _compute_stars(correct_count, answered_count, question_count, time_taken_seconds, time_limit_seconds, completed_all):
    """Compute speed stars (out of 5), accuracy stars (out of 5), and combined overall rating."""
    if completed_all:
        # Finishing within half the allotted time (e.g. <= 1 min for 30 questions / 2 min limit) earns 5 stars;
        # finishing before time expires earns 4 stars.
        if time_taken_seconds <= (time_limit_seconds * 0.5):
            speed_stars = 5
        else:
            speed_stars = 4
    else:
        ratio = answered_count / max(question_count, 1)
        if ratio >= 0.75:
            speed_stars = 3
        elif ratio >= 0.4:
            speed_stars = 2
        elif answered_count > 0:
            speed_stars = 1
        else:
            speed_stars = 0

    accuracy_pct = (correct_count / max(question_count, 1)) * 100
    if accuracy_pct >= 90:
        accuracy_stars = 5
    elif accuracy_pct >= 75:
        accuracy_stars = 4
    elif accuracy_pct >= 50:
        accuracy_stars = 3
    elif accuracy_pct >= 25:
        accuracy_stars = 2
    elif correct_count > 0:
        accuracy_stars = 1
    else:
        accuracy_stars = 0

    overall_stars = round(((speed_stars + accuracy_stars) / 2) * 2) / 2
    return speed_stars, accuracy_stars, overall_stars, round(accuracy_pct)


def index(request):
    """Render the main Quiz Fiesta game interface."""
    _ensure_seeded()
    player = _get_or_create_player(request)
    initial_data = {
        "player": _serialize_player(player),
        "categories": _serialize_categories(),
        "avatars": AVATAR_CHOICES,
        "leaderboard": _serialize_leaderboard(),
    }
    return render(request, "quiz/index.html", {"initial_data": initial_data})


@require_GET
def api_state(request):
    _ensure_seeded()
    player = _get_or_create_player(request)
    return JsonResponse(
        {
            "player": _serialize_player(player),
            "categories": _serialize_categories(),
            "leaderboard": _serialize_leaderboard(),
        }
    )


@require_POST
def api_update_profile(request):
    player = _get_or_create_player(request)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    display_name = (payload.get("display_name") or "").strip()[:40]
    avatar = (payload.get("avatar") or "").strip()[:16]
    if display_name:
        player.display_name = display_name
    if avatar in AVATAR_CHOICES:
        player.avatar = avatar
    player.save(update_fields=["display_name", "avatar", "updated_at"])
    return JsonResponse({"player": _serialize_player(player)})


@require_POST
def api_start_quiz(request):
    _ensure_seeded()
    _get_or_create_player(request)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    difficulty = payload.get("difficulty", "easy")
    if difficulty not in ("easy", "hard", "difficult"):
        difficulty = "easy"

    try:
        question_count = int(payload.get("question_count", 15))
    except (TypeError, ValueError):
        question_count = 15
    question_count = max(15, min(30, question_count))

    raw_cats = payload.get("categories") or ["code"]
    if isinstance(raw_cats, str):
        raw_cats = [raw_cats]

    if "all" in raw_cats:
        selected_categories = list(Category.objects.filter(is_custom=False))
        category_label = "Mega All-Topics Mix"
        category_slug = "all-mix"
    else:
        selected_categories = list(Category.objects.filter(slug__in=raw_cats))
        if not selected_categories:
            selected_categories = list(Category.objects.filter(slug="code"))
        if len(selected_categories) == 1:
            category_label = f"{selected_categories[0].emoji} {selected_categories[0].name}"
            category_slug = selected_categories[0].slug
        else:
            category_label = f"🎲 Custom Mix ({len(selected_categories)} topics)"
            category_slug = "custom-mix"

    # Prioritize exact difficulty questions in chosen categories
    primary_qs = list(
        Question.objects.filter(category__in=selected_categories, difficulty=difficulty).select_related("category")
    )
    random.shuffle(primary_qs)
    chosen = primary_qs[:question_count]

    # If a user-created custom quiz has fewer than question_count questions, fill smoothly without duplicates
    if len(chosen) < question_count:
        used_ids = {q.id for q in chosen}
        same_cat_other_diff = list(
            Question.objects.filter(category__in=selected_categories)
            .exclude(id__in=used_ids)
            .select_related("category")
        )
        random.shuffle(same_cat_other_diff)
        chosen.extend(same_cat_other_diff[: question_count - len(chosen)])
        used_ids.update(q.id for q in chosen)

    if len(chosen) < question_count:
        filler_qs = list(
            Question.objects.filter(difficulty=difficulty)
            .exclude(id__in=used_ids)
            .select_related("category")
        )
        random.shuffle(filler_qs)
        chosen.extend(filler_qs[: question_count - len(chosen)])

    # Scale countdown timer smoothly by question size up to 2 minutes (120 seconds for 30 questions)
    time_limit_seconds = round((len(chosen) / 30) * 120)

    token = uuid.uuid4().hex
    answer_key = {}
    client_questions = []
    for idx, q in enumerate(chosen, start=1):
        answer_key[str(q.id)] = {
            "correct_option": q.correct_option,
            "fun_fact": q.fun_fact,
        }
        client_questions.append(
            {
                "index": idx,
                "id": q.id,
                "category_name": q.category.name,
                "category_emoji": q.category.emoji,
                "difficulty": q.difficulty,
                "text": q.text,
                "options": q.options_list(),
            }
        )

    request.session["active_quiz"] = {
        "token": token,
        "category_label": category_label,
        "category_slug": category_slug,
        "difficulty": difficulty,
        "question_count": len(chosen),
        "time_limit_seconds": time_limit_seconds,
        "started_at": time.time(),
        "answer_key": answer_key,
        "responses": {},
    }
    request.session.modified = True

    return JsonResponse(
        {
            "token": token,
            "category_label": category_label,
            "category_slug": category_slug,
            "difficulty": difficulty,
            "question_count": len(chosen),
            "time_limit_seconds": time_limit_seconds,
            "questions": client_questions,
        }
    )


@require_POST
def api_answer_question(request):
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    active = request.session.get("active_quiz")
    if not active or payload.get("token") != active.get("token"):
        return JsonResponse({"error": "Quiz session expired or not found."}, status=400)

    qid = str(payload.get("question_id"))
    if qid not in active["answer_key"]:
        return JsonResponse({"error": "Unknown question id."}, status=400)

    try:
        selected = int(payload.get("selected_option"))
    except (TypeError, ValueError):
        return JsonResponse({"error": "Invalid option."}, status=400)

    meta = active["answer_key"][qid]
    is_correct = selected == meta["correct_option"]

    # Record first answer per question so score integrity is preserved
    if qid not in active["responses"]:
        active["responses"][qid] = {
            "selected": selected,
            "is_correct": is_correct,
        }
        request.session["active_quiz"] = active
        request.session.modified = True

    return JsonResponse(
        {
            "is_correct": is_correct,
            "correct_option": meta["correct_option"],
            "fun_fact": meta["fun_fact"],
            "quip": random.choice(CORRECT_QUIPS if is_correct else WRONG_QUIPS),
        }
    )


@require_POST
def api_finish_quiz(request):
    player = _get_or_create_player(request)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    active = request.session.get("active_quiz")
    if not active or payload.get("token") != active.get("token"):
        return JsonResponse({"error": "Quiz session already finished or invalid."}, status=400)

    responses = active.get("responses", {})
    question_count = active["question_count"]
    answered_count = len(responses)
    correct_count = sum(1 for item in responses.values() if item.get("is_correct"))
    time_limit_seconds = active["time_limit_seconds"]

    # Prefer bounded client elapsed timer synced with server start
    server_elapsed = max(1, round(time.time() - active["started_at"]))
    try:
        client_elapsed = int(payload.get("time_taken_seconds", server_elapsed))
    except (TypeError, ValueError):
        client_elapsed = server_elapsed
    time_taken_seconds = max(1, min(time_limit_seconds, client_elapsed))

    completed_all = bool(payload.get("completed_all", answered_count >= question_count)) and (
        answered_count >= question_count
    )

    speed_stars, accuracy_stars, overall_stars, accuracy_pct = _compute_stars(
        correct_count=correct_count,
        answered_count=answered_count,
        question_count=question_count,
        time_taken_seconds=time_taken_seconds,
        time_limit_seconds=time_limit_seconds,
        completed_all=completed_all,
    )

    diff_mult = {"easy": 1.0, "hard": 1.4, "difficult": 1.8}.get(active["difficulty"], 1.0)
    xp_earned = round((50 + correct_count * 15 + speed_stars * 20) * diff_mult)

    # Every completed quiz advances the player's level up and up; exceptional high-tier runs earn +2 levels!
    level_gain = 2 if (completed_all and overall_stars >= 4.5 and active["difficulty"] in ("hard", "difficult")) else 1

    with transaction.atomic():
        old_level = player.level
        player.level = old_level + level_gain
        player.xp = player.xp + xp_earned
        player.total_quizzes = player.total_quizzes + 1
        player.total_correct = player.total_correct + correct_count
        player.total_answered = player.total_answered + answered_count
        player.best_stars = max(player.best_stars, overall_stars)
        player.save()

        QuizAttempt.objects.create(
            player=player,
            category_label=active["category_label"],
            category_slug=active["category_slug"],
            difficulty=active["difficulty"],
            question_count=question_count,
            correct_count=correct_count,
            time_limit_seconds=time_limit_seconds,
            time_taken_seconds=time_taken_seconds,
            speed_stars=speed_stars,
            accuracy_stars=accuracy_stars,
            overall_stars=overall_stars,
            xp_earned=xp_earned,
            level_after=player.level,
            completed_all=completed_all,
        )

    # Clear active quiz token so it cannot be submitted twice
    request.session.pop("active_quiz", None)
    request.session.modified = True

    if overall_stars >= 4.5:
        funny_verdict = "Absolute legend! Did you secretly drink rocket fuel before this? 🚀"
    elif overall_stars >= 3.5:
        funny_verdict = "Solid brainpower! Your neurons deserve a victory samosa! 🥟"
    elif overall_stars >= 2.5:
        funny_verdict = "Not bad at all! Half genius, half chaos—100% entertaining! 🎭"
    else:
        funny_verdict = "Hey, you survived and leveled up anyway—that's the spirit! 😂"

    return JsonResponse(
        {
            "summary": {
                "category_label": active["category_label"],
                "difficulty": active["difficulty"],
                "question_count": question_count,
                "answered_count": answered_count,
                "correct_count": correct_count,
                "accuracy_pct": accuracy_pct,
                "time_taken_seconds": time_taken_seconds,
                "time_limit_seconds": time_limit_seconds,
                "completed_all": completed_all,
                "speed_stars": speed_stars,
                "accuracy_stars": accuracy_stars,
                "overall_stars": overall_stars,
                "xp_earned": xp_earned,
                "old_level": old_level,
                "new_level": player.level,
                "level_gain": level_gain,
                "funny_verdict": funny_verdict,
                "congrats_message": "You complete the level! Press Next to enter new level or retry the game.",
            },
            "player": _serialize_player(player),
            "leaderboard": _serialize_leaderboard(),
        }
    )


@require_GET
def api_leaderboard(request):
    category_slug = request.GET.get("category", "all")
    difficulty = request.GET.get("difficulty", "all")
    return JsonResponse(_serialize_leaderboard(category_slug=category_slug, difficulty=difficulty))


@require_POST
def api_create_custom_quiz(request):
    """Allow players to build their very own custom quiz topic and questions."""
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return JsonResponse({"error": "Invalid JSON body."}, status=400)

    name = (payload.get("name") or "").strip()[:70]
    emoji = (payload.get("emoji") or "🌟").strip()[:8] or "🌟"
    tagline = (payload.get("tagline") or "Custom player-crafted quiz adventure!").strip()[:150]
    difficulty = payload.get("difficulty", "easy")
    if difficulty not in ("easy", "hard", "difficult"):
        difficulty = "easy"

    questions_in = payload.get("questions") or []
    if not name:
        return JsonResponse({"error": "Please give your custom quiz a name!"}, status=400)
    if not isinstance(questions_in, list) or len(questions_in) < 1:
        return JsonResponse({"error": "Add at least 1 custom question to create your quiz."}, status=400)

    base_slug = slugify(name) or "custom-quiz"
    slug = f"custom-{base_slug[:40]}-{uuid.uuid4().hex[:6]}"

    with transaction.atomic():
        category = Category.objects.create(
            slug=slug,
            name=name,
            emoji=emoji,
            tagline=tagline,
            accent_color="#f43f5e",
            is_custom=True,
            sort_order=100 + Category.objects.count(),
        )
        created_count = 0
        for item in questions_in[:30]:
            q_text = (item.get("text") or "").strip()
            opts = item.get("options") or []
            if not q_text or len(opts) != 4 or any(not str(o).strip() for o in opts):
                continue
            try:
                correct_idx = int(item.get("correct_option", 0))
            except (TypeError, ValueError):
                correct_idx = 0
            correct_idx = max(0, min(3, correct_idx))
            Question.objects.create(
                category=category,
                difficulty=difficulty,
                text=q_text,
                option_a=str(opts[0]).strip()[:255],
                option_b=str(opts[1]).strip()[:255],
                option_c=str(opts[2]).strip()[:255],
                option_d=str(opts[3]).strip()[:255],
                correct_option=correct_idx,
                fun_fact=(item.get("fun_fact") or "Player-created brain buster!").strip()[:300],
            )
            created_count += 1

        if created_count == 0:
            category.delete()
            return JsonResponse(
                {"error": "Each question needs text and 4 non-empty options."},
                status=400,
            )

    return JsonResponse(
        {
            "created_slug": category.slug,
            "created_count": created_count,
            "categories": _serialize_categories(),
        }
    )
