import os, sys, json, unittest
from unittest.mock import patch
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import persuasion

class FakeResponse:
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def read(self,*args):
        return json.dumps({"candidates":[{"content":{"parts":[{"text":json.dumps({"headline":"نقارن الخيارات؟","message":"راجع المواصفات والأسعار المعروضة لاختيار الأنسب"},ensure_ascii=False)}]}}]}).encode()

class DiagnosticsTest(unittest.TestCase):
    def test_json_fenced(self):
        self.assertEqual(persuasion.parse_gemini_text('```json\n{"headline":"x"}\n```')["headline"],"x")
    def test_json_surrounded(self):
        self.assertEqual(persuasion.parse_gemini_text('Here: {"headline":"x"} end')["headline"],"x")
    def test_valid_llm_and_diagnostics(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY":"test-key", "GEMINI_MODEL":"gemini-3.5-flash-lite"}):
            with patch('persuasion.urllib.request.urlopen',return_value=FakeResponse()):
                result=persuasion.generate('comparison')
        self.assertEqual(result['mode'],'llm')
        self.assertEqual(persuasion.diagnostic_status()['last_result'],'llm')
    def test_retry_bad_first_model_output(self):
        good={'headline':'نقارن الخيارات؟','message':'راجع المواصفات والأسعار المعروضة لاختيار الأنسب'}
        with patch.dict(os.environ, {"GEMINI_API_KEY":"test-key"}):
            with patch('persuasion._call_gemini',side_effect=[{'headline':'ع','message':'قصير'}, good]) as mocked:
                result=persuasion.generate('comparison')
        self.assertEqual(result['mode'],'llm')
        self.assertEqual(mocked.call_count,2)
    def test_fallback_when_two_invalid(self):
        with patch.dict(os.environ, {"GEMINI_API_KEY":"test-key"}):
            with patch('persuasion._call_gemini',return_value={'headline':'ع','message':'قصير'}):
                result=persuasion.generate('comparison')
        self.assertEqual(result['mode'],'fallback')
        self.assertEqual(persuasion.diagnostic_status()['reason'],'length')

if __name__=='__main__': unittest.main()
