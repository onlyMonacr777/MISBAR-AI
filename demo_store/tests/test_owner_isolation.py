"""Owner dashboard contract: read-only and no administrative Misbar links."""
from pathlib import Path

def test_owner_read_only_ui():
    owner=Path(__file__).resolve().parents[1]/'templates'/'owner.html'
    text=owner.read_text(encoding='utf8')
    assert '{{api_base}}/dashboard' not in text
    assert 'تفعيل مِسبار الآن' not in text
    assert 'إيقاف التفعيل' not in text
    assert '/api/owner/summary' in (owner.parent.parent/'static'/'owner.js').read_text(encoding='utf8')
