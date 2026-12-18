# Jobify – Job Portal Platform

<p align="center">
  <strong>A Django-based job portal connecting candidates with recruiters through a simple and organized hiring platform.</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.12%2B-blue?logo=python" />
  <img src="https://img.shields.io/badge/Django-6.1.3-green?logo=django" />
  <img src="https://img.shields.io/badge/Database-SQLite%20%7C%20PostgreSQL-blue?logo=postgresql" />
  <img src="https://img.shields.io/badge/Status-Development-orange" />
</p>

## 📌 Overview

**Jobify** is a web-based job portal developed using Python and Django. It provides a platform where candidates can explore job opportunities, save interesting jobs, submit applications, and track their application status.

Recruiters can request access to the platform, post job openings, manage vacancies, and review candidate applications. An administrator manages recruiter approval and platform activities.

The project focuses on simplifying the recruitment process by bringing job seekers and recruiters together in one application.

## ✨ Features

### 👨‍💻 Candidate Features
- User registration and secure login.
- Browse available job opportunities.
- View detailed job descriptions and requirements.
- Save jobs for future reference.
- Apply for jobs and submit resumes.
- Track submitted applications and their statuses.
- Manage candidate profile information.
- View professional details and resume.

### 🏢 Recruiter Features
- Recruiter registration and approval workflow.
- Post new job openings.
- Update and delete job listings.
- Manage job vacancies and openings.
- View applications received for posted jobs.
- Review candidate profiles and resumes.
- Update application statuses, including shortlisted and rejected.

### 🛡️ Admin Features
- Admin dashboard.
- Review pending recruiter requests.
- Approve or reject recruiter registrations.
- Manage platform activities.
- Monitor candidate applications.

### 🌐 Job Listings
- Integration with the Arbeitnow job board API.
- Display external job opportunities.
- Cache API results to reduce repeated requests.
- Handle API refresh failures using previously cached listings.

## 🛠️ Tech Stack

| Category | Technologies |
|---|---|
| Backend | Python, Django |
| Frontend | HTML, CSS, Django Templates |
| Database | SQLite, PostgreSQL |
| External API | Arbeitnow Job Board API |
| HTTP Requests | Requests |
| Version Control | Git, GitHub |

## 🏗️ Project Architecture

Jobify follows Django's Model-View-Template (MVT) architecture.

```text
Jobify/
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
├── pages/
│   ├── signin.py
│   └── signup.py
│
├── manage.py
├── requirements.txt
└── .env.example
```

### Application Flow

```mermaid
flowchart TD
    A[User visits Jobify] --> B{User Role}
    B --> C[Candidate]
    B --> D[Recruiter]
    B --> E[Admin]

    C --> F[Browse Jobs]
    F --> G[Save or Apply]
    G --> H[Track Applications]

    D --> I[Recruiter Approval]
    I --> J[Post and Manage Jobs]
    J --> K[Review Applications]

    E --> L[Manage Recruiter Requests]
    L --> D
```

## 🗄️ Database Models

The application uses Django ORM for database operations.

| Model | Purpose |
|---|---|
| Customer | Candidate and recruiter profile information |
| JobNotification | Job listings and job details |
| SavedJob | Stores jobs saved by candidates |
| AppliedJob | Stores candidate applications and their statuses |

## ⚙️ Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/Shrikrishna2003/Jobify.git
cd Jobify
```

Make sure you are using the `main` branch:

```bash
git checkout main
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

Refer to `.env.example` for the available configuration variables.

For local development, Django uses SQLite by default. For PostgreSQL, configure the database environment variables described in `.env.example`.

The example file is a reference; Django does not automatically load it. Set the variables in your terminal or development environment.

### 5. Apply database migrations

```bash
python manage.py migrate
```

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

## 📸 Screenshots

Add your actual application screenshots in a `screenshots/` folder and display them here.

Suggested screenshots:
- Landing page
- Candidate dashboard
- Job listings
- Job details and application page
- Saved jobs
- Recruiter dashboard
- Manage job openings
- Admin dashboard

## 🚀 Future Improvements

- Advanced job search and filtering.
- Improved recruiter analytics.
- Email notifications for application updates.
- Enhanced candidate profile management.
- Additional recruitment workflow improvements.

## 👨‍💻 Author

**Shrikrishna Tippanna Mokhashi**

- GitHub: [Shrikrishna2003](https://github.com/Shrikrishna2003)
- LinkedIn: [Shrikrishna Mokhashi](https://www.linkedin.com/in/shrikrishna18)
- Email: shrikrishnamokhashi2003@gmail.com

---

<p align="center">
  Built with Python and Django.
</p>
