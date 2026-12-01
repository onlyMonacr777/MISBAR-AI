from pathlib import Path
root=Path(__file__).resolve().parents[1]
source=(root/'app.py').read_text(encoding='utf8')
portal=(root/'templates/merchant_dashboard.html').read_text(encoding='utf8')
assert '/merchant/login' in source and '/merchant/register' in source
assert 'merchant_site()' in source and 'merchant_metrics' in source
assert 'valid_merchant_post' in source and 'merchant_only' in source
assert 'UPDATE connected_sites SET activated=? WHERE site_id=?' in source
assert 'stats' in portal and 'merchant/activation' in portal
print('Static V12 contract checks passed')
