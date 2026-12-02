"""Run with python -m unittest integration_tests.test_external_store_v21 in installed Flask environment."""
import unittest
from unittest.mock import patch
from flask import session

class ExternalStoreTests(unittest.TestCase):
    def setUp(self):
        from app import app
        self.app=app
        self.app.config.update(TESTING=True)
        self.client=app.test_client()

    def test_anonymous_external_portal_requires_login(self):
        r=self.client.get('/merchant/external')
        self.assertEqual(r.status_code,302)
        self.assertIn('/merchant/login',r.location)

    def test_anonymous_proof_creation_denied(self):
        self.assertEqual(self.client.post('/merchant/external/site',data={'origin':'https://someone.example.com'}).status_code,401)

    def test_unverified_event_forbidden(self):
        r=self.client.post('/api/external/ext-'+'0'*32+'/event',headers={'Origin':'https://example.com'},json={'kind':'price_dwell','session':'012345678901'})
        self.assertEqual(r.status_code,403)

    def test_url_validation(self):
        from external_stores import _canonical
        self.assertEqual(_canonical('https://shop.example.com'),('https://shop.example.com','shop.example.com'))
        for url in ('http://shop.example.com','https://localhost','https://user:pwd@example.com','https://example.com/steal','https://example.com:8443','https://127.0.0.1'):
            self.assertIsNone(_canonical(url),url)

if __name__=='__main__':unittest.main()
