import secrets
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage
from django.db import models, transaction
from django.db.models import Max
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone

from . import mp4, watched


def private_storage():
    return FileSystemStorage(location=settings.MEDIA_ROOT, base_url=None)


def video_path(lesson, _filename):
    # The uploaded name is never used, so it can't cause trouble on disk.
    return f"videos/{uuid.uuid4().hex}.mp4"


def check_video(file):
    if file.size > settings.MAX_VIDEO_BYTES:
        raise ValidationError(f"A video can be up to {settings.MAX_VIDEO_BYTES // 2**20} MB.")
    try:
        mp4.duration(file)
    except mp4.NotMp4 as e:
        raise ValidationError(str(e)) from e


class Ordered(models.Model):
    """Something with a place among its siblings. New ones go last."""

    position = models.PositiveIntegerField(editable=False)

    class Meta:
        abstract = True
        ordering = ["position", "pk"]

    def siblings(self):
        raise NotImplementedError

    def save(self, *args, **kwargs):
        if self.position is None:
            self.position = (self.siblings().aggregate(m=Max("position"))["m"] or 0) + 1
        super().save(*args, **kwargs)

    @transaction.atomic
    def move(self, step):
        """Swaps places with the one before (-1) or after (+1)."""
        rows = list(self.siblings())
        here = rows.index(self)
        there = here + step
        if 0 <= there < len(rows):
            rows[here], rows[there] = rows[there], rows[here]
        for i, row in enumerate(rows, 1):
            type(self).objects.filter(pk=row.pk).update(position=i)


class Course(models.Model):
    title = models.CharField(max_length=120)
    summary = models.CharField(max_length=250, help_text="One or two sentences for the course list.")
    description = models.TextField(blank=True)
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, models.PROTECT, related_name="courses_taught")
    published = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    students = models.ManyToManyField(settings.AUTH_USER_MODEL, through="Enrolment", related_name="courses")

    class Meta:
        ordering = ["title"]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("course", args=[self.pk])

    def lessons(self):
        return Lesson.objects.filter(module__course=self).select_related("module").order_by("module__position", "module_id", "position", "pk")


class Module(Ordered):
    course = models.ForeignKey(Course, models.CASCADE, related_name="modules")
    title = models.CharField(max_length=120)

    def __str__(self):
        return self.title

    def siblings(self):
        return Module.objects.filter(course=self.course)


class Lesson(Ordered):
    module = models.ForeignKey(Module, models.CASCADE, related_name="lessons")
    title = models.CharField(max_length=120)
    text = models.TextField(blank=True)
    video = models.FileField(upload_to=video_path, storage=private_storage, blank=True, validators=[check_video])
    duration = models.FloatField(default=0, editable=False, help_text="Seconds, read from the video file.")
    pass_mark = models.PositiveSmallIntegerField(default=70, help_text="Percentage needed in the quiz, if there is one.")

    def __str__(self):
        return self.title

    def siblings(self):
        return Lesson.objects.filter(module=self.module)

    def get_absolute_url(self):
        return reverse("lesson", args=[self.pk])

    def save(self, *args, **kwargs):
        if self.video and not self.video._committed:
            self.duration = mp4.duration(self.video)
        elif not self.video:
            self.duration = 0
        super().save(*args, **kwargs)


@receiver(post_delete, sender=Lesson)
def remove_video(instance, **_):
    if instance.video:
        transaction.on_commit(lambda: instance.video.storage.delete(instance.video.name))


class Question(Ordered):
    lesson = models.ForeignKey(Lesson, models.CASCADE, related_name="questions")
    text = models.CharField(max_length=300)

    def __str__(self):
        return self.text

    def siblings(self):
        return Question.objects.filter(lesson=self.lesson)


class Choice(models.Model):
    question = models.ForeignKey(Question, models.CASCADE, related_name="choices")
    text = models.CharField(max_length=200)
    correct = models.BooleanField(default=False)

    class Meta:
        ordering = ["pk"]
        constraints = [models.UniqueConstraint(fields=["question"], condition=models.Q(correct=True), name="one_right_answer")]

    def __str__(self):
        return self.text


def certificate_code():
    return secrets.token_hex(8).upper()


class Enrolment(models.Model):
    course = models.ForeignKey(Course, models.CASCADE, related_name="enrolments")
    student = models.ForeignKey(settings.AUTH_USER_MODEL, models.CASCADE, related_name="enrolments")
    joined_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    code = models.CharField(max_length=16, unique=True, default=certificate_code, editable=False)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["course", "student"], name="enrol_once")]

    def __str__(self):
        return f"{self.student} in {self.course}"

    def progress(self):
        """(lessons done, lessons in the course)"""
        return self.lesson_progress.filter(done_at__isnull=False).count(), self.course.lessons().count()

    def percent(self):
        done, total = self.progress()
        return round(100 * done / total) if total else 0

    def next_lesson(self):
        done = self.lesson_progress.filter(done_at__isnull=False).values("lesson")
        return self.course.lessons().exclude(pk__in=done).first()

    def check_finished(self):
        done, total = self.progress()
        if total and done == total and not self.finished_at:
            self.finished_at = timezone.now()
            self.save(update_fields=["finished_at"])


class LessonProgress(models.Model):
    WATCH_SHARE = 0.9  # of the video, because few people sit through the closing titles

    enrolment = models.ForeignKey(Enrolment, models.CASCADE, related_name="lesson_progress")
    lesson = models.ForeignKey(Lesson, models.CASCADE, related_name="progress")
    spans = models.JSONField(default=list)
    position = models.FloatField(default=0)
    reported_at = models.DateTimeField(default=timezone.now)
    read_at = models.DateTimeField(null=True, blank=True)
    best_score = models.PositiveSmallIntegerField(null=True, blank=True)
    done_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["enrolment", "lesson"], name="one_progress_per_lesson")]

    def __str__(self):
        return f"{self.enrolment}: {self.lesson}"

    def watched_share(self):
        return min(watched.seconds(self.spans) / self.lesson.duration, 1) if self.lesson.duration else 0

    def has_watched(self):
        return not self.lesson.video or self.watched_share() >= self.WATCH_SHARE

    def update_done(self):
        """A lesson is done when its video is watched, its quiz passed, or, with neither, when it is marked as read."""
        quiz = self.lesson.questions.exists()
        passed = not quiz or (self.best_score or 0) >= self.lesson.pass_mark
        read = bool(self.lesson.video) or quiz or self.read_at is not None
        if not self.done_at and self.has_watched() and passed and read:
            self.done_at = timezone.now()
        self.save()
        self.enrolment.check_finished()
