# مِسبار V20 — تلميحات دخول لجنة التحكيم

## ما تغير؟
- صفحة دخول مدير مِسبار تعرض **2027** على Render فقط عند ضبط `MISBAR_PUBLISHED_DEMO=1` وأن تكون القيمة الحقيقية لـ `MISBAR_ADMIN_PASSWORD` هي `2027`. إذا لم تتطابق، لا تظهر تلميحات قد تكون خاطئة.
- صفحة إنشاء حساب مالك ڤولت تعرض رمز الدعوة المحدد في `VOLT_OWNER_INVITE_CODE` عند تفعيل `VOLT_SHOW_DEMO_CREDENTIALS=1`؛ لن يظهر على الإنترنت إذا لم يُضبط رمز دعوة صالح (16 حرفًا على الأقل).
- كلمات مرور التاجر والمالك والعميل ليست محددة في النظام؛ كل شخص يختار كلمة مروره عند التسجيل. أضفنا نص توضيح أسفل حقل كلمة المرور بدل عرض بيانات خاطئة.

## Render: misbar-final-2026 / Environment

    MISBAR_ADMIN_PASSWORD = 2027
    MISBAR_PUBLISHED_DEMO = 1

لا تغير `MISBAR_LAB_KEY`؛ يجب أن يبقى متطابقًا بين الخدمتين.

## Render: volt-mobile-final / Environment

    VOLT_OWNER_INVITE_CODE = MISBAR-OWNER-DEMO
    VOLT_SHOW_DEMO_CREDENTIALS = 1

بعد حفظ المتغيرات، أعد نشر الخدمتين من الالتزام الجديد، وافتح صفحات `/admin/login` و`/register` الخاصة بڤولت.

## تنبيه للعرض فقط
هذه الإعدادات تنشر كلمة مرور الإدارة ورمز دعوة المالك للزوار، وتسمح لأي زائر باستخدامهما. استخدموها فقط مع بيانات وهمية في بيئة عرض مؤقتة، ولا تضعوا معلومات عملاء حقيقية. بعد التحكيم، احذفوا متغيرَي إظهار التلميحات، واستبدلوا الكلمات برموز طويلة وفريدة. خدمتا Render المجانيتان لا تضمنان استمرار ملفات SQLite بين النشرات.

## تحديث GitHub من VS Code (داخل MISBAR-GITHUB)
انسخي **الملفات المعدلة فقط** من النسخة V20 إلى مجلد `MISBAR-GITHUB` مع الاحتفاظ بملف `.git` وعدم نسخ `.env` أو قواعد بيانات.
ثم:

    git status
    git add app.py demo_store/app.py templates/admin_login.html templates/portal_auth.html demo_store/templates/auth.html static/css/portal.css demo_store/static/roles.css V20_RENDER_JUDGES_AR.md
    git diff --cached --name-only
    git commit -m "MISBAR V20 - Public judging demo login hints"
    git push origin main

ملاحظة: سطر `git add` يعمل إذا كانت الملفات داخل `MISBAR-GITHUB` كما وردت.
