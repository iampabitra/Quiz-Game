import json
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse
from quiz.data import seed_quiz_bank
from quiz.models import Category, PlayerProfile, Question, QuizAttempt


class QuizGameTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        seed_quiz_bank()

    def test_seeded_categories_and_question_counts(self):
        categories = Category.objects.filter(is_custom=False)
        self.assertEqual(categories.count(), 8)
        for cat in categories:
            for diff in ("easy", "hard", "difficult"):
                count = Question.objects.filter(category=cat, difficulty=diff).count()
                self.assertEqual(count, 30, f"{cat.slug}/{diff} should have 30 questions")

    def test_start_quiz_clamps_question_count_and_scales_timer(self):
        # Default when omitted -> 15 questions, 60 seconds timer
        resp_default = self.client.post(
            reverse("api_start_quiz"),
            data=json.dumps({"categories": ["code"], "difficulty": "easy"}),
            content_type="application/json",
        )
        self.assertEqual(resp_default.status_code, 200)
        d1 = resp_default.json()
        self.assertEqual(d1["question_count"], 15)
        self.assertEqual(d1["time_limit_seconds"], 60)

        # Clamping below 15 -> 15
        resp_low = self.client.post(
            reverse("api_start_quiz"),
            data=json.dumps({"categories": ["code"], "difficulty": "easy", "question_count": 5}),
            content_type="application/json",
        )
        self.assertEqual(resp_low.status_code, 200)
        self.assertEqual(resp_low.json()["question_count"], 15)

        resp_max = self.client.post(
            reverse("api_start_quiz"),
            data=json.dumps({"categories": ["bollywood"], "difficulty": "difficult", "question_count": 30}),
            content_type="application/json",
        )
        self.assertEqual(resp_max.status_code, 200)
        d2 = resp_max.json()
        self.assertEqual(d2["question_count"], 30)
        self.assertEqual(d2["time_limit_seconds"], 120)
        self.assertTrue(all(q["difficulty"] == "difficult" for q in d2["questions"]))

    def test_speed_stars_accuracy_stars_and_level_up_progression(self):
        # Start a 30-question hard quiz
        start_resp = self.client.post(
            reverse("api_start_quiz"),
            data=json.dumps({"categories": ["gk"], "difficulty": "hard", "question_count": 30}),
            content_type="application/json",
        )
        quiz = start_resp.json()
        token = quiz["token"]

        # Answer all 30 questions
        for q in quiz["questions"]:
            ans_resp = self.client.post(
                reverse("api_answer_question"),
                data=json.dumps({"token": token, "question_id": q["id"], "selected_option": 0}),
                content_type="application/json",
            )
            self.assertEqual(ans_resp.status_code, 200)

        # Finish within 55s (< 1 min on 30 questions -> 5 speed stars)
        fin_resp = self.client.post(
            reverse("api_finish_quiz"),
            data=json.dumps({"token": token, "time_taken_seconds": 55, "completed_all": True}),
            content_type="application/json",
        )
        self.assertEqual(fin_resp.status_code, 200)
        payload = fin_resp.json()
        summary = payload["summary"]
        self.assertEqual(summary["speed_stars"], 5)
        self.assertEqual(summary["old_level"], 1)
        self.assertGreaterEqual(summary["new_level"], 2)
        self.assertIn("You complete the level!", summary["congrats_message"])
        self.assertEqual(QuizAttempt.objects.count(), 1)

        # Play a second quiz and finish near end of time (115s -> 4 speed stars) and level climbs further
        start_resp2 = self.client.post(
            reverse("api_start_quiz"),
            data=json.dumps({"categories": ["animals"], "difficulty": "easy", "question_count": 30}),
            content_type="application/json",
        )
        quiz2 = start_resp2.json()
        for q in quiz2["questions"]:
            self.client.post(
                reverse("api_answer_question"),
                data=json.dumps({"token": quiz2["token"], "question_id": q["id"], "selected_option": 1}),
                content_type="application/json",
            )
        fin_resp2 = self.client.post(
            reverse("api_finish_quiz"),
            data=json.dumps({"token": quiz2["token"], "time_taken_seconds": 115, "completed_all": True}),
            content_type="application/json",
        )
        summary2 = fin_resp2.json()["summary"]
        self.assertEqual(summary2["speed_stars"], 4)
        self.assertGreater(summary2["new_level"], summary["new_level"])

    def test_custom_quiz_creation_and_leaderboard(self):
        create_resp = self.client.post(
            reverse("api_create_custom_quiz"),
            data=json.dumps(
                {
                    "name": "Office Inside Jokes",
                    "emoji": "☕",
                    "tagline": "Who broke the coffee machine?",
                    "difficulty": "easy",
                    "questions": [
                        {
                            "text": "Who drinks 6 coffees before noon?",
                            "options": ["Dev", "PM", "QA", "Intern"],
                            "correct_option": 0,
                            "fun_fact": "Espresso runs in production!",
                        }
                    ],
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(create_resp.status_code, 200)
        slug = create_resp.json()["created_slug"]

        start_resp = self.client.post(
            reverse("api_start_quiz"),
            data=json.dumps({"categories": [slug], "difficulty": "easy", "question_count": 15}),
            content_type="application/json",
        )
        self.assertEqual(start_resp.status_code, 200)
        self.assertEqual(start_resp.json()["question_count"], 15)

        lb_resp = self.client.get(reverse("api_leaderboard"))
        self.assertEqual(lb_resp.status_code, 200)
        self.assertIn("top_runs", lb_resp.json())
        self.assertIn("top_players", lb_resp.json())

    def test_index_html_and_static_assets_render(self):
        resp = self.client.get(reverse("index"))
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")
        for expected in (
            "QuizFiesta!",
            "Easy",
            "Hard",
            "Difficult",
            'min="15"',
            'max="30"',
            'value="15"',
            "Code Quiz",
            "Bollywood Quiz",
            "Traditional Quiz",
            "You complete the level! Press Next to enter new level or retry the game.",
        ):
            self.assertIn(expected, html)

        self.assertIsNotNone(finders.find("quiz/styles.css"))
        self.assertIsNotNone(finders.find("quiz/app.js"))
