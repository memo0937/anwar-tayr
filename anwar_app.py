from fastapi import FastAPI, HTTPException, Depends
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.security import HTTPBasic, HTTPBasicCredentials
import secrets, os
from pydantic import BaseModel, Field
from pathlib import Path
import sqlite3, re
from core.db import init_db
from catalog_rescue.web import app as catalog_app

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "anwar_tayr.sqlite3"
app = FastAPI(title="ANWAR TAYR", version="1.1.0")
security = HTTPBasic()
def require_admin(credentials: HTTPBasicCredentials = Depends(security)):
    expected = os.environ.get("ANWAR_ADMIN_PASSWORD", "")
    if len(expected) < 12 or credentials.username != "admin" or not secrets.compare_digest(credentials.password, expected):
        raise HTTPException(status_code=401, detail="Authentication required", headers={"WWW-Authenticate":"Basic"})
    return True
app.mount("/assets", StaticFiles(directory=ROOT / "assets"), name="assets")
app.mount("/catalog", catalog_app)

def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row
    return c

def setup():
    init_db()
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS leads(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
          email TEXT NOT NULL DEFAULT '', company TEXT NOT NULL DEFAULT '',
          interest TEXT NOT NULL DEFAULT '', language TEXT NOT NULL DEFAULT 'en',
          consent INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'new',
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS company_tasks(
          id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'open',
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS service_requests(
          id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
          contact TEXT NOT NULL, request TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'new',
          created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        """)

class LeadIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: str = Field(default="", max_length=160)
    company: str = Field(default="", max_length=120)
    interest: str = Field(default="", max_length=500)
    language: str = Field(default="en", max_length=8)
    consent: bool = False

class TaskIn(BaseModel):
    title: str = Field(min_length=2, max_length=200)

class ServiceRequestIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    contact: str = Field(min_length=3, max_length=160)
    request: str = Field(min_length=10, max_length=2000)

@app.on_event("startup")
def startup(): setup()

@app.get("/health")
def health(): return {"status":"ok","company":"ANWAR TAYR","version":"1.1.0"}

@app.get("/api/summary", dependencies=[Depends(require_admin)])
def summary():
    with db() as c:
        leads=c.execute("SELECT COUNT(*) n FROM leads").fetchone()["n"]
        tasks=c.execute("SELECT COUNT(*) n FROM company_tasks WHERE status='open'").fetchone()["n"]
    return {"leads":leads,"open_tasks":tasks,"product":"Catalog Rescue AI","payments":"disabled"}

@app.get("/api/leads", dependencies=[Depends(require_admin)])
def leads():
    with db() as c:
        return [dict(x) for x in c.execute("SELECT id,name,email,company,interest,language,status,created_at FROM leads ORDER BY id DESC LIMIT 200")]

@app.post("/api/leads", status_code=201)
def create_lead(x: LeadIn):
    email=x.email.strip()
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise HTTPException(400,"Invalid email")
    with db() as c:
        cur=c.execute("INSERT INTO leads(name,email,company,interest,language,consent) VALUES(?,?,?,?,?,?)",
          (x.name.strip(),email,x.company.strip(),x.interest.strip(),x.language,x.consent))
        return {"id":cur.lastrowid,"status":"received"}

@app.get("/api/tasks", dependencies=[Depends(require_admin)])
def tasks():
    with db() as c: return [dict(x) for x in c.execute("SELECT * FROM company_tasks ORDER BY id DESC LIMIT 100")]

@app.post("/api/tasks", status_code=201, dependencies=[Depends(require_admin)])
def create_task(x: TaskIn):
    with db() as c:
        cur=c.execute("INSERT INTO company_tasks(title) VALUES(?)",(x.title.strip(),))
        return {"id":cur.lastrowid,"status":"created"}

@app.post("/api/service-requests", status_code=201)
def create_service_request(x: ServiceRequestIn):
    with db() as c:
        cur=c.execute("INSERT INTO service_requests(name,contact,request) VALUES(?,?,?)", (x.name.strip(),x.contact.strip(),x.request.strip()))
        return {"id":cur.lastrowid,"status":"received","message":"We'll review your request and agree scope and price before work starts."}

@app.get("/api/service-requests", dependencies=[Depends(require_admin)])
def list_service_requests():
    with db() as c:
        return [dict(r) for r in c.execute("SELECT * FROM service_requests ORDER BY id DESC LIMIT 200")]

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="description" content="ANWAR TAYR — practical AI and business automation"><title>ANWAR TAYR | AI Business Operations</title><style>
:root{--bg:#07111f;--panel:#101e30;--gold:#d6ad65;--text:#f4f0e8;--muted:#aab7c8;--line:#26384d}*{box-sizing:border-box}body{margin:0;background:radial-gradient(ellipse at 50% -20%,#1c3550,var(--bg) 55%);color:var(--text);font:16px system-ui,Arial}header,main,footer{max-width:1120px;margin:auto;padding:22px}header{display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line)}.brand{font-weight:850;letter-spacing:2px;color:var(--gold);font-size:23px}.eagle-logo{width:48px;height:48px;object-fit:contain;vertical-align:middle;margin-inline-end:10px;border-radius:8px;background:#030817;display:inline-block}select,button,input,textarea{font:inherit;border-radius:10px;padding:11px;background:#0b1727;color:var(--text);border:1px solid var(--line)}button,.cta{background:var(--gold);color:#101827;border:0;font-weight:750;cursor:pointer;text-decoration:none;padding:12px 18px;border-radius:10px}.hero{padding:70px 0 45px;text-align:center}.eyebrow{color:var(--gold);letter-spacing:3px}.hero h1{font-size:clamp(36px,7vw,68px);margin:12px 0}.hero p{color:var(--muted);font-size:19px;max-width:720px;margin:0 auto 28px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:16px}.card{background:linear-gradient(145deg,#14243a,#0d1929);border:1px solid var(--line);border-radius:18px;padding:22px}.card h3{color:var(--gold)}.section{padding:30px 0}.muted{color:var(--muted)}form{display:grid;gap:12px;max-width:600px;margin:auto}textarea{min-height:90px}footer{color:var(--muted);border-top:1px solid var(--line);font-size:13px}.rtl{direction:rtl;text-align:right}.stats{display:flex;gap:12px;justify-content:center;flex-wrap:wrap}.stat{padding:12px 18px;border:1px solid var(--line);border-radius:12px;color:var(--gold)}a{color:var(--gold)}@media(max-width:600px){header{padding:14px}.hero{padding:48px 0 30px}}
</style></head><body><header><div class="brand"><img class="eagle-logo" src="/assets/eagle-original.png" alt="ANWAR TAYR original eagle logo">ANWAR TAYR</div><select id="lang" aria-label="Language"><option value="en">English</option><option value="ar">العربية</option><option value="fr">Français</option><option value="de">Deutsch</option><option value="tr">Türkçe</option><option value="fa">فارسی</option><option value="es">Español</option><option value="ru">Русский</option><option value="zh">中文</option><option value="hi">हिन्दी</option></select></header>
<main><section class="hero"><div class="eyebrow">AI BUSINESS OPERATIONS</div><h1 data-i="headline">Make business work smarter.</h1><p data-i="sub">We help teams organize product data, reduce repetitive work and make operational decisions with clearer evidence.</p><a class="cta" href="#contact" data-i="cta">Request a product demo</a></section>
<div class="stats"><div class="stat" data-i="stat1">Human-reviewed workflows</div><div class="stat" data-i="stat2">Evidence-linked results</div><div class="stat" data-i="stat3">Multilingual experience</div></div>
<section class="section"><h2 data-i="departments">Our digital departments</h2><div class="grid">
<article class="card"><h3>01 · ANWAR DATA RESCUE</h3><p data-i="p1">Clean and validate product spreadsheets, detect missing fields and duplicates.</p><a href="/catalog" data-i="try">Open product demo →</a></article>
<article class="card"><h3>02 · ANWAR SCRIPT LAB</h3><p data-i="scriptlab">A growing library of practical scripts with documentation and test status.</p><span class="muted" data-i="planned">Building the library</span></article>
<article class="card"><h3>03 · ANWAR BOT FACTORY</h3><p data-i="bots">Telegram bots and task automation, built and tested for specific needs.</p><span class="muted" data-i="planned2">In development</span></article>
<article class="card"><h3>04 · ANWAR CLOUD</h3><p data-i="cloud">Deployment, hosting, monitoring and backups when infrastructure is ready.</p><span class="muted" data-i="planned2">Roadmap — no uptime promise yet</span></article>
<article class="card"><h3>05 · ANWAR CREATIVE STUDIO</h3><p data-i="creative">AI-assisted images, videos and digital content services.</p><span class="muted" data-i="planned2">Roadmap</span></article>
<article class="card"><h3>06 · ANWAR AI SOLUTION FINDER</h3><p data-i="finder">Describe a problem and receive a recommendation from our available solutions.</p><span class="muted" data-i="planned2">Roadmap</span></article>
<article class="card"><h3>07 · ANWAR DIGITAL MARKET</h3><p data-i="market">One place to discover free tools, scripts, bots and custom digital services.</p><span class="muted" data-i="planned2">Roadmap</span></article>
<article class="card"><h3>ANWAR PROOFCHAIN</h3><p data-i="proof">Planned traceability for source values, proposed edits, reasons and human approvals.</p><span class="muted" data-i="planned">Not released yet</span></article>
</div></section>
<section class="section grid"><article class="card"><h2 data-i="freeTitle">Free tools for everyone</h2><p data-i="freeText">Use available public tools without a mandatory subscription.</p></article><article class="card"><h2 data-i="donateTitle">Optional support</h2><p data-i="donateText">If you find the work useful, you may support its creator voluntarily. No payment is required to use free tools.</p><span class="muted" data-i="donateNote">Donation options will be published only after payment details are verified.</span></article></section>
<section class="section card" id="custom"><h2 data-i="customTitle">Request a custom service</h2><p class="muted" data-i="customText">Describe what you need. We will review it and agree on scope, delivery and price before starting. Sending a request does not create a payment obligation.</p><form id="service"><input name="name" required minlength="2" maxlength="100" placeholder="Your name"><input name="contact" required minlength="3" maxlength="160" placeholder="Email or preferred contact"><textarea name="request" required minlength="10" maxlength="2000" placeholder="Describe the service you need"></textarea><button data-i="serviceSend">Send service request</button><div id="serviceMsg" role="status"></div></form></section>
<section class="section card" id="contact"><h2 data-i="contact">Talk to our team</h2><p class="muted" data-i="contactsub">Tell us what operational problem you want to solve. No payment is collected on this site.</p><form id="lead"><input name="name" required minlength="2" maxlength="100" placeholder="Your name"><input name="email" type="email" maxlength="160" placeholder="Email (optional)"><input name="company" maxlength="120" placeholder="Company"><textarea name="interest" maxlength="500" placeholder="What would you like to improve?"></textarea><label class="muted"><input type="checkbox" name="consent"> I agree to be contacted about this request.</label><button data-i="send">Send inquiry</button><div id="msg" role="status"></div></form></section></main><footer>© <span id="year"></span> ANWAR TAYR · AI Business Operations · Local preview. Not a public production service.</footer>
<script>
const T={
en:{departments:"Our departments",scriptlab:"A growing library of practical scripts with documentation and test status.",bots:"Telegram bots and task automation, built and tested for specific needs.",cloud:"Deployment, hosting, monitoring and backups when infrastructure is ready.",creative:"AI-assisted images, videos and digital content services.",finder:"Describe a problem and receive a recommendation from our available solutions.",market:"Discover free tools, scripts, bots and custom digital services.",proof:"Planned traceability for source values, proposed edits, reasons and human approvals.",freeTitle:"Free tools for everyone",freeText:"Use available public tools without a mandatory subscription.",donateTitle:"Optional support",donateText:"If you find the work useful, you may support its creator voluntarily. No payment is required to use free tools.",donateNote:"Donation options will be published only after payment details are verified.",customTitle:"Request a custom service",customText:"Describe what you need. We will agree on scope, delivery and price before starting.",serviceSend:"Send service request",headline:"Make business work smarter.",sub:"We help teams organize product data, reduce repetitive work and make operational decisions with clearer evidence.",cta:"Request a product demo",stat1:"Human-reviewed workflows",stat2:"Evidence-linked results",stat3:"Multilingual experience",p1:"Clean and validate product spreadsheets, detect missing fields and duplicates, and export reviewable results.",p2:"A planned evidence trail connecting source values, suggested changes, confidence and human approval.",p3:"A roadmap for connecting repetitive business workflows with clear audit history.",planned:"In development — not yet released",planned2:"Roadmap",contact:"Talk to our team",contactsub:"Tell us what operational problem you want to solve. No payment is collected on this site.",send:"Send inquiry",try:"Open product demo →"},
ar:{departments:"أقسامنا الرقمية",scriptlab:"مكتبة متنامية من السكربتات العملية مع توثيق وحالة اختبار واضحة.",bots:"بوتات تيليغرام وأتمتة مهام تُبنى وتُختبر حسب الحاجة.",cloud:"نشر واستضافة ومراقبة ونسخ احتياطي عندما تصبح البنية جاهزة.",creative:"خدمات الصور والفيديو والمحتوى بمساعدة الذكاء الاصطناعي.",finder:"اشرح مشكلتك واحصل على اقتراح من الحلول المتاحة لدينا.",market:"اكتشف الأدوات المجانية والسكربتات والبوتات والخدمات الخاصة.",proof:"سجل مخطط لتتبع القيم الأصلية والتعديلات وأسبابها والموافقات البشرية.",freeTitle:"أدوات مجانية للجميع",freeText:"استخدم الأدوات المتاحة دون اشتراك إلزامي.",donateTitle:"دعم اختياري",donateText:"إذا وجدت العمل مفيداً يمكنك دعم صاحبه بمحض اختيارك. لا يلزم الدفع لاستخدام الأدوات المجانية.",donateNote:"سننشر خيارات التبرع بعد التحقق من بيانات الدفع فقط.",customTitle:"اطلب خدمة خاصة",customText:"اشرح ما تحتاجه، وسنتفق على نطاق العمل والتسليم والسعر قبل البدء. إرسال الطلب لا ينشئ أي التزام بالدفع.",serviceSend:"إرسال طلب الخدمة",headline:"نجعل أعمالك أذكى وأسهل.",sub:"نساعد الفرق على تنظيم بيانات المنتجات وتقليل الأعمال المتكررة واتخاذ قرارات تشغيلية بأدلة أوضح.",cta:"اطلب عرضاً تجريبياً",stat1:"مراجعة بشرية للنتائج",stat2:"نتائج مرتبطة بالأدلة",stat3:"تجربة متعددة اللغات",p1:"تنظيف ملفات المنتجات والتحقق منها واكتشاف الحقول الناقصة والتكرارات وتصدير نتائج قابلة للمراجعة.",p2:"مسار إثبات مخطط يربط القيم الأصلية والتعديلات المقترحة والثقة والموافقة البشرية.",p3:"خارطة طريق لربط الأعمال المتكررة مع سجل تدقيق واضح.",planned:"قيد التطوير — لم يُطلق بعد",planned2:"ضمن خارطة الطريق",contact:"تواصل مع فريقنا",contactsub:"أخبرنا بالمشكلة التشغيلية التي تريد حلها. لا نجمع أي مدفوعات عبر هذا الموقع.",send:"إرسال الطلب",try:"افتح تجربة المنتج ←"},
fr:{headline:"Rendez votre activité plus intelligente.",sub:"Nous aidons les équipes à organiser les données produits et réduire les tâches répétitives.",cta:"Demander une démonstration",contact:"Contactez notre équipe",send:"Envoyer",p1:"Nettoyez et validez les fichiers produits.",p2:"Traçabilité des preuves prévue.",p3:"Automatisation des flux de travail.",planned:"En développement",planned2:"Feuille de route"},
de:{headline:"Arbeiten Sie intelligenter.",sub:"Wir helfen Teams, Produktdaten zu ordnen und wiederkehrende Arbeit zu reduzieren.",cta:"Demo anfragen",contact:"Kontakt",send:"Anfrage senden",p1:"Produktdateien bereinigen und prüfen.",p2:"Nachweisprotokoll in Planung.",p3:"Automatisierung von Arbeitsabläufen.",planned:"In Entwicklung",planned2:"Roadmap"},
tr:{headline:"İşinizi daha akıllı hale getirin.",sub:"Ekiplerin ürün verilerini düzenlemesine ve tekrarlanan işleri azaltmasına yardımcı oluyoruz.",cta:"Demo isteyin",contact:"Ekibimizle iletişime geçin",send:"Gönder",p1:"Ürün tablolarını temizleyin ve doğrulayın.",p2:"Kanıt izleme özelliği planlanıyor.",p3:"İş akışı otomasyonu yol haritası.",planned:"Geliştiriliyor",planned2:"Yol haritası"},
fa:{headline:"کسب‌وکار خود را هوشمندتر کنید.",sub:"به تیم‌ها کمک می‌کنیم داده‌های محصول را سامان دهند و کارهای تکراری را کاهش دهند.",cta:"درخواست نسخه نمایشی",contact:"ارتباط با ما",send:"ارسال",p1:"پاک‌سازی و اعتبارسنجی فایل‌های محصولات.",p2:"ردیابی شواهد در دست توسعه.",p3:"نقشه راه خودکارسازی گردش کار.",planned:"در حال توسعه",planned2:"نقشه راه"},
es:{headline:"Haz que tu negocio trabaje mejor.",sub:"Ayudamos a organizar datos de productos y reducir tareas repetitivas.",cta:"Solicitar demostración",contact:"Contacta con el equipo",send:"Enviar",p1:"Limpia y valida hojas de productos.",p2:"Trazabilidad de evidencias prevista.",p3:"Automatización de flujos de trabajo.",planned:"En desarrollo",planned2:"Hoja de ruta"},
ru:{headline:"Сделайте работу бизнеса умнее.",sub:"Помогаем упорядочить данные о товарах и сократить повторяющиеся задачи.",cta:"Запросить демонстрацию",contact:"Связаться с командой",send:"Отправить",p1:"Очистка и проверка таблиц товаров.",p2:"Журнал доказательств в разработке.",p3:"Автоматизация рабочих процессов.",planned:"В разработке",planned2:"План"},
zh:{headline:"让业务运营更智能。",sub:"帮助团队整理产品数据并减少重复工作。",cta:"申请产品演示",contact:"联系我们",send:"发送",p1:"清理并验证产品表格。",p2:"证据追踪功能正在规划中。",p3:"业务流程自动化路线图。",planned:"开发中",planned2:"规划中"},
hi:{headline:"अपने व्यवसाय को अधिक स्मार्ट बनाएं।",sub:"हम टीमों को उत्पाद डेटा व्यवस्थित करने और दोहराए जाने वाले काम कम करने में मदद करते हैं।",cta:"डेमो का अनुरोध करें",contact:"हमसे संपर्क करें",send:"भेजें",p1:"उत्पाद स्प्रेडशीट साफ़ और सत्यापित करें।",p2:"साक्ष्य ट्रैकिंग की योजना है।",p3:"वर्कफ़्लो ऑटोमेशन रोडमैप।",planned:"विकासाधीन",planned2:"योजना"}
};
const lang=document.getElementById('lang');function setLang(l){let d=T[l]||T.en;document.documentElement.lang=l;document.documentElement.dir=['ar','fa'].includes(l)?'rtl':'ltr';document.querySelectorAll('[data-i]').forEach(e=>{let k=e.dataset.i;if(d[k])e.textContent=d[k]});localStorage.setItem('anwar_lang',l)}lang.value=localStorage.getItem('anwar_lang')||((navigator.language||'en').slice(0,2));if(!T[lang.value])lang.value='en';setLang(lang.value);lang.onchange=()=>setLang(lang.value);document.getElementById('year').textContent=new Date().getFullYear();
document.getElementById('service').onsubmit=async e=>{e.preventDefault();let o=Object.fromEntries(new FormData(e.target));let m=document.getElementById('serviceMsg');try{let r=await fetch('/api/service-requests',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(o)});let j=await r.json();if(!r.ok)throw Error(j.detail||'Error');m.textContent=j.message;e.target.reset()}catch(err){m.textContent='Could not send. Please try again.'}};
document.getElementById('lead').onsubmit=async e=>{e.preventDefault();let f=new FormData(e.target),o=Object.fromEntries(f);o.consent=f.has('consent');o.language=lang.value;let m=document.getElementById('msg');try{let r=await fetch('/api/leads',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(o)});let j=await r.json();if(!r.ok)throw Error(j.detail||'Error');m.textContent='Thank you. Your inquiry was recorded.';e.target.reset()}catch(err){m.textContent='Could not send. Please try again.'}};
</script></body></html>"""

@app.get("/admin", response_class=HTMLResponse)
def admin(_auth=Depends(require_admin)):
    return """<!doctype html><html lang='ar' dir='rtl'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><title>ANWAR TAYR Admin</title><style>body{font:16px Arial;background:#07111f;color:#eee;padding:20px;max-width:900px;margin:auto}section{background:#102035;border:1px solid #345;padding:16px;border-radius:12px;margin:12px 0}button{padding:10px;background:#d6ad65;border:0;border-radius:8px}pre{white-space:pre-wrap;overflow-wrap:anywhere}</style><h1><img src="/assets/eagle-original.png" alt="شعار النسر" style="width:42px;height:42px;object-fit:contain;vertical-align:middle;border-radius:7px"> ANWAR TAYR — لوحة التشغيل</h1><p>لوحة محلية تجريبية. لا تفتح الخادم على الإنترنت.</p><section><h3>ملخص</h3><pre id='summary'>تحميل...</pre></section><section><h3>العملاء المحتملون</h3><button onclick='load()'>تحديث</button><pre id='leads'>تحميل...</pre></section><section><h3>إضافة مهمة</h3><input id='task' maxlength='200' placeholder='عنوان المهمة'><button onclick='addTask()'>إضافة</button><pre id='result'></pre></section><script>async function load(){let s=await fetch('/api/summary').then(r=>r.json());document.getElementById('summary').textContent=JSON.stringify(s,null,2);let l=await fetch('/api/leads').then(r=>r.json());document.getElementById('leads').textContent=JSON.stringify(l,null,2)}async function addTask(){let title=document.getElementById('task').value;let r=await fetch('/api/tasks',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title})});document.getElementById('result').textContent=JSON.stringify(await r.json(),null,2)}load()</script></html>"""

@app.get("/", response_class=HTMLResponse)
def home(): return PAGE
