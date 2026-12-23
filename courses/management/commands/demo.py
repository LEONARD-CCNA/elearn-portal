from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files import File
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from courses.models import Choice, Course, Lesson, Module, Question

PASSWORD = "demo-password-1"
VIDEO = Path(__file__).parents[2] / "demo" / "lesson.mp4"

COURSE = [
    ("Before you start", [
        ("What a network is", "A network is two or more devices that can pass messages to each other. Your phone and a router make one.\n\nIn this course you will follow a message from one device to another, one step at a time.", False, []),
    ]),
    ("Addresses", [
        ("Watch: where a packet goes", "The video follows one packet across a small network.", True, []),
        ("IP addresses and masks", "An IPv4 address has 32 bits. The mask says how many of them name the network. With /24, the first 24 bits are the network and the last 8 are the device.", False, [
            ("How many bits are in an IPv4 address?", "32", ["8", "24", "128"]),
            ("In 192.168.5.20/24, which part names the network?", "192.168.5", ["192.168", "5.20", "20"]),
        ]),
    ]),
]


class Command(BaseCommand):
    help = "Adds a teacher, a student and a short course to try things out with."

    @transaction.atomic
    def handle(self, *args, **options):
        users = get_user_model().objects
        if users.exists():
            raise CommandError("There are accounts here already. The demo is only for an empty database.")
        users.create_superuser("admin@example.com", PASSWORD, name="Admin")
        teacher = users.create_user("teacher@example.com", PASSWORD, name="Njeri Teacher", teaches=True)
        users.create_user("student@example.com", PASSWORD, name="Kiptoo Student")
        course = Course.objects.create(title="How networks work", summary="Follow a message from one computer to another.", description="A short course with a video, some reading and a quiz. No experience needed.", teacher=teacher, published=True)
        for module_title, lessons in COURSE:
            module = Module.objects.create(course=course, title=module_title)
            for title, text, has_video, questions in lessons:
                lesson = Lesson(module=module, title=title, text=text)
                if has_video:
                    with VIDEO.open("rb") as f:
                        lesson.video = File(f, name="lesson.mp4")
                        lesson.save()
                lesson.save()
                for q, right, wrong in questions:
                    question = Question.objects.create(lesson=lesson, text=q)
                    Choice.objects.create(question=question, text=right, correct=True)
                    Choice.objects.bulk_create(Choice(question=question, text=w) for w in wrong)
        self.stdout.write(f"Ready. Sign in as student@example.com or teacher@example.com with {PASSWORD}")
