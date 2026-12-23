import io
import json
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.test import SimpleTestCase
from django.utils import timezone

from courses import mp4, watched
from courses.models import LessonProgress, check_video

from .base import VIDEO, PortalTest, upload


class Mp4Test(SimpleTestCase):
    def test_reads_the_length_from_the_file(self):
        self.assertAlmostEqual(mp4.duration(io.BytesIO(VIDEO)), 24, delta=0.2)

    def test_refuses_other_and_damaged_files(self):
        for data in (b"", b"GIF89a" + b"\0" * 50, b"\x1aE\xdf\xa3webm" * 20, VIDEO[:400], VIDEO[:20] + b"\xff" * 40):
            with self.subTest(data[:12]), self.assertRaises(mp4.NotMp4):
                mp4.duration(io.BytesIO(data))

    def test_an_upload_is_checked(self):
        with self.assertRaisesMessage(ValidationError, "MP4"):
            check_video(upload(b"not a video at all", "sneaky.mp4"))


class WatchedTest(SimpleTestCase):
    def test_joins_stretches_and_counts_repeats_once(self):
        spans = []
        for a, b in [(0, 5), (10, 15), (4, 8), (10, 12), (8.3, 9.8)]:
            spans = watched.add(spans, a, b)
        self.assertEqual(spans, [[0, 15]])
        self.assertEqual(watched.add([[0, 5]], 10, 12), [[0, 5], [10, 12]])
        self.assertEqual(watched.seconds([[0, 5], [10, 12]]), 7)


class StreamTest(PortalTest):
    def get(self, value=None):
        return self.client.get(f"/lessons/{self.film.pk}/video", headers={"range": value} if value else {})

    def test_sends_the_whole_file_or_the_part_asked_for(self):
        self.join()
        whole = self.get()
        self.assertEqual((whole.status_code, b"".join(whole.streaming_content)), (200, VIDEO))
        n = len(VIDEO)
        for ask, start, end in [("bytes=0-99", 0, 99), ("bytes=1000-", 1000, n - 1), ("bytes=-50", n - 50, n - 1), (f"bytes=10-{n * 2}", 10, n - 1)]:
            with self.subTest(ask):
                part = self.get(ask)
                self.assertEqual((part.status_code, part["Content-Range"]), (206, f"bytes {start}-{end}/{n}"))
                self.assertEqual(b"".join(part.streaming_content), VIDEO[start : end + 1])
        self.assertEqual(self.get(f"bytes={n}-").status_code, 416)

    def test_only_people_on_the_course_can_watch(self):
        self.assertEqual(self.get().status_code, 302)
        self.client.force_login(self.student)
        self.assertEqual(self.get().status_code, 404)
        self.client.force_login(self.teacher)
        self.assertEqual(self.get().status_code, 200)
        self.client.force_login(self.other_teacher)
        self.assertEqual(self.get().status_code, 404)


class WatchingTest(PortalTest):
    def report(self, start, end, seconds_later=60):
        LessonProgress.objects.update(reported_at=timezone.now() - timedelta(seconds=seconds_later))
        return self.client.post(f"/lessons/{self.film.pk}/watched", json.dumps({"from": start, "to": end}), "application/json")

    def setUp(self):
        self.enrolment = self.join()
        self.client.get(self.film.get_absolute_url())

    def test_a_video_counts_once_nearly_all_of_it_was_played(self):
        self.assertFalse(self.report(0, 10).json()["done"])
        self.assertFalse(self.report(15, 24).json()["done"], "a skipped part is not watched")
        self.assertEqual(self.report(9, 15).json(), {"share": 1.0, "done": True})

    def test_nobody_can_claim_more_than_there_was_time_for(self):
        self.assertEqual(self.report(0, 24, seconds_later=2).json(), {"share": 0, "done": False})

    def test_nonsense_is_refused(self):
        for start, end in [(5, 1), (-1, 3), (0, 9999), ("a", 2), (float("nan"), 2)]:
            with self.subTest(start=start, end=end):
                self.assertEqual(self.report(start, end).status_code, 400)

    def test_the_player_carries_on_where_it_stopped(self):
        self.report(0, 7.5)
        self.assertContains(self.client.get(self.film.get_absolute_url()), 'data-position="7.50"')
