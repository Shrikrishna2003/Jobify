"""Checks your Gemini key: lists models you can use and times one test call.

Run from the Jobify-main folder (same PowerShell window where you set the key):
    python test_gemini.py
    python test_gemini.py gemini-2.5-flash-lite
The key is read from GEMINI_API_KEY and is never printed.
"""
import os
import sys
import time

import requests

BASE = 'https://generativelanguage.googleapis.com/v1beta'
key = os.environ.get('GEMINI_API_KEY', '')
if not key:
    sys.exit('GEMINI_API_KEY is not set in this window. Set it first, then run again.')
headers = {'x-goog-api-key': key, 'Content-Type': 'application/json'}

print('1) Models your key can use (text generation):')
try:
    r = requests.get(f'{BASE}/models?pageSize=200', headers=headers, timeout=30)
    print('   HTTP', r.status_code)
    if r.ok:
        names = sorted(
            m['name'].split('/', 1)[1] for m in r.json().get('models', [])
            if 'generateContent' in m.get('supportedGenerationMethods', [])
        )
        for name in names:
            if 'gemini' in name and not any(x in name for x in ('image', 'tts', 'audio', 'live', 'embedding')):
                print('   -', name)
    else:
        print('  ', r.text[:400])
except requests.RequestException as e:
    print('   Could not reach Google:', e.__class__.__name__)

model = sys.argv[1] if len(sys.argv) > 1 else os.environ.get('GEMINI_MODEL', 'gemini-2.5-flash-lite')
print(f'\n2) Test call to {model} (waits up to 90 seconds)...')
start = time.time()
try:
    r = requests.post(
        f'{BASE}/models/{model}:generateContent', headers=headers, timeout=90,
        json={'contents': [{'role': 'user', 'parts': [{'text': 'Reply with the single word: ready'}]}]},
    )
    print(f'   HTTP {r.status_code} in {time.time() - start:.1f}s')
    print('  ', r.text[:500].replace('\n', ' '))
except requests.RequestException as e:
    print(f'   Failed after {time.time() - start:.1f}s: {e.__class__.__name__}')