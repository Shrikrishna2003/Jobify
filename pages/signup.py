import streamlit as st


DJANGO_SIGNUP_URL = "http://127.0.0.1:8000/open_signup"

st.set_page_config(
    page_title="Jobify | Sign Up",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="collapsed",
)

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

    * { font-family: 'Inter', sans-serif; }
    .stApp { background: #080f1c; color: #ffffff; }
    [data-testid="stHeader"] { background: transparent; }
    [data-testid="stToolbar"] { right: 1rem; }
    .block-container { max-width: 1200px; padding-top: 1rem; padding-bottom: 3rem; }
    #MainMenu, footer { visibility: hidden; }
    .navbar {
        display: flex; justify-content: space-between; align-items: center;
        padding: 18px 5px; border-bottom: 1px solid #1e293b; margin-bottom: 45px;
    }
    .logo { color: #fff; font-size: 28px; font-weight: 800; letter-spacing: -1px; }
    .logo span { color: #34d399; }
    .nav-tagline { color: #94a3b8; font-size: 13px; letter-spacing: 1px; }
    .hero { padding: 15px 10px 30px; text-align: center; }
    .hero-tag {
        display: inline-block; margin-bottom: 22px; padding: 10px 20px;
        border: 1px solid rgba(52, 211, 153, .3); border-radius: 30px;
        background: rgba(52, 211, 153, .1); color: #34d399;
        font-size: 12px; font-weight: 700; letter-spacing: 1px;
    }
    .hero h1 {
        margin: 0 auto 18px; color: #f8fafc; font-size: clamp(40px, 6vw, 58px);
        font-weight: 800; line-height: 1.15; letter-spacing: -2px;
    }
    .hero h1 span { color: #34d399; }
    .hero p { max-width: 650px; margin: 0 auto; color: #94a3b8; font-size: 16px; line-height: 1.8; }
    div[data-testid="stLinkButton"] {
        padding: 24px; border: 1px solid #26364c; border-radius: 14px;
        background: #111c2d;
    }
    div[data-testid="stLinkButton"] a {
        display: flex; justify-content: center; padding: 16px 24px;
        border: 1px solid #34d399; border-radius: 9px;
        background: #34d399; color: #071521 !important; font-size: 15px; font-weight: 700;
    }
    div[data-testid="stLinkButton"] a:hover { background: #10b981; border-color: #10b981; }
    div[data-testid="stPageLink"] a {
        display: flex; justify-content: center; padding: 12px 20px;
        border: 1px solid #34d399; border-radius: 9px;
        background: transparent; color: #34d399 !important; font-weight: 700;
    }
    div[data-testid="stPageLink"] a p { color: inherit !important; }
    div[data-testid="stPageLink"] a:hover { background: rgba(52, 211, 153, .1); }
    .footer {
        margin-top: 50px; padding-top: 20px; border-top: 1px solid #1e293b;
        color: #64748b; font-size: 12px; text-align: center;
    }
    .footer span { color: #34d399; }
    @media (max-width: 768px) {
        .navbar { margin-bottom: 32px; }
        .nav-tagline { font-size: 10px; }
        .hero h1 { letter-spacing: -1px; }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.html(
    """
    <div class="navbar">
        <div class="logo">Job<span>ify.</span></div>
        <div class="nav-tagline">YOUR CAREER. YOUR FUTURE.</div>
    </div>
    <div class="hero">
        <div class="hero-tag">✦ YOUR NEXT OPPORTUNITY STARTS HERE</div>
        <h1>Find the Job.<br><span>Build Your Future.</span></h1>
        <p>Create your Jobify account to explore opportunities and take the next step in your career.</p>
    </div>
    """
)

left, content, right = st.columns([1, 1.2, 1])
with content:
    st.link_button("Continue to Sign Up →", DJANGO_SIGNUP_URL, use_container_width=True)
    st.page_link("pages/signin.py", label="Already have an account? Sign in")

st.html(
    """
    <div class="footer">
        <p>© 2026 <span>Jobify</span>. All rights reserved.</p>
        <p>Connecting Talent With Opportunity.</p>
    </div>
    """
)
