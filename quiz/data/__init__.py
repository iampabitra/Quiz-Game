from .bank_part1 import BANK_PART_1
from .bank_part2 import BANK_PART_2

CATEGORY_META = [
    {
        "slug": "code",
        "name": "Code Quiz",
        "emoji": "💻",
        "tagline": "Where semicolons hide and bugs throw parties",
        "accent_color": "#6366f1",
        "sort_order": 1,
    },
    {
        "slug": "gk",
        "name": "GK Quiz",
        "emoji": "🌍",
        "tagline": "Random brain-cell trivia that actually wins arguments",
        "accent_color": "#0ea5e9",
        "sort_order": 2,
    },
    {
        "slug": "history",
        "name": "History Quiz",
        "emoji": "🏛️",
        "tagline": "Ancient drama, empires & wild plot twists",
        "accent_color": "#d97706",
        "sort_order": 3,
    },
    {
        "slug": "bollywood",
        "name": "Bollywood Quiz",
        "emoji": "🎬",
        "tagline": "Iconic dialogues, hook steps & blockbuster masala",
        "accent_color": "#ec4899",
        "sort_order": 4,
    },
    {
        "slug": "geography",
        "name": "Geography Quiz",
        "emoji": "🗺️",
        "tagline": "Capitals, peaks, rivers & 'wait, that's where?!'",
        "accent_color": "#10b981",
        "sort_order": 5,
    },
    {
        "slug": "animals",
        "name": "Animal Quiz",
        "emoji": "🐾",
        "tagline": "Cute chaos, weird paws & untamed instincts",
        "accent_color": "#f97316",
        "sort_order": 6,
    },
    {
        "slug": "traditional",
        "name": "Traditional Quiz",
        "emoji": "🪔",
        "tagline": "Festivals, folk arts, heritage & timeless culture",
        "accent_color": "#8b5cf6",
        "sort_order": 7,
    },
    {
        "slug": "science",
        "name": "Science & Space",
        "emoji": "🚀",
        "tagline": "Cosmic explosions, atoms & nerdy wonders",
        "accent_color": "#14b8a6",
        "sort_order": 8,
    },
]

FULL_BANK = {**BANK_PART_1, **BANK_PART_2}


def seed_quiz_bank():
    """Idempotently populate built-in categories and all difficulty-tiered questions."""
    from quiz.models import Category, Question

    for meta in CATEGORY_META:
        category, _ = Category.objects.update_or_create(
            slug=meta["slug"],
            defaults={
                "name": meta["name"],
                "emoji": meta["emoji"],
                "tagline": meta["tagline"],
                "accent_color": meta["accent_color"],
                "sort_order": meta["sort_order"],
                "is_custom": False,
            },
        )
        tiers = FULL_BANK.get(meta["slug"], {})
        for difficulty, items in tiers.items():
            existing_texts = set(
                Question.objects.filter(category=category, difficulty=difficulty).values_list("text", flat=True)
            )
            to_create = []
            for text, options, correct_idx, fun_fact in items:
                if text not in existing_texts:
                    to_create.append(
                        Question(
                            category=category,
                            difficulty=difficulty,
                            text=text,
                            option_a=options[0],
                            option_b=options[1],
                            option_c=options[2],
                            option_d=options[3],
                            correct_option=correct_idx,
                            fun_fact=fun_fact,
                        )
                    )
            if to_create:
                Question.objects.bulk_create(to_create)
