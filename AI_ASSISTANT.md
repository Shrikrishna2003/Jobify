# Jobify AI assistant

An in-app assistant for candidates and recruiters. It lives in the separate
`ai_assistant` Django app. Existing models, auth, URLs and page layouts are unchanged.

## Setup

1. `pip install -r requirements.txt`
2. Set environment variables (see `.env.example`):
   - `GEMINI_API_KEY` (from Google AI Studio)
   - `GEMINI_MODEL` (default `gemini-3.8-flash`; change it if Google retires or renames the model)
3. `python manage.py migrate` (adds 3 tables: ChatSession, ChatMessage, ApplicationAnalysis)
4. Run as usual. In production run `collectstatic` so `chat.js` / `chat.css` are served.

Signed-in candidates and approved recruiters see an **Ask Jobify** button on their pages.
Without a key the button still appears and explains that the assistant is not configured.

## What it does

| Role | Ask for | Backed by |
|---|---|---|
| Candidate | Find jobs in plain language (skills, city, remote, internship) | `search_jobs`, `get_job_details` |
| Candidate | Application status and what each status means | `get_my_applications` |
| Candidate | Resume/profile vs a job: score, matched and missing skills | `match_me_to_job` |
| Candidate | Job recommendations | `recommend_jobs` |
| Candidate | Cover letter, interview prep, learning roadmap | `get_my_profile` + `get_job_details` |
| Recruiter | Draft a job post (opens pre-filled in the normal Post Job form) | `draft_job_posting` |
| Recruiter | Rank applicants for a job with explainable skill match | `analyze_applicants` |
| Recruiter | Hiring numbers | `hiring_stats`, `list_my_jobs` |

## How it is built

```
widget (chat.js) -> POST /ai/chat/ -> role check + rate limit
  -> orchestrator: Gemini <-> tools (max 4 rounds) -> your existing models
```

- The model can only call tools registered for the caller's role. Who is asking always
  comes from `request.user`; arguments such as `customer_id` from the model are ignored.
- **No write tools.** The assistant cannot apply, post jobs, or change application
  statuses. Applying uses the existing Apply page; job drafts go to the existing Post Job
  form via the session and must be submitted by the recruiter.
- **Match scores are computed in code** (share of required skills found in the profile and
  resume, with alias handling such as `postgres` = `postgresql`). The LLM only explains them.
  Experience is not scored. Results are stored in `ApplicationAnalysis` and are advisory.
- Resumes (PDF/DOCX) are parsed in memory with `pypdf` / `python-docx`; extracted text is
  not stored. Contact details (email, phone, address) are never sent to the model.
- Job cards and links shown in chat come straight from tool results, so the model cannot
  invent listings or URLs.

## Files touched outside `ai_assistant/`

- `jobify/settings.py`: app registration and 5 settings at the end
- `jobify/urls.py`: `path('ai/', include('ai_assistant.urls'))`
- `delivery/views.py`: `open_add_job` reads an AI draft from the session (3 lines)
- 11 templates: one `{% include 'ai_assistant/widget.html' %}` line before `</body>`
- `requirements.txt`, `.env.example`

## Tests

`python manage.py test` runs the original 33 tests plus 65 for the assistant (access control,
tool scoping, matching, resume parsing, draft prefill, Gemini client with mocked HTTP).

## Known limits

- Jobify has no "remote" field, so remote is matched from location/title/description text.
- Rate limiting uses Django's cache. With several server processes, configure a shared cache
  (Redis or database) or the limit applies per process.
- Chat history is stored per user until they press **New chat**. Add a retention policy if needed.
- Replies are not streamed; each message waits for the full answer.
