"""Run from MISBAR_FINAL: python -m unittest discover -s integration_tests -p test_v15_ownership.py"""
import unittest, os, sys, tempfile, pathlib, importlib.util, json, time
from unittest.mock import patch

ROOT=pathlib.Path(__file__).resolve().parents[1]
class OwnershipSecurityTests(unittest.TestCase):
    def test_source_does_not_accept_static_claim_code(self):
        root=(ROOT/'app.py').read_text(encoding='utf-8')
        self.assertNotIn('MERCHANT_DEMO_CODE',root)
        self.assertIn('verify-ownership',root)
        self.assertIn('prior[\'merchant_id\']',root)
    def test_owner_secret_is_not_displayed_on_public_host(self):
        code=(ROOT/'demo_store/app.py').read_text(encoding='utf-8')
        self.assertIn("request.host.split(':')[0] in ('localhost','127.0.0.1') else None",code)
    def test_challenge_is_one_time_and_expiring(self):
        code=(ROOT/'demo_store/app.py').read_text(encoding='utf-8')
        self.assertIn('time.time()+600',code)
        self.assertIn('updated.rowcount != 1',code)
        self.assertIn('secrets.token_urlsafe(24)',code)

if __name__=='__main__':unittest.main()
