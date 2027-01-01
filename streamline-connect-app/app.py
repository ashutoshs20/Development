import smtplib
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

# --- Session State Defaults ---
if "selection" not in st.session_state:
    st.session_state.selection = "Maybe"
if "submitted" not in st.session_state:
    st.session_state.submitted = False
if "submitted_choice" not in st.session_state:
    st.session_state.submitted_choice = None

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
        max-width: 680px !important;
        padding-top: 2.5rem !important;
        padding-bottom: 3rem !important;
    }

    /* Step progress pills */
    .step-bar {
        display: flex;
        justify-content: center;
        gap: 0.6rem;
        margin-bottom: 1.5rem;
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
        background: rgba(255, 255, 255, 0.75);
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
        background: rgba(255, 255, 255, 0.92);
        border: 1px solid rgba(226, 232, 240, 0.9);
        border-radius: 22px;
        padding: 2.25rem 2.25rem 1.85rem 2.25rem;
        box-shadow: 0 18px 45px -20px rgba(15, 23, 42, 0.12);
        backdrop-filter: blur(12px);
        margin-bottom: 1.5rem;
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
        margin-bottom: 0.95rem;
    }
    .hero-title {
        font-family: 'Iowan Old Style', 'Palatino Linotype', Georgia, serif;
        font-size: 2.55rem;
        font-weight: 600;
        color: #0f172a;
        margin: 0 0 0.75rem 0;
        line-height: 1.15;
    }
    .hero-subtitle {
        font-size: 0.98rem;
        line-height: 1.65;
        color: #475569;
        max-width: 500px;
        margin: 0 auto 1.35rem auto;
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
        font-size: 0.85rem;
        font-weight: 600;
        color: #475569;
        margin: 0.25rem 0 0.65rem 0;
        text-align: center;
        letter-spacing: 0.01em;
    }

    /* Choice buttons */
    div[data-testid="stHorizontalBlock"] button {
        border-radius: 14px !important;
        padding: 0.9rem 0.75rem !important;
        font-weight: 600 !important;
        font-size: 0.98rem !important;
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
        background: rgba(255, 255, 255, 0.9) !important;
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
        margin-bottom: 1.25rem;
        line-height: 1.6;
        box-shadow: 0 10px 25px -18px rgba(15, 23, 42, 0.18);
    }
    .status-title {
        font-size: 1.05rem;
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

    /* Sent confirmation card */
    .sent-card {
        background: rgba(255, 255, 255, 0.95);
        border: 1px solid #bbf7d0;
        border-radius: 22px;
        padding: 2.5rem 2rem;
        text-align: center;
        box-shadow: 0 18px 45px -20px rgba(22, 163, 74, 0.18);
        margin-top: 0.5rem;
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
        color: #475569;
        font-size: 0.98rem;
        line-height: 1.6;
        max-width: 420px;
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

    /* Radio button card feel */
    div[data-testid="stRadio"] > div {
        background: rgba(255, 255, 255, 0.85);
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 0.85rem 1.1rem;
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
• Feedback / Reason: {extra_feedback or 'None provided'}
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


# --- Modal Dialog ---
@st.dialog("Almost done — send your answer")
def submission_modal(selected_value, feedback):
    emoji_map = {"Yes": "💚", "Maybe": "🤔", "No": "🤍"}
    st.markdown(
        f'<div class="summary-chip">{emoji_map.get(selected_value, "✨")} Your answer: <strong>{selected_value}</strong></div>',
        unsafe_allow_html=True,
    )
    if selected_value == "No" and feedback:
        st.caption(f"Reason: {feedback}")

    st.write("Optionally add a note or passcode below, then hit send.")

    user_note = st.text_area(
        "Message / Note (optional)",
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
            st.rerun()
        else:
            st.error(msg)


# --- Step Progress Bar ---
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

    st.markdown(
        f"""
        <div class="sent-card">
            <div class="sent-icon">✨</div>
            <div class="sent-title">Response received!</div>
            <p class="sent-copy">
                Thank you for taking a moment to answer honestly (<strong>{st.session_state.submitted_choice}</strong>).
                Your response has been sent privately.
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
            <span class="step-pill active">2. Choose your answer</span>
            <span class="step-pill">3. Send</span>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # --- Hero Card ---
    st.markdown(
        """
        <div class="hero-card">
            <div class="eyebrow">A Quick Question</div>
            <h1 class="hero-title">Hello K ✨</h1>
            <p class="hero-subtitle">
                My organization wants me to learn Streamlit, so with their incentive and the magic of AI code editors,
                I wanted to ask you this directly — no games, no pressure.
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
        '<div class="section-label">Pick the option that feels right to you</div>',
        unsafe_allow_html=True,
    )

    choice_cols = st.columns(3, gap="small")
    choice_options = [
        ("Yes", "💚 Yes"),
        ("Maybe", "🤔 Maybe"),
        ("No", "🤍 No"),
    ]
    for col, (val, label) in zip(choice_cols, choice_options):
        with col:
            is_selected = st.session_state.selection == val
            if st.button(
                label,
                key=f"choice_{val}",
                type="primary" if is_selected else "secondary",
                use_container_width=True,
            ):
                st.session_state.selection = val
                st.rerun()

    selection = st.session_state.selection
    no_reason_selected = None

    # --- Dynamic Response Display ---
    if selection == "Yes":
        st.markdown(
            """
            <div class="status-box yes-box">
                <div class="status-title">💚 Brilliant choice.</div>
                <p class="status-copy">
                    Low pressure, great conversations, and zero expectations beyond discovering if we vibe.
                    I appreciate someone who is decisive and open to new connections.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    elif selection == "Maybe":
        st.markdown(
            """
            <div class="status-box maybe-box">
                <div class="status-title">🤔 Completely fair.</div>
                <p class="status-copy">
                    Healthy skepticism is underrated. We don't have to jump into lengthy calls or awkward dinners;
                    think of it as a casual, low-stakes chat — if the conversation flows naturally, great. If not, no harm done at all.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    elif selection == "No":
        st.markdown(
            """
            <div class="status-box no-box">
                <div class="status-title">🤍 Understood and completely respected.</div>
                <p class="status-copy">
                    Honesty is always appreciated. If you don't mind sharing, which of these resonates most?
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

        no_reason_selected = st.radio(
            "Help me understand (optional):",
            options=[
                "Currently seeing someone / emotionally unavailable",
                "Not looking to connect with anyone new right now",
                "Prefer to keep things strictly professional/distant",
                "Just not feeling the vibe",
            ],
            index=0,
        )

    # --- Primary Call to Action ---
    st.markdown("<div style='height: 0.35rem;'></div>", unsafe_allow_html=True)
    if st.button(
        f"Continue with “{selection}” & Send Response →",
        type="primary",
        use_container_width=True,
    ):
        feedback_payload = (
            no_reason_selected if selection == "No" else "Standard answer path"
        )
        submission_modal(selection, feedback_payload)

    st.markdown(
        '<div class="micro-footer">Your response is sent privately · No account required</div>',
        unsafe_allow_html=True,
    )
