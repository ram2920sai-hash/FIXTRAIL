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
    st.set_page_config(page_title="FixTrail", page_icon="🔧", layout="wide")
    st.html("""<style>
      .stApp { background: radial-gradient(ellipse at 78% 12%, #333, #141414 70%); }
      .st-key-hero, .st-key-auth-panel { padding: 1.5rem; background: #ffffff0a;
        border-radius: 1.5rem; border: 1px solid #ffffff30; }
      .st-key-hero h1 { letter-spacing: -.045em; }
    </style>""")
    with st.container(key="hero"):
        st.title("FixTrail")
        st.subheader("From damage to a repair plan.")
        st.write("Upload a product photo to identify visible damage, see repair steps, and compare estimated costs in rupees.")

    gemini_key = setting("GEMINI_API_KEY")
    supabase_url = setting("SUPABASE_URL").rstrip("/")
    public_key = setting("SUPABASE_PUBLISHABLE_KEY")
    if not (supabase_url.startswith("https://") and public_key):
        st.info("Account setup is pending. Add the Supabase URL and publishable key in Streamlit Secrets.")
        return

    def call_supabase(path, payload=None, method=None):
        session = st.session_state.get("auth")
        headers = {"apikey": public_key}
        if session:
            headers["Authorization"] = "Bearer " + session["access_token"]
        return request_json(supabase_url + path, headers, payload, method)

    session = st.session_state.get("auth")
    if not session:
        with st.container(key="auth-panel"):
            login(call_supabase)
        return

    if st.sidebar.button("Sign out"):
        try:
            call_supabase("/auth/v1/logout?scope=local", payload={})
        except ServiceError:
            st.sidebar.warning("Local session cleared. Server sign-out could not be confirmed.")
        for key in ("auth", "report", "photo"):
            st.session_state.pop(key, None)
        st.rerun()

    scan, records = st.tabs(["Photo assessment", "Workshop records"])
    with scan:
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
        if "report" in st.session_state:
            st.image(st.session_state["photo"], caption="Assessed product photo", width=400)
            show_report(st.session_state["report"])
    with records:
        workshop(call_supabase)


if __name__ == "__main__":
    main()
