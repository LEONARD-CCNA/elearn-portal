from django.contrib import admin

from .models import Course, Enrolment

admin.site.site_header = admin.site.site_title = "E-learning portal"


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ["title", "teacher", "published"]
    list_filter = ["published"]
    search_fields = ["title"]


@admin.register(Enrolment)
class EnrolmentAdmin(admin.ModelAdmin):
    list_display = ["student", "course", "joined_at", "finished_at"]
    list_select_related = ["student", "course"]
