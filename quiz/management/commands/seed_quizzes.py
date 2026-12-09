from django.core.management.base import BaseCommand
from quiz.data import seed_quiz_bank


class Command(BaseCommand):
    help = "Seed built-in quiz categories and Easy/Hard/Difficult question banks."

    def handle(self, *args, **options):
        seed_quiz_bank()
        self.stdout.write(self.style.SUCCESS("Successfully seeded quiz categories and questions!"))
