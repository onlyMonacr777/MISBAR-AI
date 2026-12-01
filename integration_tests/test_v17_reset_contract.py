"""Static reset-safety contract; no Flask dependency required."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
main=(ROOT/'app.py').read_text()
volt=(ROOT/'demo_store/app.py').read_text()
ui=(ROOT/'demo_store/templates/owner.html').read_text()
assert "@app.post('/api/internal/demo/reset-volt-link')" in main
reset=main.split("def reset_volt_demo_link():",1)[1].split("if __name__",1)[0]
assert 'authorized_owner_server()' in reset
assert "DELETE FROM merchant_sites WHERE site_id=?" in reset
assert "UPDATE connected_sites SET activated=0 WHERE site_id=?" in reset
assert 'DELETE FROM merchant_accounts' not in reset
assert 'DELETE FROM bridge_events' not in reset
assert "@requires('owner')" in volt.split('def owner_demo_reset_link():',1)[0][-100:]
assert 'csrf_check()' in volt.split('def owner_demo_reset_link():',1)[1].split('return jsonify(ok=True',1)[0]
assert 'resetDemoLink' in ui
print('V17 reset static contract passed')
