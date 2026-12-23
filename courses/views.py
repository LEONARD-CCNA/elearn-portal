import csv
import json
import math

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST, require_safe

from . import watched
from .forms import CourseForm, LessonForm, ModuleForm, QuestionForm, quiz_form
from .models import Choice, Course, Enrolment, Lesson, LessonProgress, Module, Question
from .streaming import serve_range

# Players run at up to double speed and report every few seconds.
FASTEST = 2.0
SLACK = 5.0

# ---- For everyone ----


@require_GET
def home(request):
    query = request.GET.get("q", "").strip()
    courses = Course.objects.filter(published=True).select_related("teacher").annotate(size=Count("modules__lessons"))
    if query:
        courses = courses.filter(Q(title__icontains=query) | Q(summary__icontains=query))
    mine = request.user.enrolments.filter(course__published=True).select_related("course") if request.user.is_authenticated else []
    return render(request, "courses/home.html", {"courses": courses, "query": query, "mine": mine})


@require_GET
def course(request, pk):
    course = get_object_or_404(Course.objects.select_related("teacher"), pk=pk)
    owner = course.teacher == request.user
    if not course.published and not owner:
        raise Http404
    enrolment = course.enrolments.filter(student=request.user).first() if request.user.is_authenticated else None
    done = set(enrolment.lesson_progress.filter(done_at__isnull=False).values_list("lesson_id", flat=True)) if enrolment else set()
    return render(request, "courses/course.html", {"course": course, "owner": owner, "enrolment": enrolment, "done": done, "modules": course.modules.prefetch_related("lessons")})


@require_GET
def certificate(request, code):
    enrolment = get_object_or_404(Enrolment.objects.select_related("course__teacher", "student"), code=code, finished_at__isnull=False)
    return render(request, "courses/certificate.html", {"enrolment": enrolment})


# ---- For students ----


@login_required
@require_POST
def enrol(request, pk):
    course = get_object_or_404(Course, pk=pk, published=True)
    if course.teacher == request.user:
        raise PermissionDenied
    enrolment, _ = Enrolment.objects.get_or_create(course=course, student=request.user)
    lesson = enrolment.next_lesson()
    return redirect(lesson or course)


def open_lesson(user, pk):
    """The lesson and the student's progress in it, or the teacher's view of it (no progress). Anyone else gets a 404."""
    lesson = get_object_or_404(Lesson.objects.select_related("module__course"), pk=pk)
    course = lesson.module.course
    if course.teacher == user:
        return lesson, None
    enrolment = get_object_or_404(Enrolment, course=course, student=user, course__published=True)
    progress, _ = LessonProgress.objects.select_related("enrolment").get_or_create(enrolment=enrolment, lesson=lesson)
    progress.lesson = lesson
    return lesson, progress


@login_required
@require_GET
def lesson(request, pk, form=None):
    lesson, progress = open_lesson(request.user, pk)
    order = list(lesson.module.course.lessons())
    i = order.index(lesson)
    quiz = form or (quiz_form(lesson)() if lesson.questions.exists() else None)
    done = set(progress.enrolment.lesson_progress.filter(done_at__isnull=False).values_list("lesson_id", flat=True)) if progress else set()
    context = {
        "lesson": lesson, "course": lesson.module.course, "progress": progress, "quiz": quiz, "lessons": order, "done": done,
        "before": order[i - 1] if i else None, "after": order[i + 1] if i + 1 < len(order) else None,
    }
    return render(request, "courses/lesson.html", context)


@login_required
@require_safe
def video(request, pk):
    lesson, _ = open_lesson(request.user, pk)
    if not lesson.video:
        raise Http404
    return serve_range(request, lesson.video)


@login_required
@require_POST
def report(request, pk):
    """The player says which stretch was just watched. It can't claim more than there has been time to watch."""
    with transaction.atomic():
        lesson, progress = open_lesson(request.user, pk)
        if progress is None:
            return JsonResponse({"share": 0, "done": False})
        try:
            data = json.loads(request.body)
            start, end = float(data["from"]), float(data["to"])
            if not (math.isfinite(start) and math.isfinite(end) and 0 <= start <= end <= lesson.duration + 1):
                raise ValueError
        except (ValueError, KeyError, TypeError):
            return JsonResponse({"error": "Send from and to, in seconds."}, status=400)
        now = timezone.now()
        since = (now - progress.reported_at).total_seconds()
        if end - start <= since * FASTEST + SLACK:
            progress.spans = watched.add(progress.spans, start, min(end, lesson.duration))
        progress.position = end
        progress.reported_at = now
        progress.update_done()
    return JsonResponse({"share": round(progress.watched_share(), 3), "done": progress.done_at is not None})


@login_required
@require_POST
def answer(request, pk):
    with transaction.atomic():
        chosen, progress = open_lesson(request.user, pk)
        form = quiz_form(chosen)(request.POST)
        if progress is None or not form.fields:
            raise PermissionDenied
        if form.is_valid():
            picked = [int(v) for v in form.cleaned_data.values()]
            right = Choice.objects.filter(pk__in=picked, correct=True, question__lesson=chosen).count()
            score = 100 * right // len(picked)
            progress.best_score = max(progress.best_score or 0, score)
            progress.update_done()
    if not form.is_valid():
        messages.error(request, "Answer every question first.")
    elif score >= chosen.pass_mark:
        messages.success(request, f"You scored {score}%. That is a pass.")
    else:
        messages.error(request, f"You scored {score}%, and {chosen.pass_mark}% is needed. Look over the lesson and try again.")
    return redirect(chosen)


@login_required
@require_POST
def mark_read(request, pk):
    lesson, progress = open_lesson(request.user, pk)
    if progress:
        progress.read_at = progress.read_at or timezone.now()
        progress.update_done()
        following = progress.enrolment.next_lesson()
        if following:
            return redirect(following)
    return redirect(lesson.module.course)


# ---- For teachers ----


@login_required
def teach(request):
    if not request.user.teaches:
        raise PermissionDenied
    form = CourseForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.instance.teacher = request.user
        return redirect("edit_course", form.save().pk)
    courses = request.user.courses_taught.annotate(size=Count("modules__lessons", distinct=True), joined=Count("enrolments", distinct=True))
    return render(request, "courses/teach.html", {"courses": courses, "form": form})


def my_course(request, pk):
    # Someone else's course looks the same as one that doesn't exist.
    return get_object_or_404(Course, pk=pk, teacher=request.user)


@login_required
def edit_course(request, pk):
    course = my_course(request, pk)
    form = CourseForm(request.POST or None, instance=course)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Saved.")
        return redirect("edit_course", pk)
    modules = course.modules.prefetch_related("lessons")
    return render(request, "courses/edit_course.html", {"course": course, "form": form, "modules": modules, "module_form": ModuleForm()})


@login_required
@require_POST
def publish(request, pk):
    course = my_course(request, pk)
    if not course.published and not course.lessons().exists():
        messages.error(request, "Add a lesson before you publish.")
    else:
        course.published = not course.published
        course.save(update_fields=["published"])
        messages.success(request, "Students can find it now." if course.published else "It is hidden. Students keep their progress.")
    return redirect("edit_course", pk)


@login_required
@require_POST
def add_module(request, pk):
    form = ModuleForm(request.POST, instance=Module(course=my_course(request, pk)))
    if form.is_valid():
        form.save()
    return redirect("edit_course", pk)


@login_required
def edit_lesson(request, module=None, pk=None):
    if pk:
        lesson = get_object_or_404(Lesson, pk=pk, module__course__teacher=request.user)
    else:
        lesson = Lesson(module=get_object_or_404(Module, pk=module, course__teacher=request.user))
    form = LessonForm(request.POST or None, request.FILES or None, instance=lesson)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        messages.success(request, "Saved.")
        return redirect("edit_lesson", pk=saved.pk)
    return render(request, "courses/edit_lesson.html", {"lesson": lesson, "course": lesson.module.course, "form": form, "question_form": QuestionForm()})


@login_required
@require_POST
def add_question(request, pk):
    lesson = get_object_or_404(Lesson, pk=pk, module__course__teacher=request.user)
    form = QuestionForm(request.POST)
    if not form.is_valid():
        return render(request, "courses/edit_lesson.html", {"lesson": lesson, "course": lesson.module.course, "form": LessonForm(instance=lesson), "question_form": form})
    with transaction.atomic():
        question = Question.objects.create(lesson=lesson, text=form.cleaned_data["text"])
        Choice.objects.create(question=question, text=form.cleaned_data["right"], correct=True)
        Choice.objects.bulk_create(Choice(question=question, text=t) for t in form.cleaned_data["wrong"])
    return redirect("edit_lesson", pk=pk)


PARTS = {"module": (Module, "course__teacher"), "lesson": (Lesson, "module__course__teacher"), "question": (Question, "lesson__module__course__teacher")}


@login_required
@require_POST
def change_part(request, kind, pk, action):
    """Moves a module, lesson or question up or down, or deletes it."""
    model, owner = PARTS[kind]
    part = get_object_or_404(model, pk=pk, **{owner: request.user})
    back = ("edit_lesson", part.lesson_id) if kind == "question" else ("edit_course", part.course_id if kind == "module" else part.module.course_id)
    if action == "delete":
        part.delete()
    else:
        part.move(-1 if action == "up" else 1)
    return redirect(back[0], pk=back[1])


@login_required
@require_GET
def students(request, pk):
    course = my_course(request, pk)
    lessons = course.lessons().count()
    rows = course.enrolments.select_related("student").annotate(done=Count("lesson_progress", filter=Q(lesson_progress__done_at__isnull=False))).order_by("student__name")
    if request.GET.get("format") == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="course-{pk}-students.csv"'})
        out = csv.writer(response)
        out.writerow(["name", "email", "joined", "lessons_done", "lessons", "finished"])
        for e in rows:
            name = f"'{e.student.name}" if e.student.name[:1] in "=+-@" else e.student.name  # not a formula in a spreadsheet
            out.writerow([name, e.student.email, e.joined_at.date(), e.done, lessons, e.finished_at.date() if e.finished_at else ""])
        return response
    return render(request, "courses/students.html", {"course": course, "rows": rows, "lessons": lessons})
