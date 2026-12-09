from django.urls import path
from . import views

urlpatterns = [
    path("", views.index, name="index"),
    path("api/state/", views.api_state, name="api_state"),
    path("api/profile/", views.api_update_profile, name="api_update_profile"),
    path("api/quiz/start/", views.api_start_quiz, name="api_start_quiz"),
    path("api/quiz/answer/", views.api_answer_question, name="api_answer_question"),
    path("api/quiz/finish/", views.api_finish_quiz, name="api_finish_quiz"),
    path("api/leaderboard/", views.api_leaderboard, name="api_leaderboard"),
    path("api/custom-quiz/", views.api_create_custom_quiz, name="api_create_custom_quiz"),
]
