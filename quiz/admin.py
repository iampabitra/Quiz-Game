from django.contrib import admin
from .models import Category, PlayerProfile, Question, QuizAttempt

admin.site.register(Category)
admin.site.register(Question)
admin.site.register(PlayerProfile)
admin.site.register(QuizAttempt)
