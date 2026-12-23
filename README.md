# elearn-portal

A place to teach and take courses online. Teachers build a course from video, notes and quizzes. Students join, learn at their own pace, pick a video up where they left it, and get a certificate at the end. Python with Django and SQLite, and a little plain JavaScript for the player.

It grew out of a software project management assignment at KCA University, which planned an e-learning system in three parts: accounts, course management and video. The plan stopped on paper, and this is the system. The people and the course in the demo are made up.

## Try it

You need Python 3.10 or later.

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py demo
python manage.py runserver
```

Open http://localhost:8000 and sign in as `student@example.com` or `teacher@example.com`. The password is `demo-password-1`. The demo course has a short video, some reading and a two-question quiz.

## What each person can do

| | |
| --- | --- |
| **Student** | Search courses, join one, watch, read, take quizzes as often as needed, see progress, get a certificate with its own web address |
| **Teacher** | Build a course from modules and lessons, upload MP4 videos, write quizzes, put things in order, hide a course until it is ready, see how far each student has got |
| **Administrator** | Everything in Django's admin site, and the only one who can make somebody a teacher |

## How "watched" is worked out

A video lesson counts once 90% of it has been played. Dragging the slider to the end does not do it.

The player reports each stretch that was really played, such as 12.0 to 16.1 seconds. The server joins the stretches that touch, so watching the same part twice counts once:

```text
played     0 ─────── 10          30 ───── 45
then            8 ───────── 25
kept       0 ────────────── 25   30 ───── 45     40 of 60 seconds: 67%
```

The browser's word is not enough on its own. The server knows how long it is since the last report, and refuses a stretch that could not have been played in that time, even at double speed.

## Video without a public address

Videos are stored outside the static files and are only sent by a view that checks who is asking: students on the course, its teacher and administrators. The view answers HTTP range requests, which is what lets a browser jump to the middle of a long video without downloading the start. Safari will not play one at all without it.

An upload is read before it is accepted. The length comes from the MP4's own header, so a renamed text file, or a video cut short, is refused with a reason.

## Rules the code keeps

- Right answers never reach the browser. The page is sent choices with no hint of which is right, and the server marks them.
- A lower score later does not take away a pass.
- A lesson with a video or a quiz can't be finished by pressing "I have read this".
- A teacher can only see and change their own courses, and nobody can sign up as a teacher.
- A hidden course looks like a missing page to everyone but its teacher.

## Putting it on a server

```bash
DEBUG=0 SECRET_KEY=... ALLOWED_HOSTS=courses.example.com python manage.py collectstatic
```

Run it with any WSGI server behind a web server that handles HTTPS and serves `staticfiles/`. `DB_PATH` and `MEDIA_ROOT` say where the database and the videos are kept.

## Tests

```bash
python manage.py test            # accounts, courses, quizzes, watching and video ranges
cd e2e && npm ci && npm test     # a whole course in Chrome, video included
```

## Not covered

- Videos are sent as uploaded. There are no lower-quality copies for slow connections, which a busy site would want.
- No password reset by email, because no mail service is set up.
- No limit on sign-in attempts. Put one in the web server or add `django-axes` before opening it to the public.
