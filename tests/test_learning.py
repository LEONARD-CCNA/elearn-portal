import json
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone

from courses.models import LessonProgress

from .base import PortalTest


class AccountTest(PortalTest):
    def test_signing_up_and_in(self):
        data = {"name": "Akinyi", "email": "Akinyi@Example.com", "password1": "a-long-passphrase", "password2": "a-long-passphrase"}
        self.assertRedirects(self.client.post("/accounts/signup/", data), "/")
        user = get_user_model().objects.get(email="akinyi@example.com")
        self.assertFalse(user.teaches)
        self.client.logout()
        self.assertContains(self.client.post("/accounts/signup/", data), "already an account")
        self.assertRedirects(self.client.post("/accounts/login/", {"username": "AKINYI@example.com", "password": "a-long-passphrase"}), "/")

    def test_nobody_can_make_themselves_a_teacher(self):
        account = {"name": "X", "email": "x@example.com", "password1": "a-long-passphrase", "password2": "a-long-passphrase"}
        self.client.post("/accounts/signup/", {**account, "teaches": "on", "is_staff": "on"})
        self.assertEqual(self.client.get("/teach/").status_code, 403)


class CourseTest(PortalTest):
    def test_a_hidden_course_is_hidden_from_everyone_but_its_teacher(self):
        self.join()
        self.course.published = False
        self.course.save()
        self.assertNotContains(self.client.get("/"), "Networks")
        for url in (self.course.get_absolute_url(), self.film.get_absolute_url()):
            self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(self.course.get_absolute_url()).status_code, 200)

    def test_search(self):
        self.assertContains(self.client.get("/?q=netw"), "Networks")
        self.assertContains(self.client.get("/?q=<b>"), "Nothing matches “&lt;b&gt;”")

    def test_from_joining_to_the_certificate(self):
        enrolment = self.join()
        code = f"/certificates/{enrolment.code}/"
        self.assertEqual(enrolment.next_lesson(), self.film)
        self.assertEqual(self.client.get(code).status_code, 404)

        self.client.get(self.film.get_absolute_url())
        LessonProgress.objects.update(reported_at=timezone.now() - timedelta(minutes=1))
        self.client.post(f"/lessons/{self.film.pk}/watched", json.dumps({"from": 0, "to": 23}), "application/json")
        self.assertRedirects(self.client.post(f"/lessons/{self.reading.pk}/read"), self.quiz.get_absolute_url())
        self.assertEqual(enrolment.percent(), 67)

        url = f"/lessons/{self.quiz.pk}/quiz"
        self.assertContains(self.client.post(url, self.answers(True, False), follow=True), "You scored 50%, and 60% is needed")
        self.assertContains(self.client.post(url, self.answers(True, True), follow=True), "That is a pass")
        self.assertContains(self.client.get(self.course.get_absolute_url()), "You have finished this course")
        self.client.logout()
        self.assertContains(self.client.get(code), "Student")

    def test_a_lower_score_later_does_not_undo_a_pass(self):
        self.join()
        url = f"/lessons/{self.quiz.pk}/quiz"
        self.client.post(url, self.answers(True, True))
        self.client.post(url, self.answers(False, False))
        self.assertEqual(LessonProgress.objects.get(lesson=self.quiz).best_score, 100)

    def test_a_quiz_needs_real_answers_and_never_gives_them_away(self):
        self.join()
        page = self.client.get(self.quiz.get_absolute_url()).content.decode()
        self.assertNotIn("correct", page)
        url = f"/lessons/{self.quiz.pk}/quiz"
        first, second = self.quiz.questions.all()
        right = first.choices.get(correct=True).pk
        for bad in ({}, {f"q{first.pk}": right}, {f"q{first.pk}": right, f"q{second.pk}": right}):  # the last answers one question with another's choice
            self.assertContains(self.client.post(url, bad, follow=True), "Answer every question first")
        self.assertIsNone(LessonProgress.objects.get(lesson=self.quiz).best_score)

    def test_a_video_or_quiz_cannot_be_skipped_by_marking_it_read(self):
        self.join()
        for lesson in (self.film, self.quiz):
            self.client.post(f"/lessons/{lesson.pk}/read")
            self.assertIsNone(LessonProgress.objects.get(lesson=lesson).done_at)


class TeachingTest(PortalTest):
    def setUp(self):
        self.client.force_login(self.teacher)

    def titles(self):
        return [lesson.title for lesson in self.course.lessons()]

    def test_building_a_course(self):
        self.client.post("/teach/", {"title": "New", "summary": "s"})
        course = self.teacher.courses_taught.get(title="New")
        self.assertContains(self.client.post(f"/teach/courses/{course.pk}/publish", follow=True), "Add a lesson before")
        self.client.post(f"/teach/courses/{course.pk}/modules", {"title": "M"})
        self.client.post(f"/teach/modules/{course.modules.get().pk}/lessons/new/", {"title": "L", "text": "t", "pass_mark": 70})
        lesson = course.lessons().get()
        self.client.post(f"/teach/lessons/{lesson.pk}/questions", {"text": "2 + 2?", "right": "4", "wrong": "3\n\n5\n"})
        self.assertEqual([(c.text, c.correct) for c in lesson.questions.get().choices.all()], [("4", True), ("3", False), ("5", False)])
        self.client.post(f"/teach/courses/{course.pk}/publish")
        self.client.logout()
        self.assertContains(self.client.get("/"), "New")

    def test_an_answer_cannot_be_both_right_and_wrong(self):
        response = self.client.post(f"/teach/lessons/{self.quiz.pk}/questions", {"text": "?", "right": "Yes", "wrong": "yes\nno"})
        self.assertContains(response, "also listed as a wrong one")

    def test_moving_and_deleting(self):
        for action, want in [("up", ["Reading", "Film", "Quiz"]), ("up", ["Reading", "Film", "Quiz"]), ("down", ["Film", "Reading", "Quiz"]), ("delete", ["Film", "Quiz"])]:
            self.client.post(f"/teach/lesson/{self.reading.pk}/{action}")
            self.assertEqual(self.titles(), want)

    def test_deleting_a_lesson_deletes_its_video(self):
        video = self.film.video
        self.assertTrue(video.storage.exists(video.name))
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(f"/teach/lesson/{self.film.pk}/delete")
        self.assertFalse(video.storage.exists(video.name))

    def test_other_teachers_and_students_cannot_touch_it(self):
        for person in (self.other_teacher, self.student):
            self.client.force_login(person)
            self.assertEqual(self.client.get(f"/teach/courses/{self.course.pk}/").status_code, 404)
            self.assertEqual(self.client.get(f"/teach/courses/{self.course.pk}/students/").status_code, 404)
            self.assertEqual(self.client.post(f"/teach/lessons/{self.film.pk}/", {"title": "x"}).status_code, 404)
            self.assertEqual(self.client.post(f"/teach/module/{self.module.pk}/delete").status_code, 404)
        self.assertEqual(len(self.titles()), 3)

    def test_the_student_list(self):
        self.join()
        self.student.name = "=SUM(1)"
        self.student.save()
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(f"/teach/courses/{self.course.pk}/students/"), "0 of 3")
        self.assertIn("'=SUM(1),student@example.com", self.client.get(f"/teach/courses/{self.course.pk}/students/?format=csv").content.decode())
