"""Deterministic candidate-to-job skill matching.

The score is skill overlap: required skills of the job that appear in the
candidate's profile or resume, divided by all required skills. The LLM never
produces the number; it only explains it. That keeps rankings reproducible and
explainable for recruiters.
"""
from dataclasses import dataclass, field

from .resume_parser import get_resume_text
from .skills import canonical, split_skills, term_in_text


@dataclass
class CandidateProfile:
    explicit_skills: set
    haystack: str
    has_resume: bool
    resume_text_found: bool

    @property
    def has_any_data(self):
        return bool(self.explicit_skills or self.haystack.strip())


@dataclass
class MatchResult:
    score: int | None
    matched: list = field(default_factory=list)
    missing: list = field(default_factory=list)
    required: list = field(default_factory=list)

    def to_dict(self):
        return {
            'score': self.score,
            'matched_skills': self.matched,
            'missing_skills': self.missing,
            'required_skills': self.required,
        }


def load_candidate_profile(customer, resume=None):
    """Build a profile from the candidate's saved details plus a resume file.

    `resume` defaults to the resume saved on the candidate profile; pass an
    application's resume to analyse what was actually submitted.
    """
    resume = resume or customer.resume
    resume_text = get_resume_text(resume) if resume else ''
    parts = [
        customer.professional_title,
        customer.professional_summary,
        customer.skills,
        customer.experience,
        resume_text,
    ]
    return CandidateProfile(
        explicit_skills={canonical(s) for s in split_skills(customer.skills)},
        haystack='\n'.join(p for p in parts if p).lower(),
        has_resume=bool(resume),
        resume_text_found=bool(resume_text),
    )


def score_job(profile, job):
    required = split_skills(job.required_skills)
    matched, missing = [], []
    for skill in required:
        if skill in profile.explicit_skills or term_in_text(skill, profile.haystack):
            matched.append(skill)
        else:
            missing.append(skill)
    score = round(100 * len(matched) / len(required)) if required else None
    return MatchResult(score=score, matched=matched, missing=missing, required=required)


def describe_match(result):
    """A plain, deterministic one-paragraph summary of a MatchResult."""
    if result.score is None:
        return 'This job lists no required skills, so a skill match cannot be calculated.'
    text = f'Matches {len(result.matched)} of {len(result.required)} required skills'
    if result.matched:
        text += f' ({", ".join(result.matched[:6])})'
    text += '.'
    if result.missing:
        text += f' Missing: {", ".join(result.missing[:6])}.'
    return text
