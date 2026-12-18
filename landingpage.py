
import streamlit as st

# ==========================================
# PAGE CONFIGURATION
# ==========================================

st.set_page_config(
    page_title="Jobify | Find Your Future",
    page_icon="💼",
    layout="wide",
    initial_sidebar_state="collapsed"
)


# ==========================================
# CUSTOM CSS
# ==========================================

st.markdown("""
<style>

@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

* {
    font-family: 'Inter', sans-serif;
}

.stApp {
    background: #080f1c;
    color: #ffffff;
}

[data-testid="stHeader"] {
    background: transparent;
}

[data-testid="stToolbar"] {
    right: 1rem;
}

.block-container {
    max-width: 1200px;
    padding-top: 1rem;
    padding-bottom: 3rem;
}

#MainMenu, footer {
    visibility: hidden;
}

/* NAVBAR */

.navbar {
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 18px 5px;
    border-bottom: 1px solid #1e293b;
    margin-bottom: 65px;
}

.logo {
    font-size: 28px;
    font-weight: 800;
    color: #ffffff;
    letter-spacing: -1px;
}

.logo span {
    color: #34d399;
}

.nav-tagline {
    color: #94a3b8;
    font-size: 13px;
    letter-spacing: 1px;
}

/* HERO SECTION */

.hero {
    text-align: center;
    padding: 25px 10px 35px;
}

.hero-tag {
    display: inline-block;
    background: rgba(52, 211, 153, 0.10);
    border: 1px solid rgba(52, 211, 153, 0.3);
    color: #34d399;
    padding: 10px 20px;
    border-radius: 30px;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 1px;
    margin-bottom: 28px;
}

.hero h1 {
    font-size: clamp(40px, 6vw, 68px);
    font-weight: 800;
    line-height: 1.15;
    letter-spacing: -3px;
    color: #f8fafc;
    margin: 0 auto 22px;
}

.hero h1 span {
    color: #34d399;
}

.hero p {
    max-width: 650px;
    margin: 0 auto;
    font-size: 17px;
    line-height: 1.8;
    color: #94a3b8;
}

/* AUTH BUTTONS */

div[data-testid="stPageLink"] a {
    display: flex;
    justify-content: center;
    min-width: 190px;
    padding: 14px 20px;
    border: 1px solid #34d399;
    border-radius: 9px;
    background: #34d399;
    color: #071521 !important;
    font-size: 15px;
    font-weight: 700;
    text-decoration: none !important;
    transition: all 0.25s ease;
}

div[data-testid="stPageLink"] a p {
    color: inherit !important;
}

div[data-testid="stPageLink"] a:hover {
    background: #10b981;
    border-color: #10b981;
    transform: translateY(-3px);
}

div[data-testid="stPageLink"] a[href*="signin"] {
    background: transparent;
    color: #34d399 !important;
}

div[data-testid="stPageLink"] a[href*="signin"]:hover {
    background: rgba(52, 211, 153, 0.10);
    border-color: #34d399;
}

.auth-btn {
    display: inline-block;
    text-decoration: none !important;
    text-align: center;
    min-width: 190px;
    padding: 17px 28px;
    border-radius: 9px;
    font-size: 15px;
    font-weight: 700;
    transition: all 0.25s ease;
}

.primary-btn {
    background: #34d399;
    color: #071521 !important;
    border: 1px solid #34d399;
}

.primary-btn:hover {
    background: #10b981;
    transform: translateY(-3px);
}

.secondary-btn {
    background: transparent;
    color: #34d399 !important;
    border: 1px solid #34d399;
}

.secondary-btn:hover {
    background: rgba(52, 211, 153, 0.10);
    transform: translateY(-3px);
}

/* SECTION HEADINGS */

.section-heading {
    text-align: center;
    margin: 90px 0 38px;
}

.section-heading h2 {
    font-size: 32px;
    font-weight: 800;
    color: #f8fafc;
    margin-bottom: 12px;
}

.section-heading p {
    color: #94a3b8;
    font-size: 15px;
}

/* FEATURE CARDS */

.feature-card {
    background: #111c2d;
    border: 1px solid #26364c;
    border-radius: 14px;
    padding: 30px 25px;
    min-height: 205px;
    transition: all 0.25s ease;
}

.feature-card:hover {
    border-color: #34d399;
    transform: translateY(-5px);
}

.feature-icon {
    font-size: 32px;
    margin-bottom: 18px;
}

.feature-card h3 {
    font-size: 18px;
    font-weight: 700;
    color: #f8fafc;
    margin-bottom: 12px;
}

.feature-card p {
    color: #94a3b8;
    font-size: 13px;
    line-height: 1.8;
}

/* CAREER JOURNEY */

.journey-card {
    background: #111c2d;
    border: 1px solid #26364c;
    border-radius: 14px;
    padding: 28px 15px;
    text-align: center;
    transition: all 0.25s ease;
}

.journey-card:hover {
    border-color: #34d399;
}

.journey-number {
    color: #34d399;
    font-size: 30px;
    font-weight: 800;
    margin-bottom: 8px;
}

.journey-card p {
    color: #cbd5e1;
    font-size: 13px;
    margin: 0;
}

/* CTA SECTION */

.cta {
    background: linear-gradient(120deg, #102c2a, #12253a);
    border: 1px solid #285447;
    border-radius: 18px;
    padding: 48px 20px;
    text-align: center;
    margin-top: 85px;
}

.cta h2 {
    font-size: 30px;
    font-weight: 800;
    color: #ffffff;
    margin-bottom: 12px;
}

.cta p {
    color: #a7b9c8;
    font-size: 14px;
    margin-bottom: 25px;
}

/* FOOTER */

.footer {
    text-align: center;
    color: #64748b;
    font-size: 12px;
    border-top: 1px solid #1e293b;
    padding-top: 25px;
    margin-top: 75px;
}

.footer span {
    color: #34d399;
}

/* RESPONSIVE DESIGN */

@media (max-width: 768px) {

    .navbar {
        margin-bottom: 40px;
    }

    .nav-tagline {
        font-size: 10px;
    }

    .hero h1 {
        letter-spacing: -1.5px;
    }

    .hero p {
        font-size: 14px;
    }

    .section-heading {
        margin-top: 55px;
    }

    .section-heading h2 {
        font-size: 25px;
    }

    .cta h2 {
        font-size: 24px;
    }
}

</style>
""", unsafe_allow_html=True)


# ==========================================
# NAVBAR
# ==========================================

st.html("""
<div class="navbar">
    <div class="logo">
        Job<span>ify.</span>
    </div>

    <div class="nav-tagline">
        YOUR CAREER. YOUR FUTURE.
    </div>
</div>
""")


# ==========================================
# HERO SECTION
# ==========================================

st.html("""
<div class="hero">

    <div class="hero-tag">
        ✦ YOUR NEXT OPPORTUNITY STARTS HERE
    </div>

    <h1>
        Find the Job.<br>
        <span>Build Your Future.</span>
    </h1>

    <p>
        Discover opportunities, connect with recruiters,
        and take the next step in your career.
        Your dream job is closer than you think.
    </p>

</div>
""")


# ==========================================
# SIGNUP AND SIGNIN BUTTONS
# ==========================================

auth_spacer_left, signup_link, auth_gap, signin_link, auth_spacer_right = st.columns(
    [2, 1, 0.15, 1, 2]
)
with signup_link:
    st.page_link("pages/signup.py", label="Get Started →", use_container_width=True)
with signin_link:
    st.page_link("pages/signin.py", label="Sign In", use_container_width=True)


# ==========================================
# FEATURES SECTION
# ==========================================

st.html("""
<div class="section-heading">

    <h2>Everything You Need to Get Hired</h2>

    <p>
        Powerful tools to simplify your job search journey.
    </p>

</div>
""")

col1, col2, col3 = st.columns(3, gap="medium")

features = [
    {
        "icon": "🔍",
        "title": "Discover Jobs",
        "description": "Explore opportunities that match your skills, interests, and career goals."
    },
    {
        "icon": "👤",
        "title": "Connect with Recruiters",
        "description": "Build professional connections and interact with potential employers."
    },
    {
        "icon": "📊",
        "title": "Track Applications",
        "description": "Manage your applications and stay updated on your job search progress."
    }
]

for col, feature in zip([col1, col2, col3], features):

    with col:

        st.html(f"""
        <div class="feature-card">

            <div class="feature-icon">
                {feature['icon']}
            </div>

            <h3>{feature['title']}</h3>

            <p>
                {feature['description']}
            </p>

        </div>
        """)


# ==========================================
# CAREER JOURNEY SECTION
# ==========================================

st.html("""
<div class="section-heading">

    <h2>Your Career Journey Starts Here</h2>

    <p>
        Three simple steps to move closer to your dream career.
    </p>

</div>
""")

s1, s2, s3 = st.columns(3, gap="medium")

steps = [
    ("01", "Create Your Profile"),
    ("02", "Explore Opportunities"),
    ("03", "Get Hired")
]

for col, step in zip([s1, s2, s3], steps):

    with col:

        st.html(f"""
        <div class="journey-card">

            <div class="journey-number">
                {step[0]}
            </div>

            <p>{step[1]}</p>

        </div>
        """)


# ==========================================
# CALL TO ACTION
# ==========================================

st.html("""
<div class="cta">

    <h2>Ready to Take the Next Step?</h2>

    <p>
        Create your account and start exploring
        new career opportunities today.
    </p>

    <a class="auth-btn primary-btn" href="signup">
       Join Jobify Today →
    </a>

</div>
""")


# ==========================================
# FOOTER
# ==========================================

st.html("""
<div class="footer">

    <p>
        © 2026 <span>Jobify</span>. All rights reserved.
    </p>

    <p>
        Connecting Talent With Opportunity.
    </p>

</div>
""")
