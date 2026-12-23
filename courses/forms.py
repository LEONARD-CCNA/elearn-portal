from django import forms

from .models import Course, Lesson, Module


class CourseForm(forms.ModelForm):
    class Meta:
        model = Course
        fields = ["title", "summary", "description"]


class ModuleForm(forms.ModelForm):
    class Meta:
        model = Module
        fields = ["title"]


class LessonForm(forms.ModelForm):
    class Meta:
        model = Lesson
        fields = ["title", "video", "text", "pass_mark"]
        widgets = {"video": forms.ClearableFileInput(attrs={"accept": "video/mp4"})}
        labels = {"video": "Video (MP4)", "text": "Notes", "pass_mark": "Quiz pass mark, %"}
        help_texts = {"video": "Its length is read from the file."}

    def clean_pass_mark(self):
        mark = self.cleaned_data["pass_mark"]
        if not 1 <= mark <= 100:
            raise forms.ValidationError("Give a percentage from 1 to 100.")
        return mark


class QuestionForm(forms.Form):
    text = forms.CharField(label="Question", max_length=300)
    right = forms.CharField(label="Right answer", max_length=200)
    wrong = forms.CharField(label="Wrong answers, one on each line", widget=forms.Textarea(attrs={"rows": 3}))

    def clean_wrong(self):
        answers = [line.strip() for line in self.cleaned_data["wrong"].splitlines() if line.strip()]
        if any(len(a) > 200 for a in answers):
            raise forms.ValidationError("Keep each answer under 200 characters.")
        return answers

    def clean(self):
        data = super().clean()
        if data.get("right", "").lower() in {a.lower() for a in data.get("wrong", [])}:
            raise forms.ValidationError("The right answer is also listed as a wrong one.")
        return data


def quiz_form(lesson):
    """A form with one question to a field. Which answers are right stays on the server."""
    fields = {
        f"q{q.pk}": forms.ChoiceField(
            label=q.text,
            choices=sorted(((str(c.pk), c.text) for c in q.choices.all()), key=lambda c: c[1].lower()),
            widget=forms.RadioSelect,
        )
        for q in lesson.questions.prefetch_related("choices")
    }
    return type("QuizForm", (forms.Form,), fields)
