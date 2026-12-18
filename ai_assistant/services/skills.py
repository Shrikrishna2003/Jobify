"""Skill normalisation helpers.

Jobify stores skills as free text ("Python, Django, REST API"), so everything is
normalised to a canonical lowercase form before comparing.
"""
import re
from collections import defaultdict

ALIASES = {
    'js': 'javascript', 'ecmascript': 'javascript', 'ts': 'typescript',
    'py': 'python', 'python3': 'python',
    'node': 'node.js', 'nodejs': 'node.js', 'node js': 'node.js',
    'reactjs': 'react', 'react.js': 'react',
    'vuejs': 'vue', 'vue.js': 'vue', 'angularjs': 'angular',
    'postgres': 'postgresql', 'psql': 'postgresql', 'mongo': 'mongodb',
    'k8s': 'kubernetes', 'golang': 'go', 'c sharp': 'c#',
    'dotnet': '.net', 'dot net': '.net',
    'ml': 'machine learning', 'nlp': 'natural language processing',
    'dl': 'deep learning',
    'restful api': 'rest', 'restful apis': 'rest', 'rest api': 'rest',
    'rest apis': 'rest', 'restful': 'rest',
    'drf': 'django rest framework', 'amazon web services': 'aws',
    'gcp': 'google cloud', 'html5': 'html', 'css3': 'css',
}

# Short skill names that are also ordinary words or letters. They are only matched
# against a candidate's explicit skills field, never against free resume text.
AMBIGUOUS = {'go', 'r', 'c'}

_REVERSE = defaultdict(set)
for _alias, _canon in ALIASES.items():
    _REVERSE[_canon].add(_alias)

_SPLIT = re.compile(r'[,;\n|\u2022\u00b7]+|\s/\s')


def canonical(skill):
    value = re.sub(r'\s+', ' ', (skill or '').strip().lower())
    value = value.strip(' \t;:,-\u2022').rstrip('.')
    return ALIASES.get(value, value)


def split_skills(text):
    """Split a free-text skills string into unique canonical skills, in order."""
    seen = []
    for part in _SPLIT.split(text or ''):
        skill = canonical(part)
        if 1 <= len(skill) <= 50 and skill not in seen:
            seen.append(skill)
    return seen


def term_in_text(skill, haystack):
    """True if the skill (or a known alias) appears as a whole term in lowercase text."""
    if not skill or not haystack:
        return False
    variants = {skill} | _REVERSE.get(skill, set())
    for variant in variants:
        if variant in AMBIGUOUS:
            continue
        pattern = r'(?<![a-z0-9+#.])' + re.escape(variant) + r'(?![a-z0-9+#])'
        if re.search(pattern, haystack):
            return True
    return False
