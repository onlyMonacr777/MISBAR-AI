"""Misbar persuasion layer: verified product context, optional real LLM, safe deterministic fallback."""
import json
import os
import re
import urllib.request
import urllib.error

REASON_LABELS = {
    "comparison": "المقارنة بين منتجات",
    "shipping": "التوصيل والشحن",
    "trust": "الاسترجاع والثقة",
    "price": "الميزانية والقيمة",
    "cart": "مراجعة الطلب"
}
ACTIONS = {"comparison":"اعرض المقارنة", "shipping":"تفاصيل الشحن", "trust":"شروط الاسترجاع", "price":"راجع المواصفات", "cart":"راجع السلة"}
DEFAULTS = {
    "comparison": ("محتار بين الخيارين؟", "نقدر نقارن لك السعر والمواصفات المسجلة لكل منتج، حتى تختار الأنسب لاستخدامك."),
    "shipping": ("خلّ التوصيل واضحًا", "راجع رسوم الشحن وموعد الوصول التجريبي قبل اتخاذ قرارك."),
    "trust": ("اطمئن قبل الطلب", "يمكنك مراجعة سياسة الاسترجاع التجريبية وشروط المنتج قبل الشراء."),
    "price": ("خلّنا نراجع القيمة", "شاهد المواصفات والبدائل وأسعارها، واختَر ما يناسب ميزانيتك."),
    "cart": ("راجع تفاصيل طلبك", "تحقق من المنتجات والمبلغ النهائي قبل تأكيد الطلب التجريبي.")
}
PROHIBITED = ("لفترة محدودة", "تبقّى", "آخر قطعة", "اشتر الآن", "فرصة لا تعوض", "نضمن لك", "خصم حصري", "مجانا", "مجاني 100")


def status():
    return {"mode":"llm" if os.getenv("GEMINI_API_KEY", "").strip() else "rules", "provider":"Google Gemini API" if os.getenv("GEMINI_API_KEY", "").strip() else "قواعد سلوكية", "real_llm_ready":bool(os.getenv("GEMINI_API_KEY", "").strip())}


def fallback(reason, mode="rules", error=None):
    r = reason if reason in DEFAULTS else "cart"
    title, message = DEFAULTS[r]
    d = {"headline":title, "message":message, "cta":ACTIONS[r], "reason_targeted":r, "mode":mode}
    if error: d["notice"] = "تعذر توليد رسالة جديدة، فعُرضت مساعدة آمنة بديلة."
    return d


def build_prompt(reason, product, alternative, behavior):
    """Six fields workshop requested: role, context, task, rules, format, examples."""
    facts = {
        "reason": REASON_LABELS[reason],
        "product": {k:product[k] for k in ("name", "price", "desc", "specs") if product and k in product} if product else {},
        "alternative": {k:alternative[k] for k in ("name", "price", "desc", "specs") if alternative and k in alternative} if alternative else {},
        "behavior": behavior,
        "store_policy": {"shipping":"توصيل تجريبي من يومين إلى خمسة أيام عمل؛ الشحن مجاني للطلبات فوق 500 ريال", "returns":"سياسة تجريبية تتيح طلب الاسترجاع خلال 14 يومًا"}
    }
    instruction = """ROLE: أنت مساعد شراء في منصة مِسبار MISBAR، تساعد المتسوق باحترام وشفافية دون ضغط.
CONTEXT: ستصلك بيانات سلوك مجهولة المصدر وأوصاف منتجات تجريبية من المتجر فقط.
TASK: اكتب رسالة مساعدة سياقية مختصرة تحل عائق القرار، لا تدفع للشراء بأي ثمن.
RULES: العربية فقط؛ لا تستنتج مشاعر مؤكدة؛ لا تذكر مراقبة سلوك الزائر؛ لا تخترع تقييمًا أو تخفيضًا أو ضمانًا؛ لا تصف ميزة ليست في بيانات المنتج؛ لا تستخدم إلحاحًا أو ندرة أو ضغطًا؛ لا تطلب بيانات شخصية؛ إذا نقصت البيانات اسأل سؤالًا بسيطًا. قدم دعوة إجراء واحدة فقط.
FORMAT: أرجع JSON فقط بمفتاحين نصيين: headline و message. لا تكتب cta أو reason_targeted؛ يحددهما الخادم بنفسه. طول العنوان من 3 إلى 60 حرفًا والنص من 8 إلى 220 حرفًا.
EXAMPLES: reason=comparison => {"headline":"تحتاج مقارنة سريعة؟","message":"نقدر نعرض السعر والمواصفات جنبًا إلى جنب."}; reason=shipping => {"headline":"تبغى تتأكد من التوصيل؟","message":"راجع الرسوم ومدة التوصيل قبل إكمال طلبك."}.
"""
    return instruction, json.dumps(facts, ensure_ascii=False)


def validate(raw, reason, allowed_numbers=None):
    if not isinstance(raw, dict): raise ValueError("not_object")
    if set(raw) != {"headline", "message", "cta", "reason_targeted"}: raise ValueError("wrong_schema")
    if any(not isinstance(raw[k],str) for k in raw): raise ValueError("not_string")
    title, msg = raw["headline"].strip(), raw["message"].strip()
    if not (3<=len(title)<=60 and 8<=len(msg)<=220): raise ValueError("length")
    if raw["reason_targeted"] != reason or raw["cta"] != ACTIONS[reason]: raise ValueError("reason_or_action")
    combined=title+" "+msg
    if any(x in combined for x in PROHIBITED): raise ValueError("unverified_claim")
    if "http" in combined.lower() or "www." in combined.lower(): raise ValueError("unsupported_url")
    # Numeric claims must originate from provided catalog/policies; never make up a price or duration.
    allowed_numbers = set(allowed_numbers or [])
    if any(x not in allowed_numbers for x in re.findall(r"[0-9]+", combined)): raise ValueError("unverified_number")
    # Omit numerals unless copied from actual provided policy/specs; avoid incorrect new numerical claims.
    return {"headline":title,"message":msg,"cta":ACTIONS[reason],"reason_targeted":reason,"mode":"llm"}


def parse_gemini_text(content):
    """Decode structured Gemini output without mistaking ordinary text for JSON."""
    if not isinstance(content, str) or not content.strip():
        raise ValueError("empty_model_text")
    text = content.strip().lstrip("\ufeff")
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Some models wrap a valid object in a short explanatory sentence.
        i = text.find("{")
        if i < 0:
            raise ValueError("invalid_json")
        try:
            obj, _ = json.JSONDecoder().raw_decode(text[i:])
            return obj
        except json.JSONDecodeError as exc:
            raise ValueError("invalid_json") from exc


def normalize_and_validate(raw, reason, allowed_numbers=None):
    """Keep user-facing copy from AI, derive action and reason ONLY on the server.

    This avoids false fallback when the model adds, translates or omits action
    fields, while the content itself still passes the strict fact/safety checks.
    """
    if not isinstance(raw, dict):
        raise ValueError("not_object")
    candidate = {
        "headline": raw.get("headline"),
        "message": raw.get("message"),
        "cta": ACTIONS[reason],
        "reason_targeted": reason,
    }
    return validate(candidate, reason, allowed_numbers)


def _gemini_response_text(payload):
    candidates = payload.get("candidates") or []
    if not candidates:
        raise ValueError("missing_candidates")
    parts = (candidates[0].get("content") or {}).get("parts") or []
    text = "".join(part.get("text", "") for part in parts if isinstance(part, dict))
    if not text.strip():
        raise ValueError("empty_model_text")
    return text


# Safe diagnostic codes only. No keys, prompts, or raw AI responses are stored.
LAST_DIAGNOSTIC = {"last_result": "not_tested", "reason": None, "http_status": None}


def diagnostic_status():
    return {"model": os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(), **LAST_DIAGNOSTIC}


def _response_text(data):
    if not isinstance(data, dict):
        raise ValueError("unexpected_api_response")
    return _gemini_response_text(data)


def _call_gemini(token, model, data, timeout=25):
    endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(data, ensure_ascii=False).encode("utf-8"),
        headers={"x-goog-api-key": token, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as response:
        payload = json.loads(response.read(100000).decode("utf-8"))
    return parse_gemini_text(_response_text(payload))


def _request_data(instruction, context, structured=True):
    config = {"temperature": 0.2, "maxOutputTokens": 1800}
    if structured:
        config.update({
            "responseMimeType": "application/json",
            "responseSchema": {
                "type": "OBJECT",
                "properties": {
                    "headline": {"type": "STRING"},
                    "message": {"type": "STRING"},
                },
                "required": ["headline", "message"],
                "propertyOrdering": ["headline", "message"],
            },
        })
    return {
        "systemInstruction": {"parts": [{"text": instruction}]},
        "contents": [{"role": "user", "parts": [{"text": context}]}],
        "generationConfig": config,
    }


def generate(reason, product=None, alternative=None, behavior=None):
    """One structured request, then a simpler retry for malformed *model* output.

    Never turns unchecked model output into a customer-facing claim.
    """
    global LAST_DIAGNOSTIC
    if reason not in DEFAULTS:
        return fallback("cart", error=True)
    token = os.getenv("GEMINI_API_KEY", "").strip()
    if not token:
        LAST_DIAGNOSTIC = {"last_result":"rules", "reason":"missing_key", "http_status":None}
        return fallback(reason)
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    if not re.fullmatch(r"[a-zA-Z0-9._-]+", model):
        LAST_DIAGNOSTIC = {"last_result":"fallback", "reason":"invalid_model_name", "http_status":None}
        return fallback(reason, mode="fallback", error=True)
    instruction, context = build_prompt(reason, product, alternative, behavior or {})
    factual = json.dumps({"p": product, "a": alternative, "shipping": "500 2 5", "returns": "14"}, ensure_ascii=False)
    allowed = set(re.findall(r"[0-9]+", factual))
    for attempt in (1, 2):
        try:
            guidance = instruction if attempt == 1 else instruction + "\nأعد المحاولة: JSON صالح فقط، مفاتيح headline و message، لا أرقام ولا خصومات ولا كلام إضافي خارج JSON."
            result = _call_gemini(token, model, _request_data(guidance, context, structured=(attempt==1)))
            good = normalize_and_validate(result, reason, allowed)
            LAST_DIAGNOSTIC = {"last_result":"llm", "reason":None, "http_status":None}
            return good
        except urllib.error.HTTPError as exc:
            # Retry malformed-payload errors only, not permissions/quota/model errors.
            code = exc.code
            print(f"GEMINI DIAGNOSTIC: HTTP {code}", flush=True)
            LAST_DIAGNOSTIC = {"last_result":"fallback", "reason":"api_http_error", "http_status":code}
            if code == 400 and attempt == 1:
                continue
            break
        except (ValueError, KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            reason_code = str(exc)
            if reason_code not in {"not_object", "wrong_schema", "not_string", "length", "reason_or_action", "unverified_claim", "unsupported_url", "unverified_number", "empty_model_text", "missing_candidates", "unexpected_api_response", "invalid_json"}:
                reason_code = type(exc).__name__
            print(f"GEMINI DIAGNOSTIC: invalid_response {reason_code}", flush=True)
            LAST_DIAGNOSTIC = {"last_result":"fallback", "reason":reason_code, "http_status":None}
            if attempt == 1:
                continue
            break
        except Exception as exc:
            print(f"GEMINI DIAGNOSTIC: {type(exc).__name__}", flush=True)
            LAST_DIAGNOSTIC = {"last_result":"fallback", "reason":type(exc).__name__, "http_status":None}
            break
    return fallback(reason, mode="fallback", error=True)
