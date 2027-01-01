import base64
import io
import math
import smtplib
import struct
import wave
from datetime import datetime, timedelta, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import streamlit as st

# --- Page Configuration ---
st.set_page_config(
    page_title="Hello K ✨",
    page_icon="✨",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# --- Closing Time Configuration (IST) ---
# Override anytime in Streamlit Secrets with: CLOSING_TIME_IST = "YYYY-MM-DD HH:MM"
IST = timezone(timedelta(hours=5, minutes=30))
DEFAULT_CLOSING_STR = "2027-01-08 23:59"


def get_closing_status():
    """Returns (is_closed, closing_label, remaining_label) in IST."""
    raw_closing = st.secrets.get("CLOSING_TIME_IST", DEFAULT_CLOSING_STR)
    try:
        closing_dt = datetime.strptime(str(raw_closing).strip(), "%Y-%m-%d %H:%M").replace(
            tzinfo=IST
        )
    except ValueError:
        closing_dt = datetime.strptime(DEFAULT_CLOSING_STR, "%Y-%m-%d %H:%M").replace(
            tzinfo=IST
        )

    now_ist = datetime.now(IST)
    closing_label = closing_dt.strftime("%b %d, %Y · %I:%M %p IST").replace(" 0", " ")
    delta = closing_dt - now_ist

    if delta.total_seconds() <= 0:
        return True, closing_label, "Closed"

    total_minutes = int(delta.total_seconds() // 60)
    days, rem_min = divmod(total_minutes, 1440)
    hours, minutes = divmod(rem_min, 60)

    if days > 0:
        remaining = f"{days}d {hours}h left"
    elif hours > 0:
        remaining = f"{hours}h {minutes}m left"
    else:
        remaining = f"{max(1, minutes)}m left"

    return False, closing_label, remaining


# --- Session State Defaults ---
if "selection" not in st.session_state:
    st.session_state.selection = "Maybe"
if "submitted" not in st.session_state:
    st.session_state.submitted = False
if "submitted_choice" not in st.session_state:
    st.session_state.submitted_choice = None
if "submitted_suboption" not in st.session_state:
    st.session_state.submitted_suboption = None


# --- Built-in Ambient Background Music (No external URLs needed) ---
@st.cache_data(show_spinner=False)
def generate_ambient_music_b64():
    """Synthesizes a soft, seamless 12-second ambient chord loop (Fmaj7 - Em7 - Dm7 - Cmaj7)."""
    sample_rate = 16000
    chord_duration = 3.0
    chords = [
        [174.61, 220.00, 261.63, 329.63],  # Fmaj7
        [164.81, 196.00, 246.94, 293.66],  # Em7
        [146.83, 174.61, 220.00, 261.63],  # Dm7
        [130.81, 164.81, 196.00, 246.94],  # Cmaj7
    ]

    frames = bytearray()
    n_chord_samples = int(sample_rate * chord_duration)

    for chord in chords:
        for i in range(n_chord_samples):
            t = i / sample_rate
            # Smooth attack & release envelope for click-free looping
            env = math.sin(math.pi * (i / n_chord_samples)) ** 0.7
            # Subtle breathing tremolo
            lfo = 0.88 + 0.12 * math.sin(2.0 * math.pi * 0.35 * t)

            val = 0.0
            for idx, freq in enumerate(chord):
                # Warm fundamental + gentle 2nd harmonic
                weight = 1.0 if idx < 2 else 0.72
                tone = (
                    0.82 * math.sin(2.0 * math.pi * freq * t)
                    + 0.18 * math.sin(2.0 * math.pi * (freq * 2.0) * t)
                )
                val += weight * tone

            sample = val / len(chord) * env * lfo * 0.28
            int_sample = max(-32767, min(32767, int(sample * 32767)))
            frames.extend(struct.pack("<h", int_sample))

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))

    return base64.b64encode(buf.getvalue()).decode("ascii")


# --- Custom Styling ---
st.markdown(
    """
    <style>
    /* Clean up default Streamlit chrome */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {background: transparent !important;}

    /* Soft ambient backdrop */
    .stApp {
        background:
            radial-gradient(circle at 12% 10%, rgba(254, 243, 199, 0.55) 0%, transparent 42%),
            radial-gradient(circle at 88% 15%, rgba(224, 242, 254, 0.55) 0%, transparent 45%),
            radial-gradient(circle at 50% 90%, rgba(243, 232, 255, 0.45) 0%, transparent 50%),
            #f8fafc;
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
    }

    .block-container {
        max-width: 700px !important;
        padding-top: 2rem !important;
        padding-bottom: 3rem !important;
    }

    /* Music bar */
    .music-hint {
        font-size: 0.78rem;
        color: #64748b;
        margin-top: 0.25rem;
    }

    /* Closing countdown badge */
    .closing-pill {
        display: flex;
        justify-content: center;
        margin: -0.35rem 0 1.25rem 0;
    }
    .closing-badge {
        display: inline-flex;
        align-items: center;
        gap: 0.45rem;
        padding: 0.38rem 0.9rem;
        border-radius: 999px;
        font-size: 0.79rem;
        font-weight: 600;
        background: rgba(255, 255, 255, 0.85);
        border: 1px solid #cbd5e1;
        color: #334155;
        backdrop-filter: blur(8px);
    }
    .closing-badge strong {
        color: #4f46e5;
    }

    /* Step progress pills */
    .step-bar {
        display: flex;
        justify-content: center;
        gap: 0.6rem;
        margin: 0.75rem 0 1rem 0;
        flex-wrap: wrap;
    }
    .step-pill {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        padding: 0.35rem 0.85rem;
        border-radius: 999px;
        font-size: 0.78rem;
        font-weight: 600;
        letter-spacing: 0.01em;
        background: rgba(255, 255, 255, 0.78);
        border: 1px solid #e2e8f0;
        color: #64748b;
        backdrop-filter: blur(8px);
    }
    .step-pill.active {
        background: #0f172a;
        border-color: #0f172a;
        color: #ffffff;
    }
    .step-pill.done {
        background: #ecfdf5;
        border-color: #a7f3d0;
        color: #065f46;
    }

    /* Hero card */
    .hero-card {
        background: rgba(255, 255, 255, 0.93);
        border: 1px solid rgba(226, 232, 240, 0.95);
        border-radius: 22px;
        padding: 2.15rem 2.2rem 1.85rem 2.2rem;
        box-shadow: 0 18px 45px -20px rgba(15, 23, 42, 0.12);
        backdrop-filter: blur(12px);
        margin-bottom: 1.45rem;
        text-align: center;
    }
    .eyebrow {
        display: inline-block;
        font-size: 0.72rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.12em;
        color: #6366f1;
        background: #eef2ff;
        padding: 0.3rem 0.75rem;
        border-radius: 999px;
        margin-bottom: 0.9rem;
    }
    .hero-title {
        font-family: 'Iowan Old Style', 'Palatino Linotype', Georgia, serif;
        font-size: 2.5rem;
        font-weight: 600;
        color: #0f172a;
        margin: 0 0 0.7rem 0;
        line-height: 1.15;
    }
    .hero-subtitle {
        font-size: 0.98rem;
        line-height: 1.65;
        color: #475569;
        max-width: 520px;
        margin: 0 auto 1.25rem auto;
    }
    .question-banner {
        background: #f8fafc;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 1rem 1.25rem;
        font-size: 1.12rem;
        font-weight: 600;
        color: #0f172a;
        line-height: 1.45;
    }

    /* Section prompt */
    .section-label {
        font-size: 0.86rem;
        font-weight: 600;
        color: #475569;
        margin: 0.25rem 0 0.65rem 0;
        text-align: center;
        letter-spacing: 0.01em;
    }

    /* Choice buttons */
    div[data-testid="stHorizontalBlock"] button {
        border-radius: 14px !important;
        padding: 0.85rem 0.75rem !important;
        font-weight: 600 !important;
        font-size: 0.96rem !important;
        transition: all 0.18s ease !important;
        border: 1px solid #cbd5e1 !important;
    }
    div[data-testid="stHorizontalBlock"] button[kind="primary"] {
        background: #0f172a !important;
        border-color: #0f172a !important;
        color: #ffffff !important;
        box-shadow: 0 8px 20px -8px rgba(15, 23, 42, 0.45) !important;
        transform: translateY(-1px);
    }
    div[data-testid="stHorizontalBlock"] button[kind="secondary"] {
        background: rgba(255, 255, 255, 0.92) !important;
        color: #334155 !important;
    }
    div[data-testid="stHorizontalBlock"] button[kind="secondary"]:hover {
        border-color: #94a3b8 !important;
        background: #ffffff !important;
        transform: translateY(-1px);
    }

    /* Dynamic status cards */
    .status-box {
        padding: 1.35rem 1.5rem;
        border-radius: 16px;
        margin-top: 1.15rem;
        margin-bottom: 1rem;
        line-height: 1.62;
        box-shadow: 0 10px 25px -18px rgba(15, 23, 42, 0.16);
    }
    .status-title {
        font-size: 1.06rem;
        font-weight: 700;
        margin-bottom: 0.35rem;
        display: flex;
        align-items: center;
        gap: 0.45rem;
    }
    .status-copy {
        font-size: 0.95rem;
        margin: 0;
    }
    .yes-box {
        background: #f0fdf4;
        border: 1px solid #bbf7d0;
        border-left: 5px solid #16a34a;
        color: #14532d;
    }
    .maybe-box {
        background: #fffbeb;
        border: 1px solid #fde68a;
        border-left: 5px solid #d97706;
        color: #78350f;
    }
    .no-box {
        background: #fef2f2;
        border: 1px solid #fecaca;
        border-left: 5px solid #dc2626;
        color: #7f1d1d;
    }

    /* Radio card feel */
    div[data-testid="stRadio"] > div {
        background: rgba(255, 255, 255, 0.88);
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 0.9rem 1.15rem;
        gap: 0.45rem;
    }

    /* Sent & Closed cards */
    .sent-card, .closed-card {
        background: rgba(255, 255, 255, 0.95);
        border: 1px solid #bbf7d0;
        border-radius: 22px;
        padding: 2.5rem 2rem;
        text-align: center;
        box-shadow: 0 18px 45px -20px rgba(22, 163, 74, 0.18);
        margin-top: 0.75rem;
        margin-bottom: 1.5rem;
    }
    .closed-card {
        border-color: #cbd5e1;
        box-shadow: 0 18px 45px -20px rgba(15, 23, 42, 0.12);
    }
    .sent-icon {
        font-size: 2.6rem;
        margin-bottom: 0.5rem;
    }
    .sent-title {
        font-family: 'Iowan Old Style', 'Palatino Linotype', Georgia, serif;
        font-size: 1.9rem;
        font-weight: 600;
        color: #065f46;
        margin-bottom: 0.5rem;
    }
    .closed-card .sent-title {
        color: #0f172a;
    }
    .sent-copy {
        color: #475569;
        font-size: 0.98rem;
        line-height: 1.6;
        max-width: 440px;
        margin: 0 auto;
    }

    /* Selection chip inside dialog */
    .summary-chip {
        display: inline-flex;
        align-items: center;
        gap: 0.4rem;
        background: #f1f5f9;
        border: 1px solid #e2e8f0;
        color: #0f172a;
        font-size: 0.85rem;
        font-weight: 600;
        padding: 0.35rem 0.8rem;
        border-radius: 999px;
        margin-bottom: 0.75rem;
    }

    /* Primary submit button styling */
    button[kind="primary"] {
        border-radius: 14px !important;
        font-weight: 600 !important;
        padding: 0.75rem 1.25rem !important;
    }

    /* Footer note */
    .micro-footer {
        text-align: center;
        font-size: 0.8rem;
        color: #94a3b8;
        margin-top: 1.5rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# --- Helper: Email Dispatcher ---
def send_notification_email(
    response_choice, extra_feedback, secret_code="", user_note=""
):
    """Sends an automated email notification using SMTP settings stored in st.secrets."""
    try:
        smtp_server = st.secrets["SMTP_SERVER"]
        smtp_port = int(st.secrets["SMTP_PORT"])
        sender_email = st.secrets["SENDER_EMAIL"]
        sender_password = st.secrets["SENDER_PASSWORD"]
        recipient_email = st.secrets["RECIPIENT_EMAIL"]

        msg = MIMEMultipart()
        msg["From"] = sender_email
        msg["To"] = recipient_email
        msg["Subject"] = f"New Response Received: {response_choice}"

        body = f"""
Someone just submitted your response form!

• Selection: {response_choice}
• Preference / Reason: {extra_feedback or 'None selected'}
• Note / Message: {user_note or 'None provided'}
• Verification / Secret Code: {secret_code or 'None entered'}
""".strip()
        msg.attach(MIMEText(body, "plain"))

        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()
            server.login(sender_email, sender_password)
            server.sendmail(sender_email, recipient_email, msg.as_string())
        return True, "Response captured and sent successfully!"
    except Exception as e:
        return False, f"Failed to send email: {str(e)}"


# --- Humanised Option Content & Sub-Options ---
OPTION_CONFIG = {
    "Yes": {
        "button_label": "💚 Yes, I'd like that",
        "box_class": "yes-box",
        "title": "💚 That honestly made my day.",
        "copy": (
            "No awkward scripts or big expectations — just genuine conversation, "
            "a few laughs, and seeing how naturally we get along. "
            "Pick whatever feels easiest for you as a first step."
        ),
        "radio_label": "What sounds like the nicest way to start?",
        "sub_options": [
            "Start with relaxed texting for a few days — easy and unhurried",
            "Grab a casual coffee or chai sometime and chat in person",
            "A quick, no-pressure phone or voice call when we're both free",
            "Surprise me — I'm open to keeping it spontaneous and simple",
        ],
        "note_label": "Anything you'd like to share? (optional)",
        "note_placeholder": "e.g., Best time to chat, favorite coffee spot, or just a hello...",
    },
    "Maybe": {
        "button_label": "🤔 Maybe, let's see",
        "box_class": "maybe-box",
        "title": "🤔 Totally fair — zero rush.",
        "copy": (
            "It's completely healthy to take a beat before saying yes to someone new. "
            "We don't have to overthink it or jump into anything heavy. "
            "Let me know what pace would make you feel most comfortable."
        ),
        "radio_label": "What would help you feel more comfortable?",
        "sub_options": [
            "Keep things light over text first and see if the conversation flows",
            "Things are hectic right now — maybe revisit when life slows down a bit",
            "Happy to start strictly as friends with no expectations",
            "I have a quick question or two before deciding",
        ],
        "note_label": "Any thoughts or questions on your mind? (optional)",
        "note_placeholder": "e.g., What's making you hesitate, or anything you'd like to ask me...",
    },
    "No": {
        "button_label": "🤍 No, thanks",
        "box_class": "no-box",
        "title": "🤍 Completely understood and respected.",
        "copy": (
            "Thank you for being upfront — I genuinely appreciate honesty over mixed signals. "
            "There's no awkwardness at all on my side. If you're comfortable sharing, "
            "picking a reason below helps me get the full picture (totally optional)."
        ),
        "radio_label": "If you don't mind sharing, which fits best? (optional)",
        "sub_options": [
            "I'm already seeing someone or emotionally unavailable right now",
            "I'm focused on myself / work and not looking to meet anyone new",
            "I'd prefer to keep things strictly friendly or professional",
            "Just not feeling that spark — nothing personal at all",
            "Prefer not to say",
        ],
        "note_label": "Anything else you'd like to add? (optional)",
        "note_placeholder": "A quick note if you'd like — otherwise feel free to leave this blank...",
    },
}


# --- Ambient Background Music Control (ON by default) ---
music_col_l, music_col_r = st.columns([3, 1.35])
with music_col_l:
    st.markdown(
        '<div class="music-hint">🎧 Calm ambient music is on by default — if your browser pauses it, tap play once.</div>',
        unsafe_allow_html=True,
    )
with music_col_r:
    play_music = st.toggle("🎵 Soft music", value=True)

if play_music:
    audio_b64 = generate_ambient_music_b64()
    st.markdown(
        f"""
        <audio autoplay loop controls style="width: 100%; height: 34px; margin-top: 0.25rem; border-radius: 999px; opacity: 0.9;">
            <source src="data:audio/wav;base64,{audio_b64}" type="audio/wav">
        </audio>
        """,
        unsafe_allow_html=True,
    )


# --- Check Closing Time ---
is_closed, closing_label, remaining_label = get_closing_status()


# --- Modal Dialog ---
@st.dialog("Almost done — send your answer")
def submission_modal(selected_value, feedback, prefilled_note=""):
    emoji_map = {"Yes": "💚", "Maybe": "🤔", "No": "🤍"}
    st.markdown(
        f'<div class="summary-chip">{emoji_map.get(selected_value, "✨")} Your answer: <strong>{selected_value}</strong></div>',
        unsafe_allow_html=True,
    )
    if feedback:
        st.caption(f"Selected: {feedback}")

    st.write("Review or add a short note below, then send it privately.")

    user_note = st.text_area(
        "Message / Note (optional)",
        value=prefilled_note,
        placeholder="Anything you'd like to add...",
        height=110,
    )
    entered_code = st.text_input(
        "Passcode / Secret Code (optional)",
        type="password",
        placeholder="e.g., COFFEE2026",
    )

    if st.button("Confirm & Send 📩", type="primary", use_container_width=True):
        with st.spinner("Sending your response..."):
            success, msg = send_notification_email(
                response_choice=selected_value,
                extra_feedback=feedback,
                secret_code=entered_code.strip(),
                user_note=user_note.strip(),
            )
        if success:
            st.session_state.submitted = True
            st.session_state.submitted_choice = selected_value
            st.session_state.submitted_suboption = feedback
            st.rerun()
        else:
            st.error(msg)


# --- Main App Flow ---
if is_closed:
    st.markdown(
        f"""
        <div class="closed-card">
            <div class="sent-icon">⏳</div>
            <div class="sent-title">This page is now closed</div>
            <p class="sent-copy">
                The window to submit a response closed on <strong>{closing_label}</strong>.
                Thank you for stopping by — wishing you all the best!
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

elif st.session_state.submitted:
    st.markdown(
        """
        <div class="step-bar">
            <span class="step-pill done">✓ 1. Question</span>
            <span class="step-pill done">✓ 2. Answer</span>
            <span class="step-pill done">✓ 3. Sent</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.session_state.submitted_choice == "Yes":
        st.balloons()

    detail_line = (
        f"<br><span style='font-size:0.9rem;color:#64748b;'>“{st.session_state.submitted_suboption}”</span>"
        if st.session_state.submitted_suboption
        else ""
    )
    st.markdown(
        f"""
        <div class="sent-card">
            <div class="sent-icon">✨</div>
            <div class="sent-title">Response received!</div>
            <p class="sent-copy">
                Thank you for taking a moment to share honestly (<strong>{st.session_state.submitted_choice}</strong>).
                Your message has been sent privately.{detail_line}
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    col_l, col_c, col_r = st.columns([1, 2, 1])
    with col_c:
        if st.button("Change or resend my answer", use_container_width=True):
            st.session_state.submitted = False
            st.rerun()

else:
    st.markdown(
        """
        <div class="step-bar">
            <span class="step-pill done">✓ 1. Question</span>
            <span class="step-pill active">2. Choose & share</span>
            <span class="step-pill">3. Send</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown(
        f"""
        <div class="closing-pill">
            <span class="closing-badge">⏳ Closes {closing_label} · <strong>{remaining_label}</strong></span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --- Hero Card ---
    st.markdown(
        """
        <div class="hero-card">
            <div class="eyebrow">A Quick, Honest Question</div>
            <h1 class="hero-title">Hello K ✨</h1>
            <p class="hero-subtitle">
                My organization wants me to learn Streamlit — so with their incentive and a little help from AI code editors,
                I wanted to ask you this directly, without any games or pressure.
            </p>
            <div class="question-banner">
                Would it be alright if I get to know you a bit better?
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --- Interactive Choice Cards ---
    st.markdown(
        '<div class="section-label">Pick the option that feels most honest right now</div>',
        unsafe_allow_html=True,
    )

    choice_cols = st.columns(3, gap="small")
    for col, val in zip(choice_cols, ["Yes", "Maybe", "No"]):
        with col:
            is_selected = st.session_state.selection == val
            if st.button(
                OPTION_CONFIG[val]["button_label"],
                key=f"choice_{val}",
                type="primary" if is_selected else "secondary",
                use_container_width=True,
            ):
                st.session_state.selection = val
                st.rerun()

    selection = st.session_state.selection
    cfg = OPTION_CONFIG[selection]

    # --- Dynamic Response Card ---
    st.markdown(
        f"""
        <div class="status-box {cfg['box_class']}">
            <div class="status-title">{cfg['title']}</div>
            <p class="status-copy">{cfg['copy']}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --- Sub-options & Feedback for EVERY option ---
    selected_suboption = st.radio(
        cfg["radio_label"],
        options=cfg["sub_options"],
        index=0,
        key=f"radio_{selection}",
    )

    inline_feedback = st.text_area(
        cfg["note_label"],
        placeholder=cfg["note_placeholder"],
        height=90,
        key=f"note_{selection}",
    )

    # --- Primary Call to Action ---
    st.markdown("<div style='height: 0.35rem;'></div>", unsafe_allow_html=True)
    if st.button(
        f"Continue with “{selection}” & Send Response →",
        type="primary",
        use_container_width=True,
    ):
        submission_modal(selection, selected_suboption, inline_feedback.strip())

    st.markdown(
        '<div class="micro-footer">Your response is sent privately · No account required</div>',
        unsafe_allow_html=True,
    )
