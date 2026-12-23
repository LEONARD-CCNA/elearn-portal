from django.urls import path, re_path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("courses/<int:pk>/", views.course, name="course"),
    path("courses/<int:pk>/enrol/", views.enrol, name="enrol"),
    path("lessons/<int:pk>/", views.lesson, name="lesson"),
    path("lessons/<int:pk>/video", views.video, name="video"),
    path("lessons/<int:pk>/watched", views.report, name="report"),
    path("lessons/<int:pk>/quiz", views.answer, name="answer"),
    path("lessons/<int:pk>/read", views.mark_read, name="mark_read"),
    path("certificates/<str:code>/", views.certificate, name="certificate"),
    path("teach/", views.teach, name="teach"),
    path("teach/courses/<int:pk>/", views.edit_course, name="edit_course"),
    path("teach/courses/<int:pk>/publish", views.publish, name="publish"),
    path("teach/courses/<int:pk>/modules", views.add_module, name="add_module"),
    path("teach/courses/<int:pk>/students/", views.students, name="students"),
    path("teach/modules/<int:module>/lessons/new/", views.edit_lesson, name="new_lesson"),
    path("teach/lessons/<int:pk>/", views.edit_lesson, name="edit_lesson"),
    path("teach/lessons/<int:pk>/questions", views.add_question, name="add_question"),
    re_path(r"^teach/(?P<kind>module|lesson|question)/(?P<pk>\d+)/(?P<action>up|down|delete)$", views.change_part, name="change_part"),
]
