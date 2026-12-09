from django.db import models


class Category(models.Model):
    """Quiz topic category, including built-in and user-created quizzes."""

    slug = models.SlugField(unique=True, max_length=64)
    name = models.CharField(max_length=80)
    emoji = models.CharField(max_length=16, default="🎯")
    tagline = models.CharField(max_length=160, default="Test your brain cells!")
    accent_color = models.CharField(max_length=16, default="#6366f1")
    is_custom = models.BooleanField(default=False)
    sort_order = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["sort_order", "name"]
        verbose_name_plural = "Categories"

    def __str__(self):
        return f"{self.emoji} {self.name}"


class Question(models.Model):
    """Single multiple-choice quiz question tagged by category and difficulty."""

    DIFFICULTY_EASY = "easy"
    DIFFICULTY_HARD = "hard"
    DIFFICULTY_DIFFICULT = "difficult"

    DIFFICULTY_CHOICES = [
        (DIFFICULTY_EASY, "Easy"),
        (DIFFICULTY_HARD, "Hard"),
        (DIFFICULTY_DIFFICULT, "Difficult"),
    ]

    category = models.ForeignKey(
        Category,
        on_delete=models.CASCADE,
        related_name="questions",
    )
    difficulty = models.CharField(max_length=16, choices=DIFFICULTY_CHOICES, db_index=True)
    text = models.TextField()
    option_a = models.CharField(max_length=255)
    option_b = models.CharField(max_length=255)
    option_c = models.CharField(max_length=255)
    option_d = models.CharField(max_length=255)
    correct_option = models.PositiveSmallIntegerField()
    fun_fact = models.TextField(blank=True, default="")

    class Meta:
        indexes = [
            models.Index(fields=["category", "difficulty"]),
        ]

    def options_list(self):
        return [self.option_a, self.option_b, self.option_c, self.option_d]

    def __str__(self):
        return f"[{self.category.slug}/{self.difficulty}] {self.text[:60]}"


class PlayerProfile(models.Model):
    """Persistent player profile tracking endless level-ups and cumulative XP."""

    LEVEL_TITLES = [
        (1, "Curious Sprout 🌱"),
        (2, "Trivia Tinkerer 🔧"),
        (3, "Fact Hunter 🏹"),
        (4, "Brainiac Ninja 🥷"),
        (5, "Quiz Wizard 🧙"),
        (7, "Cosmic Thinker 🚀"),
        (10, "Galaxy Brain 🌌"),
        (15, "Grandmaster Sage 🦉"),
        (20, "Supreme Quiz Legend 👑"),
    ]

    player_key = models.CharField(max_length=64, unique=True)
    display_name = models.CharField(max_length=40, default="Quiz Explorer")
    avatar = models.CharField(max_length=16, default="🦊")
    level = models.PositiveIntegerField(default=1)
    xp = models.PositiveIntegerField(default=0)
    total_quizzes = models.PositiveIntegerField(default=0)
    total_correct = models.PositiveIntegerField(default=0)
    total_answered = models.PositiveIntegerField(default=0)
    best_stars = models.FloatField(default=0.0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def level_title(self):
        title = self.LEVEL_TITLES[0][1]
        for threshold, label in self.LEVEL_TITLES:
            if self.level >= threshold:
                title = label
        return title

    @property
    def accuracy_percent(self):
        if self.total_answered == 0:
            return 0
        return round((self.total_correct / self.total_answered) * 100)

    def __str__(self):
        return f"{self.avatar} {self.display_name} (Lv.{self.level})"


class QuizAttempt(models.Model):
    """Completed quiz run recorded for leaderboard ranking and level history."""

    player = models.ForeignKey(
        PlayerProfile,
        on_delete=models.CASCADE,
        related_name="attempts",
    )
    category_label = models.CharField(max_length=80)
    category_slug = models.CharField(max_length=64, db_index=True)
    difficulty = models.CharField(max_length=16, db_index=True)
    question_count = models.PositiveIntegerField()
    correct_count = models.PositiveIntegerField()
    time_limit_seconds = models.PositiveIntegerField()
    time_taken_seconds = models.PositiveIntegerField()
    speed_stars = models.PositiveIntegerField()
    accuracy_stars = models.PositiveIntegerField()
    overall_stars = models.FloatField()
    xp_earned = models.PositiveIntegerField()
    level_after = models.PositiveIntegerField()
    completed_all = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-overall_stars", "-correct_count", "time_taken_seconds", "-created_at"]

    def __str__(self):
        return f"{self.player.display_name} - {self.category_label} ({self.correct_count}/{self.question_count})"
