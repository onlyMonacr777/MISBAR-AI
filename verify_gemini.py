"""Live Gemini connectivity check; run locally with: python verify_gemini.py.
Does not print or save your credentials or any raw HTTP error body.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / '.env', override=True)
sys.path.insert(0, str(Path(__file__).resolve().parent))
import persuasion


def run():
    key = os.getenv('GEMINI_API_KEY', '').strip()
    model = os.getenv('GEMINI_MODEL', 'gemini-3.5-flash-lite').strip()
    if not key:
        print('FAILED: missing_key. Add a NEW Gemini API key to .env')
        return 2
    print('Model:', model)
    print('Step 1: Checking Gemini API response ...')
    # Real request, not a mock; no user or shopping data is sent during this connectivity check.
    request = {
        'contents': [{'role': 'user', 'parts': [{'text': 'Return only JSON with keys headline and message. headline: an Arabic welcoming headline 3-60 chars. message: Arabic greeting 8-220 chars. No markdown and no other keys.'}]}],
        'generationConfig': {'temperature': 0, 'maxOutputTokens': 150},
    }
    try:
        answer = persuasion._call_gemini(key, model, request, timeout=30)
        # _call_gemini intentionally enforces JSON for the actual app: the smoke check
        # likewise sends a JSON-only request and validates content below.
        if not isinstance(answer, dict) or not answer.get('headline') or not answer.get('message'):
            raise ValueError('unexpected_output')
    except urllib.error.HTTPError as exc:
        code = exc.code
        labels = {400: 'bad_request_or_unsupported_schema', 401: 'key_rejected', 403: 'permission_or_api_restriction', 404: 'model_unavailable', 429: 'quota_or_rate_limit'}
        print('FAILED: HTTP', code, labels.get(code, 'api_error'))
        print('Check model access and billing in Google AI Studio; the key remains private.')
        return 3
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        print('FAILED: connection_or_timeout', type(exc).__name__)
        return 4
    except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print('FAILED: response_format', type(exc).__name__)
        return 5
    print('SUCCESS: Live Gemini returned a valid JSON response.')
    print('Step 2: Testing MISBAR response processing ...')
    from unittest.mock import patch
    with patch.dict(os.environ, {'GEMINI_API_KEY': key, 'GEMINI_MODEL': model}):
        result = persuasion.generate('comparison', behavior={'source': 'local_self_test'})
    diagnostic = persuasion.diagnostic_status()
    if result.get('mode') == 'llm':
        print('SUCCESS: MISBAR accepted a real generated shopping-assistance response.')
        return 0
    print('FAILED: MISBAR rejected the generated response:', diagnostic['reason'], 'HTTP:', diagnostic['http_status'])
    return 6


if __name__ == '__main__':
    raise SystemExit(run())
