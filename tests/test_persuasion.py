import os
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0,os.path.dirname(os.path.dirname(__file__)))
from persuasion import fallback, generate, validate, build_prompt, normalize_and_validate, parse_gemini_text

class PersuasionTest(unittest.TestCase):
    def test_no_key_is_transparently_rules(self):
        with patch.dict(os.environ, {'GEMINI_API_KEY':''}):
            d=generate('comparison')
        self.assertEqual(d['mode'],'rules')
        self.assertEqual(d['cta'],'اعرض المقارنة')

    def test_six_part_prompt(self):
        prompt,context=build_prompt('shipping',{'name':'A','price':100,'specs':['بطارية']},None,{'shipping_view':2})
        for part in ('ROLE:','CONTEXT:','TASK:','RULES:','FORMAT:','EXAMPLES:'):
            self.assertIn(part,prompt)
        self.assertIn('shipping_view',context)

    def test_reject_wrong_reason(self):
        d={'headline':'مقارنة سريعة','message':'هذه مقارنة سريعة بين المنتجين','cta':'اعرض المقارنة','reason_targeted':'shipping'}
        with self.assertRaises(ValueError):validate(d,'comparison')

    def test_reject_fabricated_number(self):
        d={'headline':'مقارنة سريعة','message':'تخفيض السعر إلى 999 ريال للطلب','cta':'اعرض المقارنة','reason_targeted':'comparison'}
        with self.assertRaises(ValueError):validate(d,'comparison',allowed_numbers={'299'})

    def test_model_reason_mismatch_is_ignored_and_action_is_server_owned(self):
        raw={'headline':'مقارنة سريعة','message':'يمكنك مراجعة السعر والمواصفات معًا',
             'cta':'زر مختلف','reason_targeted':'shipping'}
        d=normalize_and_validate(raw,'comparison')
        self.assertEqual(d['mode'],'llm')
        self.assertEqual(d['reason_targeted'],'comparison')
        self.assertEqual(d['cta'],'اعرض المقارنة')

    def test_model_only_needs_headline_and_message(self):
        raw={'headline':'نقارن المنتجين؟','message':'راجع المواصفات والأسعار المعروضة للمقارنة'}
        self.assertEqual(normalize_and_validate(raw,'comparison')['mode'],'llm')

    def test_code_fence_json(self):
        self.assertEqual(parse_gemini_text('```json\n{"headline":"أهلا"}\n```')['headline'],'أهلا')

    def test_model_fabricated_number_still_rejected(self):
        raw={'headline':'فرصة مقارنة','message':'احصل على خصم 999 ريال غير موجود'}
        with self.assertRaises(ValueError): normalize_and_validate(raw,'comparison',{'299'})

    def test_llm_network_failure_fallback(self):
        with patch.dict(os.environ, {'GEMINI_API_KEY':'fake-token'}):
            with patch('persuasion.urllib.request.urlopen',side_effect=TimeoutError('offline')):
                d=generate('comparison')
        self.assertEqual(d['mode'],'fallback')
        self.assertIn('notice',d)

    def test_llm_valid_response(self):
        import json
        from unittest.mock import MagicMock
        good={'headline':'مقارنة سريعة','message':'نقدر نقارن السعر والمواصفات لتختار الأنسب','cta':'اعرض المقارنة','reason_targeted':'comparison'}
        class Context:
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,*args):return json.dumps({'candidates':[{'content':{'parts':[{'text':json.dumps(good,ensure_ascii=False)}]}}]},ensure_ascii=False).encode()
        with patch.dict(os.environ, {'GEMINI_API_KEY':'fake-token'}):
            with patch('persuasion.urllib.request.urlopen',return_value=Context()):
                d=generate('comparison')
        self.assertEqual(d['mode'],'llm')

if __name__=='__main__':unittest.main()
