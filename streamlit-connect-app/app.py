import base64
import io
import math
import smtplib
import struct
import wave
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
import streamlit as st
import streamlit.components.v1 as components

# --- Page Configuration ---
st.set_page_config(
    page_title="Happy New Year, K ✨",
    page_icon="✨",
    layout="centered",
    initial_sidebar_state="collapsed",
)

# --- Session State Defaults ---
if "selection" not in st.session_state or st.session_state.selection not in (
    "Yes",
    "Not sure yet",
    "No",
):
    st.session_state.selection = "Not sure yet"
if "submitted" not in st.session_state:
    st.session_state.submitted = False
if "submitted_choice" not in st.session_state:
    st.session_state.submitted_choice = None
if "submitted_suboption" not in st.session_state:
    st.session_state.submitted_suboption = None


# --- Built-in "Closing Time" Inspired Ambient Hymn (No external URLs needed) ---
@st.cache_data(show_spinner=False)
def generate_closing_time_hymn_b64():
    """
    Synthesizes a warm, slow-tempo 16-second instrumental hymn loop
    inspired by the nostalgic G - D - Am - C feel of 'Closing Time'.
    Combines a soft sustained organ/pad bed with a gentle melodic chime voice.
    """
    sample_rate = 16000
    bar_duration = 4.0

    # Each bar: (pad chord frequencies, list of (start_frac, end_frac, melody_freq))
    bars = [
        # Bar 1: G major — warm opening
        (
            [98.00, 196.00, 246.94, 293.66],
            [(0.00, 0.50, 493.88), (0.50, 0.78, 440.00), (0.78, 1.00, 392.00)],
        ),
        # Bar 2: D major — uplifting bittersweet turn
        (
            [73.42, 146.83, 220.00, 369.99],
            [(0.00, 0.48, 369.99), (0.48, 0.75, 392.00), (0.75, 1.00, 440.00)],
        ),
        # Bar 3: A minor — reflective softness
        (
            [110.00, 220.00, 261.63, 329.63],
            [(0.00, 0.52, 392.00), (0.52, 1.00, 329.63)],
        ),
        # Bar 4: C major — gentle resolution back to G
        (
            [65.41, 130.81, 196.00, 261.63],
            [(0.00, 0.50, 329.63), (0.50, 0.78, 293.66), (0.78, 1.00, 329.63)],
        ),
    ]

    frames = bytearray()
    n_bar_samples = int(sample_rate * bar_duration)
    total_samples = n_bar_samples * len(bars)

    global_idx = 0
    for chord, melody_notes in bars:
        for i in range(n_bar_samples):
            t = global_idx / sample_rate
            pos = i / n_bar_samples

            # Soft cross-breathing bar envelope (keeps loop continuous)
            bar_env = 0.82 + 0.18 * math.sin(math.pi * pos)
            # Subtle slow chorus/tremolo for hymn warmth
            lfo = 0.90 + 0.10 * math.sin(2.0 * math.pi * 0.28 * t)

            # Organ / ambient pad bed
            pad_val = 0.0
            for idx, freq in enumerate(chord):
                weight = 0.95 if idx == 0 else 0.72
                # Warm organ blend with slight chorus detune
                tone = (
                    0.72 * math.sin(2.0 * math.pi * freq * t)
                    + 0.18 * math.sin(2.0 * math.pi * (freq * 1.0025) * t)
                    + 0.10 * math.sin(2.0 * math.pi * (freq * 2.0) * t)
                )
                pad_val += weight * tone
            pad_sample = (pad_val / len(chord)) * bar_env * lfo * 0.22

            # Gentle hymn melody voice on top
            mel_sample = 0.0
            for start_f, end_f, m_freq in melody_notes:
                if start_f <= pos < end_f:
                    local_pos = (pos - start_f) / (end_f - start_f)
                    # Smooth bell/piano-like decay with soft attack
                    attack = min(1.0, local_pos / 0.08)
                    decay = math.exp(-2.6 * local_pos)
                    m_env = attack * decay
                    mel_sample = (
                        0.80 * math.sin(2.0 * math.pi * m_freq * t)
                        + 0.20 * math.sin(2.0 * math.pi * (m_freq * 2.0) * t)
                    ) * m_env * 0.14
                    break

            # Gentle master fade at very start/end of full loop for click-free repeat
            loop_fade = 1.0
            fade_len = int(sample_rate * 0.08)
            if global_idx < fade_len:
                loop_fade = global_idx / fade_len
            elif global_idx > total_samples - fade_len:
                loop_fade = (total_samples - global_idx) / fade_len

            mixed = (pad_sample + mel_sample) * loop_fade
            int_sample = max(-32767, min(32767, int(mixed * 32767)))
            frames.extend(struct.pack("<h", int_sample))
            global_idx += 1

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))

    return base64.b64encode(buf.getvalue()).decode("ascii")


def render_background_music(enabled: bool):
    """
    Plays a persistent looping audio track without any visible player UI.
    - Uses window.parent when same-origin so music keeps playing across Streamlit reruns
      and starts on the very first click/tap anywhere if autoplay is blocked.
    - Falls back to an in-frame Audio element if window.parent is blocked by iframe sandboxing.
    """
    audio_b64 = generate_closing_time_hymn_b64()
    enabled_js = "true" if enabled else "false"
    components.html(
        f"""
        <audio id="fallback-bgm" loop preload="auto" style="display:none;">
            <source src="data:audio/wav;base64,{audio_b64}" type="audio/wav">
        </audio>
        <script>
        (function() {{
            const enabled = {enabled_js};
            const dataUri = "data:audio/wav;base64,{audio_b64}";

            function attachGestureUnlock(targetWin, targetDoc, audio, flagKey, listenerKey) {{
                if (targetWin[listenerKey]) {{
                    targetDoc.removeEventListener("click", targetWin[listenerKey], true);
                    targetDoc.removeEventListener("pointerdown", targetWin[listenerKey], true);
                    targetDoc.removeEventListener("touchstart", targetWin[listenerKey], true);
                    targetDoc.removeEventListener("keydown", targetWin[listenerKey], true);
                    targetWin[listenerKey] = null;
                }}

                const unlock = () => {{
                    if (targetWin[flagKey]) {{
                        audio.play().catch(() => {{}});
                    }}
                    targetDoc.removeEventListener("click", unlock, true);
                    targetDoc.removeEventListener("pointerdown", unlock, true);
                    targetDoc.removeEventListener("touchstart", unlock, true);
                    targetDoc.removeEventListener("keydown", unlock, true);
                    targetWin[listenerKey] = null;
                }};
                targetWin[listenerKey] = unlock;
                targetDoc.addEventListener("click", unlock, true);
                targetDoc.addEventListener("pointerdown", unlock, true);
                targetDoc.addEventListener("touchstart", unlock, true);
                targetDoc.addEventListener("keydown", unlock, true);
            }}

            try {{
                const parentWin = window.parent;
                const parentDoc = parentWin.document;
                // Trigger SecurityError early if cross-origin
                void parentDoc.body;

                if (!parentWin.__closingTimeAudio) {{
                    const a = new parentWin.Audio(dataUri);
                    a.loop = true;
                    a.volume = 0.6;
                    parentWin.__closingTimeAudio = a;
                }}
                const audio = parentWin.__closingTimeAudio;
                parentWin.__closingTimeEnabled = enabled;

                if (!enabled) {{
                    audio.pause();
                    if (parentWin.__closingTimeUnlock) {{
                        parentDoc.removeEventListener("click", parentWin.__closingTimeUnlock, true);
                        parentDoc.removeEventListener("pointerdown", parentWin.__closingTimeUnlock, true);
                        parentDoc.removeEventListener("touchstart", parentWin.__closingTimeUnlock, true);
                        parentDoc.removeEventListener("keydown", parentWin.__closingTimeUnlock, true);
                        parentWin.__closingTimeUnlock = null;
                    }}
                    return;
                }}

                const p = audio.play();
                if (p !== undefined) {{
                    p.catch(() => {{
                        attachGestureUnlock(parentWin, parentDoc, audio, "__closingTimeEnabled", "__closingTimeUnlock");
                    }});
                }}
            }} catch (e) {{
                // Fallback inside the iframe itself when parent access is restricted
                const fallback = document.getElementById("fallback-bgm");
                window.__fallbackEnabled = enabled;
                if (!fallback) return;
                fallback.volume = 0.6;
                if (!enabled) {{
                    fallback.pause();
                    return;
                }}
                const p = fallback.play();
                if (p !== undefined) {{
                    p.catch(() => {{
                        attachGestureUnlock(window, document, fallback, "__fallbackEnabled", "__fallbackUnlock");
                    }});
                }}
            }}
        }})();
        </script>
        """,
        height=0,
        width=0,
    )


# --- Custom Styling + Warm New Year Atmosphere ---
st.markdown(
    """
    <style>
    /* Clean up default Streamlit chrome */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {background: transparent !important;}

    /* Warm festive New Year ambient backdrop */
    .stApp {
        background:
            radial-gradient(circle at 12% 10%, rgba(253, 230, 138, 0.52) 0%, transparent 40%),
            radial-gradient(circle at 88% 12%, rgba(254, 215, 170, 0.48) 0%, transparent 42%),
            radial-gradient(circle at 50% 92%, rgba(254, 243, 199, 0.45) 0%, transparent 48%),
            radial-gradient(circle at 82% 76%, rgba(252, 231, 243, 0.35) 0%, transparent 44%),
            #fffaf0;
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
    }

    /* Subtle floating New Year sparkles (non-interactive) */
    .ny-bg {
        position: fixed;
        inset: 0;
        overflow: hidden;
        pointer-events: none;
        z-index: 0;
    }
    .ny-spark {
        position: absolute;
        font-size: 1.15rem;
        opacity: 0.30;
        animation: nyFloat 9s ease-in-out infinite;
    }
    .ny-spark.s1 { top: 8%; left: 6%; font-size: 1.35rem; animation-delay: 0s; }
    .ny-spark.s2 { top: 14%; right: 8%; font-size: 1.25rem; animation-delay: 1.4s; }
    .ny-spark.s3 { top: 38%; left: 3%; font-size: 1.05rem; animation-delay: 2.8s; }
    .ny-spark.s4 { top: 44%; right: 4%; font-size: 1.2rem; animation-delay: 0.9s; }
    .ny-spark.s5 { top: 72%; left: 7%; font-size: 1.15rem; animation-delay: 3.6s; }
    .ny-spark.s6 { top: 78%; right: 7%; font-size: 1.3rem; animation-delay: 2.1s; }
    .ny-spark.s7 { top: 24%; left: 16%; font-size: 0.95rem; animation-delay: 4.2s; }
    .ny-spark.s8 { top: 62%; right: 14%; font-size: 0.95rem; animation-delay: 1.9s; }

    @keyframes nyFloat {
        0%, 100% { transform: translateY(0px) rotate(0deg); opacity: 0.24; }
        50% { transform: translateY(-10px) rotate(8deg); opacity: 0.45; }
    }

    .block-container {
        max-width: 700px !important;
        padding-top: 2rem !important;
        padding-bottom: 3rem !important;
        position: relative;
        z-index: 1;
    }

    /* Step progress pills */
    .step-bar {
        display: flex;
        justify-content: center;
        gap: 0.6rem;
        margin: 0.5rem 0 1.35rem 0;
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
        background: rgba(255, 255, 255, 0.88);
        border: 1px solid #e7e5e4;
        color: #57534e;
        backdrop-filter: blur(8px);
    }
    .step-pill.active {
        background: #292524;
        border-color: #292524;
        color: #fefce8;
    }
    .step-pill.done {
        background: #ecfdf5;
        border-color: #a7f3d0;
        color: #065f46;
    }

    /* Warm Champagne & Sunrise Gold New Year Hero Card */
    .hero-card {
        position: relative;
        overflow: hidden;
        background:
            radial-gradient(circle at 14% 18%, rgba(251, 191, 36, 0.30) 0%, transparent 42%),
            radial-gradient(circle at 86% 20%, rgba(251, 146, 60, 0.22) 0%, transparent 40%),
            radial-gradient(circle at 50% 95%, rgba(244, 114, 182, 0.12) 0%, transparent 48%),
            radial-gradient(circle at 18% 30%, rgba(217, 119, 6, 0.35) 1.5px, transparent 2.5px),
            radial-gradient(circle at 82% 28%, rgba(245, 158, 11, 0.35) 1.5px, transparent 2.5px),
            radial-gradient(circle at 30% 14%, rgba(251, 191, 36, 0.42) 1.5px, transparent 2.5px),
            radial-gradient(circle at 72% 14%, rgba(249, 115, 22, 0.28) 1.5px, transparent 2.5px),
            radial-gradient(circle at 10% 72%, rgba(245, 158, 11, 0.30) 1.5px, transparent 2.5px),
            radial-gradient(circle at 90% 68%, rgba(217, 119, 6, 0.28) 1.5px, transparent 2.5px),
            linear-gradient(145deg, #fffdf7 0%, #fef3c7 52%, #ffedd5 100%);
        border: 1.5px solid rgba(217, 119, 6, 0.35);
        border-radius: 24px;
        padding: 2.3rem 2.25rem 2rem 2.25rem;
        box-shadow:
            0 18px 42px -20px rgba(180, 83, 9, 0.22),
            inset 0 1px 0 rgba(255, 255, 255, 0.85);
        margin-bottom: 1.5rem;
        text-align: center;
    }
    .eyebrow {
        display: inline-block;
        font-size: 0.73rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.13em;
        color: #92400e !important;
        background: rgba(255, 255, 255, 0.85);
        border: 1px solid #fcd34d;
        padding: 0.34rem 0.95rem;
        border-radius: 999px;
        margin-bottom: 1rem;
    }
    .hero-card h1.hero-title {
        font-family: 'Iowan Old Style', 'Palatino Linotype', Georgia, serif !important;
        font-size: 2.45rem !important;
        font-weight: 700 !important;
        color: #1c1917 !important;
        margin: 0 0 0.75rem 0 !important;
        padding: 0 !important;
        line-height: 1.18 !important;
        text-shadow: none !important;
    }
    .hero-card p.hero-subtitle {
        font-size: 1rem !important;
        line-height: 1.68 !important;
        color: #44403c !important;
        max-width: 520px;
        margin: 0 auto 1.35rem auto !important;
        font-weight: 450;
    }
    .hero-card .question-banner {
        background: rgba(255, 255, 255, 0.88);
        border: 1.5px solid #fbbf24;
        border-radius: 16px;
        padding: 1.05rem 1.35rem;
        font-size: 1.12rem;
        font-weight: 700;
        color: #1c1917 !important;
        line-height: 1.48;
        box-shadow: 0 6px 18px -10px rgba(180, 83, 9, 0.25);
    }

    /* Section prompt */
    .section-label {
        font-size: 0.86rem;
        font-weight: 600;
        color: #57534e;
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
        border: 1px solid #d6d3d1 !important;
    }
    div[data-testid="stHorizontalBlock"] button[kind="primary"] {
        background: #292524 !important;
        border-color: #292524 !important;
        color: #fefce8 !important;
        box-shadow: 0 8px 20px -8px rgba(41, 37, 36, 0.40) !important;
        transform: translateY(-1px);
    }
    div[data-testid="stHorizontalBlock"] button[kind="secondary"] {
        background: rgba(255, 255, 255, 0.92) !important;
        color: #292524 !important;
    }
    div[data-testid="stHorizontalBlock"] button[kind="secondary"]:hover {
        border-color: #f59e0b !important;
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
        box-shadow: 0 10px 25px -18px rgba(15, 23, 42, 0.14);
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
        background: rgba(255, 255, 255, 0.92);
        border: 1px solid #e7e5e4;
        border-radius: 14px;
        padding: 0.9rem 1.15rem;
        gap: 0.45rem;
    }

    /* Sent confirmation card */
    .sent-card {
        background: rgba(255, 255, 255, 0.96);
        border: 1px solid #bbf7d0;
        border-radius: 22px;
        padding: 2.5rem 2rem;
        text-align: center;
        box-shadow: 0 18px 45px -20px rgba(22, 163, 74, 0.18);
        margin-top: 0.75rem;
        margin-bottom: 1.5rem;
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
    .sent-copy {
        color: #44403c;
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
        background: #fef3c7;
        border: 1px solid #fde68a;
        color: #78350f;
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

    /* Bottom app-code note */
    .app-code-note {
        margin-top: 1.75rem;
        padding: 0.95rem 1.2rem;
        border-radius: 14px;
        background: rgba(255, 255, 255, 0.85);
        border: 1px dashed #d6d3d1;
        text-align: center;
        font-size: 0.85rem;
        line-height: 1.55;
        color: #44403c;
    }
    </style>

    <div class="ny-bg" aria-hidden="true">
        <span class="ny-spark s1">🎆</span>
        <span class="ny-spark s2">🥂</span>
        <span class="ny-spark s3">✨</span>
        <span class="ny-spark s4">🎊</span>
        <span class="ny-spark s5">✨</span>
        <span class="ny-spark s6">🎇</span>
        <span class="ny-spark s7">⭐</span>
        <span class="ny-spark s8">✨</span>
    </div>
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


# --- Option Content & Sub-Options ---
OPTION_CONFIG = {
    "Yes": {
        "button_label": "💚 Yes",
        "box_class": "yes-box",
        "title": "💚 Yes",
        "copy": "",
        "radio_label": "What sounds like the nicest way for us to start?",
        "sub_options": [
            "You write any questions you have for me in this app, and I'll reply over the next few days.",
            "We text casually for a few days, easy and unhurried. I'll add a feature to this app so you don't need to share any personal details.",
            "We have a quick call when we're both free.",
            "We grab a casual snack sometime and chat in person.",
            "We plan something fun together, like board game, bowling or a arcade game.",
            "We keep it simple and spontaneous, and you can surprise!",
        ],
        "note_label": "Anything you'd like to share? (optional)",
        "note_placeholder": "e.g., Your questions, preferred day/time, or just a quick hello...",
    },
    "Not sure yet": {
        "button_label": "🤔 Not sure yet",
        "box_class": "maybe-box",
        "title": "🤔 Not sure yet (totally fair, there's no rush)",
        "copy": (
            "I'm a little sceptical and scared too, mostly because I don't know how you'll respond. "
            "I've tried to think through the possibilities, but I can't cover them all. "
            "Your reasons may differ from mine, but I'd suggest giving it one try. "
            "If you say yes today, you're still free to stop the conversation tomorrow."
        ),
        "radio_label": "What would make you feel more comfortable?",
        "sub_options": [
            "We can plan the pace that suits you best and makes you feel the most comfortable.",
            "We start with light conversation about books, shows or things we like, and see if the conversation flows.",
            "You message me here whenever you like, even during your workday, and pause whenever you need. I'll be all ears.",
            "If you’re looking for a more meaningful activity, you could share about cloud engineering or infrastructure management. There are definitely some things I could learn.",
            "If you’re interested in learning something in data and analytics engineering, I can help you with that too.",
        ],
        "note_label": "Any thoughts or questions on your mind? (optional)",
        "note_placeholder": "e.g., What's making you hesitate, or anything you'd like to ask me...",
    },
    "No": {
        "button_label": "🤍 No",
        "box_class": "no-box",
        "title": "🤍 No",
        "copy": (
            "Thank you for being upfront. I appreciate your honesty over mixed signals, "
            "and there's no awkwardness from my side. You don't owe me a reason, "
            "but if you're comfortable sharing one, it would help me get closure."
        ),
        "radio_label": "If you're comfortable sharing, which fits best? (optional)",
        "sub_options": [
            "I'm already seeing someone, or I'm married.",
            "I'm not emotionally available right now.",
            "I'm focused on work and not looking to meet anyone new.",
            "I feel your mistakes can't be put right.",
            "I found your behaviour misleading or not fully forthcoming.",
            "I don't feel there could be a spark.",
            "Something else.",
        ],
        "note_label": "Anything else you'd like to add? (optional)",
        "note_placeholder": "A quick note if you'd like — otherwise feel free to leave this blank...",
    },
}


# --- Ambient Music Toggle ONLY (persistent, zero visible player UI) ---
_, music_toggle_col = st.columns([3.5, 1.1])
with music_toggle_col:
    play_music = st.toggle("🎵 Music", value=True)

render_background_music(play_music)


# --- Modal Dialog ---
@st.dialog("Almost done — send your answer")
def submission_modal(selected_value, feedback, prefilled_note=""):
    emoji_map = {"Yes": "💚", "Not sure yet": "🤔", "No": "🤍"}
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
        "App Code / Passcode (optional)",
        type="password",
        placeholder="Enter the app code shared with you",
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
if st.session_state.submitted:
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
        f"<br><span style='font-size:0.9rem;color:#57534e;'>“{st.session_state.submitted_suboption}”</span>"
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

    # --- Hero Card (Warm Champagne & Gold New Year 2027 Theme) ---
    st.markdown(
        """
        <div class="hero-card">
            <div class="eyebrow">🎆 Happy New Year 2027 🥂</div>
            <h1 class="hero-title">Happy New Year, K ✨</h1>
            <p class="hero-subtitle">
                Hope 2027 brings you good health, easy mornings, meaningful wins, and plenty of reasons to smile.
                I figured January 1st is the best excuse to stop overthinking and just ask you directly.
            </p>
            <div class="question-banner">
                I'd really like to get to know you better — would you be up for that?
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
    for col, val in zip(choice_cols, ["Yes", "Not sure yet", "No"]):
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
    copy_html = f'<p class="status-copy">{cfg["copy"]}</p>' if cfg["copy"] else ""
    st.markdown(
        f"""
        <div class="status-box {cfg['box_class']}">
            <div class="status-title">{cfg['title']}</div>
            {copy_html}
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

# --- Final App-Code Verification Note ---
st.markdown(
    """
    <div class="app-code-note">
        <strong>Note:</strong> Since this app is open to the public, I’ve shared an app code in the message.
        While responding back, please include that app code so that I know this response came from you.
    </div>
    """,
    unsafe_allow_html=True,
)
