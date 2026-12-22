<h1 align="center">Jobify AI – AI-Powered Job Portal</h1>

<p align="center">
  <strong>An intelligent recruitment platform with a Gemini-powered AI assistant for candidates and recruiters.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-blue?logo=python" alt="Python" />
  <img src="https://img.shields.io/badge/Django-green?logo=django" alt="Django" />
  <img src="https://img.shields.io/badge/Google-Gemini%20AI-4285F4?logo=google" alt="Google Gemini" />
  <img src="https://img.shields.io/badge/Database-SQLite%20%7C%20PostgreSQL-blue?logo=postgresql" alt="Database" />
  <img src="https://img.shields.io/badge/AI-Function%20Calling-purple" alt="AI" />
</p>

## 🌐 Live Deployment

**Live application:** [https://jobify-ai-m2n1.onrender.com/](https://jobify-ai-m2n1.onrender.com/)

Jobify AI is deployed on **Render** using the `ai-agent` branch of this repository. The production deployment uses Django with a Render-managed PostgreSQL database and Google Gemini API for the AI assistant.

> The live service may take a little time to respond after inactivity on the free hosting plan. AI features require a valid `GEMINI_API_KEY` configured in the Render environment; never commit API keys or database credentials to GitHub.

## 📌 Overview

**Jobify AI** is an enhanced version of the Jobify job portal, built using Python and Django with an integrated Google Gemini-powered AI assistant.

The platform connects candidates and recruiters through a common recruitment system while providing AI-assisted features to make job searching, resume evaluation, and recruitment activities more efficient.

Candidates can interact with the AI assistant using natural language to discover jobs, understand application statuses, receive job recommendations, compare their profiles with job requirements, and prepare for interviews.

Recruiters can use the assistant to draft job descriptions, analyze applicants based on relevant skills, and understand hiring statistics.

The AI assistant is implemented as a separate Django application, keeping AI functionality modular and separate from the existing job portal.

## ✨ Features

### 👨‍💻 Candidate Features

- User registration and secure authentication.
- Browse and search job opportunities.
- Save jobs for future reference.
- Apply for jobs and upload resumes.
- Track application history and statuses.
- Manage candidate profiles.
- AI-powered job search using natural language.
- AI-assisted job recommendations.
- Resume and job-description matching.
- Matched and missing skill identification.
- Cover letter assistance.
- Interview preparation guidance.
- Personalized learning roadmaps.

### 🏢 Recruiter Features

- Recruiter registration and approval workflow.
- Create, update, and manage job openings.
- Review candidate applications.
- View candidate resumes and profiles.
- Update application statuses.
- AI-assisted job description drafting.
- Applicant ranking based on explainable skill matching.
- Hiring statistics and recruitment insights.

### 🤖 AI Assistant – Ask Jobify

The platform includes an in-app conversational assistant called **Ask Jobify**, powered by Google's Gemini API.

**Candidate AI Tools**

| Tool                  | Function                                       |
| --------------------- | ---------------------------------------------- |
| `search_jobs`         | Find jobs using natural-language queries       |
| `get_job_details`     | Retrieve detailed job information              |
| `get_my_applications` | Check application history and status           |
| `match_me_to_job`     | Compare candidate skills with job requirements |
| `recommend_jobs`      | Recommend relevant job opportunities           |
| `get_my_profile`      | Retrieve candidate profile information         |

**Recruiter AI Tools**

| Tool                 | Function                                |
| -------------------- | --------------------------------------- |
| `draft_job_posting`  | Generate job-posting drafts             |
| `analyze_applicants` | Analyze applicants using skill matching |
| `hiring_stats`       | Retrieve hiring statistics              |
| `list_my_jobs`       | List jobs managed by the recruiter      |

### 📄 Resume Analysis and Skill Matching

- Extract resume text from PDF and DOCX files.
- Compare resume and profile skills with job requirements.
- Identify matched and missing skills.
- Generate explainable skill-match results.
- Calculate match scores using application logic rather than relying on the language model to invent scores.

### 🔐 Security and Access Control

- Candidate and recruiter role separation.
- Role-based AI tool access.
- Backend-controlled user identity and permissions.
- Recruiter job ownership checks.
- Resume access restrictions.
- AI request rate limiting.
- No automatic job posting or application submission through the AI assistant.

## 🛠️ Tech Stack

| Category        | Technologies            |
| --------------- | ----------------------- |
| Backend         | Python, Django          |
| Frontend        | HTML, CSS, JavaScript   |
| Database        | SQLite, PostgreSQL      |
| AI Model        | Google Gemini API       |
| AI Integration  | Gemini Function Calling |
| Resume Parsing  | PyPDF, python-docx      |
| ORM             | Django ORM              |
| API Requests    | Requests                |
| Version Control | Git, GitHub             |

## 🏗️ Project Architecture

Jobify AI follows Django's Model-View-Template (MVT) architecture, with a separate AI assistant application.

```text
Jobify-AI/
│
├── jobify/
│   ├── settings.py
│   ├── urls.py
│   ├── asgi.py
│   └── wsgi.py
│
├── delivery/
│   ├── models.py
│   ├── views.py
│   ├── forms.py
│   ├── urls.py
│   ├── arbeitnow.py
│   ├── templates/
│   ├── static/
│   └── migrations/
│
├── ai_assistant/
│   ├── models.py
│   ├── views.py
│   ├── permissions.py
│   ├── urls.py
│   ├── services/
│   │   ├── llm.py
│   │   ├── orchestrator.py
│   │   ├── matching.py
│   │   └── resume_parser.py
│   ├── tools/
│   │   ├── base.py
│   │   ├── candidate.py
│   │   └── recruiter.py
│   └── migrations/
│
├── manage.py
├── requirements.txt
├── .env.example
└── AI_ASSISTANT.md
```

### AI Assistant Workflow

```mermaid
flowchart TD
    A[Candidate / Recruiter] --> B[Ask Jobify Chat Interface]
    B --> C[Django AI Chat Endpoint]
    C --> D[Authentication and Role Validation]
    D --> E[AI Orchestrator]
    E <--> F[Google Gemini API]
    E --> G[Role-Based Tool Registry]
    G --> H[Candidate Tools]
    G --> I[Recruiter Tools]
    H --> J[Existing Jobify Models]
    I --> J
    J --> K[Tool Results]
    K --> E
    E --> L[Assistant Response]
    L --> B
```

### AI Architecture Highlights

- Separate `ai_assistant` Django app.
- Gemini function calling for tool selection.
- Role-based tool registration and execution.
- AI orchestration with controlled tool execution rounds.
- Existing Jobify models used as the source of application data.
- Deterministic skill matching logic for explainable results.

## 🔒 AI Safety and Design

- AI tools are restricted according to the authenticated user's role.
- User identity is obtained from the backend request, not model-generated arguments.
- The assistant does not have direct write tools for submitting applications or changing application statuses.
- AI-generated job descriptions are drafts that open in the normal recruiter form and require recruiter review and submission.
- Resume text is extracted in memory; extracted text is not stored by the parser.
- Resume contact information such as email, phone number, and address is not sent to the language model.
- Job listings and links shown in assistant responses are based on application tool results.

## 🗄️ Database Models

The project uses Django ORM.

**Existing Job Portal Models**

| Model           | Purpose                          |
| --------------- | -------------------------------- |
| Customer        | Candidate and recruiter profiles |
| JobNotification | Job listings                     |
| SavedJob        | Saved jobs                       |
| AppliedJob      | Candidate applications           |

**AI Assistant Models**

| Model               | Purpose                               |
| ------------------- | ------------------------------------- |
| ChatSession         | Stores assistant conversations        |
| ChatMessage         | Stores conversation messages          |
| ApplicationAnalysis | Stores applicant skill-match analysis |

## ⚙️ Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/Shrikrishna2003/Jobify.git
cd Jobify
```

Switch to the AI version:

```bash
git checkout ai-agent
```

### 2. Create a virtual environment

```bash
python -m venv venv
```

Activate it:

**Windows**

```powershell
venv\Scripts\activate
```

**macOS / Linux**

```bash
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Refer to `.env.example` and configure the required environment variables.

**Important AI configuration:**

```env
GEMINI_API_KEY=your_gemini_api_key
GEMINI_MODEL=your_supported_gemini_model
AI_MAX_REQUESTS_PER_HOUR=60
```

Get your Gemini API key from [Google AI Studio](https://aistudio.google.com/).

Also configure the Django secret key, database, allowed hosts, and other settings as required.

The `.env.example` file documents the variables; Django does not automatically load it. Set them in your terminal or deployment environment.

### 5. Apply database migrations

```bash
python manage.py migrate
```

This creates the required database tables, including the AI assistant's conversation and analysis models.

### 6. Create an administrator account

```bash
python manage.py createsuperuser
```

### 7. Run the development server

```bash
python manage.py runserver
```

Open:

```text
http://127.0.0.1:8000/
```

Sign in as a candidate or approved recruiter to access the **Ask Jobify** assistant.

## 🧪 Testing

Run the Django test suite:

```bash
python manage.py test
```

The AI assistant documentation describes tests covering:

- Access control and role-based permissions.
- Tool scoping.
- Skill matching.
- Resume parsing.
- Job draft prefill.
- Gemini client behavior with mocked HTTP requests.

The documented suite includes 65 AI assistant tests and 33 existing application tests. Run the suite locally to verify the current result.

## 📸 Screenshots

Create a `screenshots/` folder and add actual application screenshots.

Suggested screenshots:

- Jobify AI landing page.
- Candidate dashboard.
- Ask Jobify chat interface.
- AI natural-language job search.
- Resume and job skill matching.
- AI job recommendations.
- Recruiter dashboard.
- AI job description drafting.
- Applicant analysis results.

## 🚀 Production Deployment (Render)

The project is configured for deployment on [Render](https://render.com/).

### Deployment configuration

| Setting | Value |
| --- | --- |
| Hosting platform | Render Web Service |
| Repository | [Shrikrishna2003/Jobify](https://github.com/Shrikrishna2003/Jobify) |
| Deployment branch | `ai-agent` |
| Application server | Gunicorn |
| Database | Render PostgreSQL |
| AI provider | Google Gemini API |

### Build command

```bash
pip install -r requirements.txt && python manage.py collectstatic --noinput
```

### Start command

```bash
python manage.py migrate --noinput && gunicorn jobify.wsgi:application --bind 0.0.0.0:$PORT
```

### Environment variables

Configure the required values in **Render Dashboard → Jobify Web Service → Environment**. Use the actual database connection details from your Render PostgreSQL instance.

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Django secret key |
| `DJANGO_DEBUG` | Set to `False` in production |
| `ALLOWED_HOSTS` | Include the deployed Render hostname |
| `DATABASE_URL` or the database variables expected by project settings | PostgreSQL connection |
| `GEMINI_API_KEY` | Google Gemini API key |
| `GEMINI_MODEL` | Supported Gemini model configured for the project |

Keep secrets in Render's environment settings. Do not add real credentials to `.env.example`, source code, or Git commits.

### Deployment steps

1. Connect the GitHub repository to Render.
2. Select the `ai-agent` branch.
3. Create a Render Web Service and configure the build and start commands above.
4. Create a Render PostgreSQL database in the same region and connect it using the database configuration expected by the Django settings.
5. Add the required environment variables, including the Gemini API key.
6. Deploy the service and open the live application: [Jobify AI](https://jobify-ai-m2n1.onrender.com/).

New commits pushed to the `ai-agent` branch are deployed automatically when auto-deploy is enabled.

## 🚀 Future Improvements

- Streaming AI responses.
- Enhanced conversational memory.
- More advanced resume analysis.
- Improved job recommendation algorithms.
- Shared cache infrastructure for distributed rate limiting.
- Persistent private file storage for production deployments.
- Additional recruiter analytics and insights.

## 👨‍💻 Author

**Shrikrishna Tippanna Mokhashi**

- GitHub: [Shrikrishna2003](https://github.com/Shrikrishna2003)
- LinkedIn: [Shrikrishna Mokhashi](https://www.linkedin.com/in/shrikrishna18)
- Email: [shrikrishnamokhashi2003@gmail.com](mailto\:shrikrishnamokhashi2003@gmail.com)

---

<p align="center">
&#x20; Built with Python, Django, and Google Gemini AI.
</p>
