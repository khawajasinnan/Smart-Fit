"""Public pages the sign-in providers ask for (1 Dec 2026, Facebook Login going Live needs both):

GET /privacy         the privacy policy
GET /data-deletion   how to delete your data

Plain HTML from the gateway, so they work at https://<server>/privacy as soon as the backend is deployed.
Every statement matches what the code does: gateway/accounts.delete_user_completely removes the user's
files from every storage bucket and then the auth user (the database rows go with it, ON DELETE CASCADE).
The contact line appears only when SUPPORT_EMAIL is set.
"""

from __future__ import annotations

from html import escape

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from shared.config import settings

router = APIRouter(tags=["legal"])

_STYLE = """
body{font-family:system-ui,sans-serif;max-width:720px;margin:0 auto;padding:24px 16px;line-height:1.55;
color:#17131f;background:#fcf3ea}h1{font-size:28px}h2{font-size:19px;margin-top:28px}
a{color:#c2186f}li{margin:4px 0}.note{color:#5a5363;font-size:14px}
"""


def _page(title: str, body: str) -> HTMLResponse:
    contact = (f'<p>Questions: <a href="mailto:{escape(settings.support_email)}">{escape(settings.support_email)}</a></p>'
               if settings.support_email else "")
    return HTMLResponse(
        f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title} - SmartFit</title>'
        f"<style>{_STYLE}</style></head><body><h1>{title}</h1>{body}{contact}"
        f'<p class="note">SmartFit, a final year project. Last updated 1 December 2026.</p></body></html>')


@router.get("/privacy", response_class=HTMLResponse, include_in_schema=False)
async def privacy() -> HTMLResponse:
    return _page("Privacy policy", """
<p>SmartFit is a fashion app that recommends outfits from Pakistani stores, shows them on your own photo and
suggests hairstyles. This page says what we keep and why.</p>
<h2>What we keep</h2>
<ul>
<li><b>Your account:</b> name, email, username, date of birth and phone number. If you sign in with Google or
Facebook we receive your name, email and profile picture from them.</li>
<li><b>Your style profile:</b> gender, height, weight, body measurements, body shape, skin tone, culture and the
styles you like, and your profile photo.</li>
<li><b>What you do in the app:</b> your chats with the AI stylist, saved outfits, the products you love or
reject, ratings and comments.</li>
<li><b>Try-on and hairstyle photos:</b> used to make your picture. Kept to improve the try-on only if you tick
"Let SmartFit learn from this try-on".</li>
</ul>
<h2>Why</h2>
<p>To recommend clothes in your size and style, to show them on you, and to improve the recommendations from
your feedback. We never sell your data and never show you ads.</p>
<h2>Who processes it for us</h2>
<ul>
<li>Supabase: accounts, database and file storage.</li>
<li>Modal: the GPU servers that make try-on and hairstyle pictures from your photos.</li>
<li>Google Gemini: the AI stylist's replies to your chat messages (and photos you send in the chat).</li>
<li>Google and Facebook: only when you choose to sign in with them.</li>
</ul>
<h2>Your choices</h2>
<p>You can edit your profile at any time, and delete your account and everything in it from the app: see
<a href="/data-deletion">how to delete your data</a>. SmartFit is for people aged 15 and over.</p>
""")


@router.get("/data-deletion", response_class=HTMLResponse, include_in_schema=False)
async def data_deletion() -> HTMLResponse:
    return _page("Delete your data", """
<p>You can delete your SmartFit account and all its data yourself, at any time:</p>
<ol>
<li>Open the SmartFit app and sign in.</li>
<li>Go to <b>Profile</b>, then <b>Privacy &amp; security</b>.</li>
<li>Tap <b>Delete account</b>, type <b>DELETE</b> to confirm, and tap <b>Delete forever</b>.</li>
</ol>
<p>This removes, straight away and for good: your account and sign-in (also one made with Google or
Facebook), your profile and measurements, every photo you uploaded (profile, body scan, try-on, hairstyle,
chat), your chats, saved outfits, feedback and ratings.</p>
<p>If you signed in with Facebook you can also remove SmartFit in Facebook: <b>Settings &amp; privacy, Settings,
Apps and websites</b>. That stops Facebook sharing with SmartFit; delete the account in the app as above to
remove the data we hold.</p>
""")
