import shutil
import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings

from courses.models import Choice, Course, Lesson, Module, Question

VIDEO = (Path(__file__).parents[1] / "courses" / "demo" / "lesson.mp4").read_bytes()


def upload(data=VIDEO, name="lesson.mp4"):
    return SimpleUploadedFile(name, data, "video/mp4")


class PortalTest(TestCase):
    """A published course with a video lesson, a reading lesson and a quiz lesson."""

    @classmethod
    def setUpClass(cls):
        cls.media = tempfile.mkdtemp()
        cls.enterClassContext(override_settings(MEDIA_ROOT=cls.media, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"]))
        cls.addClassCleanup(shutil.rmtree, cls.media, ignore_errors=True)
        super().setUpClass()

    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.teacher = users.create_user("teacher@example.com", "pw", name="Teacher", teaches=True)
        cls.other_teacher = users.create_user("other@example.com", "pw", name="Other", teaches=True)
        cls.student = users.create_user("student@example.com", "pw", name="Student")
        cls.course = Course.objects.create(title="Networks", summary="s", teacher=cls.teacher, published=True)
        cls.module = Module.objects.create(course=cls.course, title="One")
        cls.film = Lesson.objects.create(module=cls.module, title="Film", video=upload())
        cls.reading = Lesson.objects.create(module=cls.module, title="Reading", text="Read me")
        cls.quiz = Lesson.objects.create(module=cls.module, title="Quiz", pass_mark=60)
        for i in range(2):
            q = Question.objects.create(lesson=cls.quiz, text=f"Question {i}")
            Choice.objects.create(question=q, text="right", correct=True)
            Choice.objects.create(question=q, text="wrong")

    def join(self):
        self.client.force_login(self.student)
        self.client.post(f"/courses/{self.course.pk}/enrol/")
        return self.course.enrolments.get(student=self.student)

    def answers(self, *right):
        return {f"q{q.pk}": q.choices.get(correct=ok).pk for q, ok in zip(self.quiz.questions.all(), right, strict=True)}
