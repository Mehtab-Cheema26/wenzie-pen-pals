# Wenzie

Wenzie is a pen-pal website for meeting someone through a letter. You write the introduction, Wenzie picks a recipient, and that person decides whether they’d like to keep talking. A first letter can be as simple as “What’s a book you wish you could read for the first time again?”

## Demo

[![Animated walkthrough of Rowan sending an introductory letter and Sage accepting and replying](assets/wenzie-demo.gif)](assets/wenzie-demo.mp4)

Follow a letter from Rowan’s desk to Sage’s inbox and see their first replies. The walkthrough uses two fictional pen pals. [Watch the captioned demo (MP4, 21 seconds)](assets/wenzie-demo.mp4).

## How Wenzie works

1. **Write at the Letter desk.** Start a draft before signing in. When you’re ready to send, sign in or create an account in the same browser tab and your words will still be there. Wenzie delivers the letter to a random member, skipping your existing pen pals and anyone who already has a pending introduction with you.
2. **Check your mail.** The recipient sees the letter in **Incoming**, where they can read it and choose **Accept letter** or **Decline**. As the writer, you can open the **Outbox** on your Letter desk to see whether your letter is pending, accepted, or declined.
3. **Keep in touch.** Accepting adds each person to the other’s **Inbox** as a pen pal. The original letter appears at the start of the conversation. You can reply in real time, come back to your chat history, and see which pen pals have sent unread messages.

## Run locally

Run these commands from the repository root on Windows with Python 3.13 installed.

```powershell
cd Wenzie
py -3.13 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python manage.py migrate
.\.venv\Scripts\python manage.py runserver
```

To try the whole exchange on a fresh installation, register two accounts in separate browser profiles. Send a letter from the first account, then open **Incoming** in the second profile to accept it and reply. [Open the local Letter desk](http://127.0.0.1:8000/letter/).

The site runs on Django. Local development uses SQLite to store letters and chat history, and Django Channels with an in-memory channel layer for live chat. Run the workflow tests with `.\.venv\Scripts\python manage.py test send`.

## Refresh the demo

From the repository root, use the virtual environment created above, an installed copy of Chrome, and FFmpeg on your path. The first command installs the capture tools. The second rebuilds both media files at the paths used by this README.

```powershell
.\Wenzie\.venv\Scripts\python -m pip install "playwright>=1.48" "Pillow>=10.1"
.\Wenzie\.venv\Scripts\python tools/demo/render.py --channel chrome
```

Each run creates a temporary local database and fresh browser sessions for Rowan and Sage. It captures the app viewport and discards the database and intermediate frames when it finishes. To change the exchange, edit the [sample letters](tools/demo/capture.py). To change the framing, captions, or timing, edit the [video sequence](tools/demo/render.py).

## Server configuration

Set `DJANGO_SECRET_KEY` to a stable, privately stored random value for deployment. Configure `DJANGO_ALLOWED_HOSTS` with your comma-separated hostnames and `DJANGO_CSRF_TRUSTED_ORIGINS` with any trusted origins your proxy setup requires. Set `DJANGO_DEBUG=0` on the deployed service.

Use `WENZIE_DB_PATH` to place the SQLite file on a persistent volume. For live delivery across multiple server processes, set `REDIS_URL` to a shared Redis service. Run migrations and `python manage.py collectstatic --noinput` before starting the ASGI application, `Wenzie.asgi:application`.

## Artwork and fonts

The envelope artwork includes the U.S. Post Office’s 1927 airmail stamp, scanned by Gwillhickers. [Original stamp](https://commons.wikimedia.org/wiki/File:Spirit_of_St_Louis_1927_Issue-10c.jpg).

The bundled DM Sans and DM Serif Text fonts include their licenses in the [fonts directory](Wenzie/send/static/send/fonts/).
