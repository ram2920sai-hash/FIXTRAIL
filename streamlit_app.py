import base64
import io
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import streamlit as st
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
HERO_VIDEO = (
    "https://d8j0ntlcm91z4.cloudfront.net/user_38xzZboKViGWJOttwIXH07lWA1P/"
    "hf_20260315_073750_51473149-4350-4920-ae24-c8214286f323.mp4"
)
STUDIO_STYLE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Poppins:wght@400;500;600&family=Source+Serif+4:ital,wght@1,500&display=swap');
.stApp { background: radial-gradient(ellipse at 75% 15%, #464943, #171917 62%, #101110); }
.stApp, .stApp h1, .stApp h2, .stApp h3, .stApp p, .stApp label, .stApp button {
  font-family: 'Poppins', system-ui, sans-serif;
}
[data-testid='stHeader'] { background: transparent; }
[data-testid='stMainBlockContainer'] { max-width: 1440px; padding: 2.65rem clamp(1rem, 4vw, 4rem) 3rem; }
.fixtrail-backdrop { position: fixed; inset: 0; pointer-events: none; z-index: -1; isolation: isolate; }
.fixtrail-backdrop video { width: 100%; height: 100%; object-fit: cover; filter: grayscale(1); }
.fixtrail-backdrop::after { content: ''; position: absolute; inset: 0;
  background: linear-gradient(100deg, #121412b8, #191b1980 58%, #0f100f9e); }
.stApp > [data-testid='stAppViewContainer'] { isolation: isolate; }
.st-key-studio-header { padding: .25rem 0 .55rem; }
.fixtrail-brand { display: flex; align-items: center; gap: .65rem; font-weight: 600; font-size: 1.3rem; }
.fixtrail-brand span { display: grid; place-items: center; width: 2rem; height: 2rem; border-radius: .72rem;
  background: #ffffff18; box-shadow: inset 0 0 0 1px #ffffff46; }
.st-key-studio-left, .st-key-studio-right, .st-key-assessment-result {
  padding: clamp(1.1rem, 3vw, 2.8rem); border-radius: 1.6rem;
  background: linear-gradient(140deg, #ffffff20, #ffffff0a 55%, #ffffff13);
  box-shadow: inset 0 0 0 1px #ffffff38, 0 16px 46px #0003;
  backdrop-filter: blur(24px); -webkit-backdrop-filter: blur(24px);
}
.st-key-studio-left h1 { margin: .2rem 0 .8rem; padding: 0; color: #fff;
  font-size: clamp(2.35rem, 5vw, 5.2rem); font-weight: 500; line-height: 1.05; letter-spacing: -.065em; }
.st-key-studio-left h1 em { font-family: 'Source Serif 4', Georgia, serif; font-weight: 500; color: #e7e7e7; }
.fixtrail-kicker { color: #e1e1e1; font-size: .72rem; letter-spacing: .15em; text-transform: uppercase; }
.fixtrail-intro { max-width: 34rem; color: #eee; line-height: 1.65; }
.fixtrail-shelf { display: grid; grid-template-columns: repeat(2,minmax(0,1fr)); gap: .7rem; }
.fixtrail-shelf section { padding: 1rem; border-radius: 1rem; background: #ffffff12;
  box-shadow: inset 0 0 0 1px #ffffff30; }
.fixtrail-shelf section:last-child { grid-column: 1 / -1; }
.fixtrail-shelf h3 { margin: 0 0 .35rem; padding: 0; font-size: .99rem; font-weight: 600; }
.fixtrail-shelf p { margin: 0; color: #e5e5e5; font-size: .86rem; }
.st-key-auth-panel [data-testid='stForm'] { border: 0; padding: 0; }
.st-key-studio-left [data-testid='stFileUploaderDropzone'] { background: #0c0d0c60; border-radius: 1rem; }
.st-key-studio-left button, .st-key-studio-header button { border-radius: 999px; }
@media (max-width: 640px) { .fixtrail-shelf { grid-template-columns: 1fr; } }
@media (prefers-reduced-motion: reduce) { .fixtrail-backdrop video { display: none; } }
</style>
"""
GEMINI_URL = (
    "https://generativelanguage.googleapis.com/v1beta/models/"
    "gemini-3.5-flash-lite:generateContent"
)
OUTCOMES = {
    "undamaged": "Damage not found in this photo.",
    "human": "Human photo detected. Please upload a product photo.",
    "unclear": "Photo unclear. Try a sharper close-up in good light.",
    "unsupported": "Please upload a photo of a repairable consumer product.",
}


class ServiceError(Exception):
    def __init__(self, status):
        super().__init__(status)
        self.status = status


def setting(name):
    if value := os.environ.get(name, "").strip():
        return value
    try:
        return str(st.secrets.get(name, "")).strip()
    except FileNotFoundError:
        return ""


def request_json(url, headers, payload=None, method=None):
    body = json.dumps(payload).encode("utf-8") if payload is not None else None
    request = Request(url, body, {"Content-Type": "application/json", **headers}, method=method)
    try:
        with urlopen(request, timeout=45) as result:
            data = result.read()
    except HTTPError as error:
        raise ServiceError(error.code) from None
    except (URLError, TimeoutError):
        raise ServiceError(0) from None
    return json.loads(data) if data else None


def read_photo(upload):
    with Image.open(upload) as source:
        if source.width * source.height > 25_000_000:
            raise ValueError("This photo is too large. Resize it and try again.")
        image = ImageOps.exif_transpose(source).convert("RGB")
    image.thumbnail((1000, 1000))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=85)
    return buffer.getvalue()


def assess(image, key):
    prompt = (ROOT / "repair_prompt.txt").read_text(encoding="utf-8-sig")
    payload = {
        "contents": [{"parts": [
            {"text": prompt},
            {"inlineData": {
                "mimeType": "image/jpeg",
                "data": base64.b64encode(image).decode("ascii"),
            }},
        ]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    response = request_json(GEMINI_URL, {"x-goog-api-key": key}, payload)
    parts = response["candidates"][0]["content"]["parts"]
    report = json.loads("".join(part.get("text", "") for part in parts if not part.get("thought")))
    if report["status"] == "damaged":
        if not all(isinstance(report.get(field), str) and report[field] for field in
                   ("title", "part", "evidence", "change")):
            raise ValueError("Incomplete report")
        if not isinstance(report.get("steps"), list) or not report["steps"]:
            raise ValueError("Missing repair steps")
        if not isinstance(report.get("options"), list):
            raise ValueError("Missing part options")
    return report


def inr(value):
    if not isinstance(value, list) or len(value) != 2:
        return "Quote needed"
    low, high = value
    if any(type(n) is not int or n < 0 for n in value) or low > high:
        return "Quote needed"
    return f"₹{low:,} – ₹{high:,}"


def show_report(report):
    if report["status"] != "damaged":
        st.info(OUTCOMES.get(report["status"], "No assessment is available for this photo."))
        return
    st.subheader(report["title"])
    st.write(report["evidence"])
    st.markdown("**Part to check or replace**")
    st.write(report["part"])
    st.write(report["change"])
    st.subheader("Repair process")
    for number, step in enumerate(report["steps"], 1):
        st.write(f"{number}. {step}")
    st.subheader("Replacement options")
    if report["options"]:
        st.table([{
            "Brand": option.get("brand", ""),
            "Quality": option.get("tier", ""),
            "Part estimate": inr(option.get("estimate")),
            "What to check": option.get("notes", ""),
        } for option in report["options"] if isinstance(option, dict)])
    st.write(f"Estimated labour: {inr(report.get('labour'))}")
    st.caption("Indicative estimates. Confirm the exact model and get a workshop quote.")


def login(call_supabase):
    sign_in, create_account = st.tabs(["Sign in", "Create account"])
    for tab, mode in ((sign_in, "login"), (create_account, "register")):
        with tab, st.form(mode):
            name = st.text_input("Name", max_chars=60) if mode == "register" else ""
            email = st.text_input("Email", max_chars=254)
            password = st.text_input("Password", type="password", max_chars=128)
            if not st.form_submit_button("Sign in" if mode == "login" else "Create account"):
                continue
            if not email.strip() or not password or (mode == "register" and (len(password) < 8 or not name.strip())):
                st.warning("Enter your email and password. New accounts need a name and at least 8 password characters.")
                continue
            data = {"email": email.strip(), "password": password}
            try:
                if mode == "register":
                    data["data"] = {"name": name.strip()}
                    session = call_supabase("/auth/v1/signup", payload=data)
                else:
                    session = call_supabase("/auth/v1/token?grant_type=password", payload=data)
            except ServiceError as error:
                if error.status == 429:
                    st.error("Too many attempts. Wait and try again.")
                elif mode == "login" and error.status in (400, 401, 403):
                    st.error("Sign-in failed. Check your email, password and email confirmation.")
                else:
                    st.error("Account request failed. Check the Supabase configuration or try again.")
                continue
            if session.get("access_token"):
                st.session_state["auth"] = session
                st.rerun()
            st.success("Check your inbox to confirm your email, then sign in.")


def workshop(call_supabase):
    path = "/rest/v1/fixtrail_jobs"
    try:
        jobs = call_supabase(path + "?select=id,title,stages&order=created_at.desc") or []
    except ServiceError:
        st.info("Workshop storage is unavailable. The project owner can enable it with supabase-setup.sql.")
        return
    with st.form("new-job", clear_on_submit=True):
        title = st.text_input("Item name", max_chars=100)
        issue = st.text_area("Reported issue", max_chars=1000)
        if st.form_submit_button("Create repair") and title.strip() and issue.strip():
            try:
                call_supabase(path, payload={
                    "title": title.strip(), "stages": [{"stage": "Inspection", "note": issue.strip()}],
                })
                st.rerun()
            except ServiceError:
                st.error("Could not save the repair.")
    for job in jobs:
        with st.expander(job["title"]):
            for entry in job["stages"]:
                st.write(f"**{entry['stage']}** · {entry['note']}")
            with st.form("job-" + job["id"], clear_on_submit=True):
                stage = st.selectbox("Stage", ["Inspection", "In progress", "Ready for pickup", "Picked up"])
                note = st.text_area("Technician note", max_chars=1000)
                if st.form_submit_button("Add update") and note.strip():
                    update = job["stages"] + [{"stage": stage, "note": note.strip()}]
                    try:
                        call_supabase(path + "?id=eq." + job["id"], payload={"stages": update}, method="PATCH")
                        st.rerun()
                    except ServiceError:
                        st.error("Could not save the update.")


def main():
    st.set_page_config(page_title="FixTrail · Repair studio", page_icon="✳", layout="wide")
    st.html(STUDIO_STYLE)
    if not st.session_state.get("pause-background"):
        st.html(f'''<div class="fixtrail-backdrop" aria-hidden="true">
          <video src="{HERO_VIDEO}" autoplay muted loop playsinline preload="metadata"></video>
        </div>''')
    gemini_key = setting("GEMINI_API_KEY")
    supabase_url = setting("SUPABASE_URL").rstrip("/")
    public_key = setting("SUPABASE_PUBLISHABLE_KEY")

    def call_supabase(path, payload=None, method=None):
        session = st.session_state.get("auth")
        headers = {"apikey": public_key}
        if session:
            headers["Authorization"] = "Bearer " + session["access_token"]
        return request_json(supabase_url + path, headers, payload, method)

    session = st.session_state.get("auth")
    with st.container(key="studio-header"):
        brand, navigation, account = st.columns([2, 3, 1], vertical_alignment="center")
        with brand:
            st.html('<div class="fixtrail-brand"><span aria-hidden="true">✳</span>FixTrail.</div>')
        with navigation:
            page = "Photo assessment"
            if session:
                page = st.radio("Studio navigation", [page, "Workshop records"],
                                horizontal=True, label_visibility="collapsed")
        with account:
            if session and st.button("Sign out"):
                try:
                    call_supabase("/auth/v1/logout?scope=local", payload={})
                except ServiceError:
                    st.session_state["signout_notice"] = True
                for key in ("auth", "report", "photo"):
                    st.session_state.pop(key, None)
                st.rerun()

    if st.session_state.pop("signout_notice", False):
        st.warning("Local session cleared. Server sign-out could not be confirmed.")

    main_panel, side_panel = st.columns([1.1, 0.9], gap="medium")
    with main_panel, st.container(key="studio-left"):
        if session and page == "Workshop records":
            st.html('<p class="fixtrail-kicker">FixTrail / Workshop</p><h1>Workshop <em>records.</em></h1>')
            workshop(call_supabase)
        else:
            st.html('''<p class="fixtrail-kicker">FixTrail / Photo assessment</p>
                <h1>From damage<br>to a <em>repair plan.</em></h1>
                <p class="fixtrail-intro">Upload one product photo to identify visible damage,
                see repair steps and compare replacement costs in rupees.</p>''')
            if not (supabase_url.startswith("https://") and public_key):
                st.info("Account setup is pending. Add the Supabase URL and publishable key in Streamlit Secrets.")
            elif not session:
                with st.container(key="auth-panel"):
                    login(call_supabase)
            else:
                photo_assessment(gemini_key)
    with side_panel, st.container(key="studio-right"):
        if session and page == "Photo assessment" and "photo" in st.session_state:
            st.image(st.session_state["photo"], caption="Assessed product photo")
        elif session and page == "Workshop records":
            st.html('''<p class="fixtrail-kicker">Workshop</p><div class="fixtrail-shelf">
                <section><h3>Inspection</h3><p>Record the reported issue and initial findings.</p></section>
                <section><h3>Updates</h3><p>Add a technician note as the repair progresses.</p></section>
                <section><h3>Pickup</h3><p>Mark completed repairs ready for their owner.</p></section>
            </div>''')
        else:
            st.html('''<p class="fixtrail-kicker">Repair studio</p><div class="fixtrail-shelf">
                <section><h3>Repair steps</h3><p>From inspection through final checks.</p></section>
                <section><h3>Part estimates</h3><p>Compare brands and estimated costs in rupees.</p></section>
                <section><h3>Workshop records</h3><p>Track repairs and technician updates in your account.</p></section>
            </div>''')
        st.toggle("Pause background", key="pause-background")
    if session and page == "Photo assessment" and "report" in st.session_state:
        with st.container(key="assessment-result"):
            show_report(st.session_state["report"])


def photo_assessment(gemini_key):
    if not gemini_key:
        st.info("Live assessment setup is pending. Add the Gemini key in Streamlit Secrets.")
    upload = st.file_uploader("Upload product photo", type=["jpg", "jpeg", "png", "webp"], max_upload_size=10)
    if upload and st.button("Analyze photo", type="primary", disabled=not gemini_key):
        st.session_state.pop("report", None)
        st.session_state.pop("photo", None)
        try:
            image = read_photo(upload)
            with st.spinner("Checking the photo…"):
                result = assess(image, gemini_key)
            st.session_state["report"] = result
            st.session_state["photo"] = image
        except ServiceError as error:
            st.error("Gemini quota reached. Try again later." if error.status == 429 else
                     "Gemini could not process the photo. Check API access or try again.")
        except (ValueError, OSError, KeyError, TypeError, IndexError):
            st.error("Could not read the photo or assessment. Try another image.")


if __name__ == "__main__":
    main()
