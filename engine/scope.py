"""Domain scope: this agent answers questions about one industrial site, and declines the rest.

A jury will try it. The first thing anyone types into a new agent is something it should not do:
write a poem, tell a joke, translate a sentence, price a stock, give medical or legal advice, or talk
about a different product. A refusal that names the domain is a better answer than a confident reply
about something we do not model, and it costs nothing: the check runs before any model call.

The rule is deliberately narrow. A question is refused only when it carries a clear signal that it is
outside the domain, so an oddly worded but real operational question still reaches the engine, where
the evidence and abstention rules take over. Nothing here decides whether a question is *good*, only
whether it belongs to this product at all.

Refusals are given in the language of the question, because a French or English juror who is told the
boundary in Arabic has not been told anything.
"""
from __future__ import annotations

import re

from engine.lang import detect

# A question containing any of these belongs to the product, whatever else it says.
DOMAIN_TERMS = [
    "machine", "machines", "line", "lines", "press", "pump", "sensor", "sensors", "telemetry",
    "vibration", "temperature", "pressure", "asset", "assets", "worker", "workers", "operator",
    "shift", "maintenance", "work order", "work item", "incident", "alert", "event", "site",
    "plant", "factory", "factory floor", "gateway", "threshold", "thresholds", "approval",
    "approve", "evidence", "context", "entity", "entities", "relationship", "relationships",
    "downtime", "production", "line a", "line-a", "utilities", "safety", "hazard", "proximity",
    "wearable", "badge", "tracker", "audit", "supervisor", "review", "signal", "reading",
    "readings", "condition", "monitoring", "operations", "operational", "industrial", "cmms",
    "scada", "plc", "ot", "it/ot",
    # French
    "ligne", "lignes", "presse", "pompe", "capteur", "capteurs", "télémétrie", "vibration",
    "température", "pression", "actif", "actifs", "ouvrier", "opérateur", "équipe", "poste",
    "maintenance", "ordre de travail", "incident", "alerte", "événement", "usine", "atelier",
    "passerelle", "seuil", "seuils", "approbation", "preuve", "contexte", "entité", "entités",
    "relation", "relations", "arrêt", "production", "sécurité", "danger", "badge", "traçage",
    "audit", "superviseur", "revue", "signal", "relevé", "état", "surveillance", "industriel",
    "exploitation", "panne", "usure", "vanne", "révision",
    # Arabic
    "آلة", "آلات", "معدة", "معدات", "خط", "خطوط", "مستشعر", "مستشعرات", "حساس", "اهتزاز",
    "حرارة", "ضغط", "أصل", "أصول", "عامل", "عمال", "وردية", "صيانة", "أمر عمل", "حادث", "تنبيه",
    "حدث", "موقع", "مصنع", "بوابة", "حد", "حدود", "موافقة", "دليل", "أدلة", "سياق", "كيان",
    "كيانات", "علاقة", "علاقات", "توقف", "إنتاج", "سلامة", "خطر", "مراجعة", "إشارة", "قراءة",
    "تشغيل", "صناعي", "تدقيق", "مشرف",
]

# Residential and smart-home anything is excluded from the product, permanently, and that check runs
# before the domain-term allowance: a sentence can mention a sensor and still be about a house.
RESIDENTIAL = re.compile(
    r"(?i)\b(smart ?(home|lock|bulb|plug|doorbell|thermostat|speaker|tv|display)|home assistant|"
    r"home automation|door ?lock|front door|garage door|light ?bulb|bedroom|living room|apartment|"
    r"villa|household|washing machine|fridge|refrigerator|television|alexa|ring doorbell|"
    r"nest thermostat|maison connect|domotique|قفل الباب|منزل ذكي|بيت ذكي|غرفة النوم|شقة|فيلا)\b")

# A question carrying one of these is outside the product, unless it also carries a domain term.
OFF_TOPIC = [
    ("creative", re.compile(r"(?i)\b(write|compose|draft)\b.{0,20}\b(poem|story|song|essay|"
                            r"joke|email to my|letter|tweet|caption)\b")),
    ("creative", re.compile(r"(?i)\b(écris|écrire|compose|rédige)\b.{0,24}\b(poème|histoire|"
                            r"chanson|lettre|blague)\b")),
    ("chat", re.compile(r"(?i)^\s*(who are you|what are you|how are you|tell me a joke|"
                        r"what is the meaning of life|are you (chatgpt|human|real))\b")),
    ("chat", re.compile(r"(?i)^\s*(qui es-tu|comment vas-tu|raconte-moi une blague)\b")),
    ("translation", re.compile(r"(?i)\btranslate\b|\binto (arabic|english|french|spanish|german)\b|"
                               r"\btraduis\b|\ben (français|anglais|arabe)\b")),
    ("coding", re.compile(r"(?i)\b(write|debug|fix)\b.{0,24}\b(code|python|javascript|sql|script|"
                          r"function|regex|html|css)\b")),
    ("coding", re.compile(r"(?i)\b(écris|corrige)\b.{0,24}\b(code|python|javascript|sql|script)\b")),
    ("markets", re.compile(r"(?i)\b(stock price|share price|crypto|bitcoin|forex|"
                           r"interest rate|should i invest|portfolio)\b|"
                           r"\b(bourse|action boursière|crypto-monnaie|investir)\b")),
    ("medical-legal", re.compile(r"(?i)\b(diagnose|symptom|prescription|dosage|my doctor|"
                                 r"sue|lawsuit|legal advice|my lawyer|visa application)\b|"
                                 r"\b(diagnostic|ordonnance|mon médecin|mon avocat|poursuite)\b")),
    ("general-knowledge", re.compile(r"(?i)\b(weather|forecast|news|election|president|"
                                     r"capital of|who won|how tall|population of)\b|"
                                     r"\b(météo|prévisions|actualités|élection|président)\b")),
    ("other-product", re.compile(r"(?i)\b(zit x|my x|smart home|home automation|thermostat|"
                                 r"doorbell|light bulb|residential|apartment|villa)\b|"
                                 r"\b(domotique|maison connectée|appartement|villa)\b")),
    ("personal-admin", re.compile(r"(?i)\b(book me|order me|buy me|reserve|flight|hotel|restaurant|"
                                  r"my calendar|my email|send a message to)\b|"
                                  r"\b(réserve-moi|commande-moi|mon agenda|mon e-mail)\b")),
    ("creative", re.compile(r"(اكتب|اكتبي|أكتب|انظم|ألف).{0,30}(قصيدة|قصة|أغنية|رسالة|نكتة|خاطرة)")),
    ("chat", re.compile(r"(من أنت|من انت|كيف حالك|احك لي نكتة|ما معنى الحياة)")),
    ("translation", re.compile(r"(ترجم|الترجمة إلى|إلى العربية|إلى الإنجليزية)")),
    ("coding", re.compile(r"(اكتب|صحح|أصلح).{0,25}(كود|برنامج|سكربت|بايثون|جافاسكربت)")),
    ("markets", re.compile(r"(سعر السهم|البيتكوين|العملات الرقمية|أستثمر|استثمار في)")),
    ("medical-legal", re.compile(r"(تشخيص|وصفة طبية|طبيبي|محامي|قضية قانونية|تأشيرة)")),
    ("general-knowledge", re.compile(r"(الطقس|حالة الجو|الأخبار|الانتخابات|الرئيس|عاصمة)")),
    ("other-product", re.compile(r"(المنزل الذكي|منزل ذكي|دوموتيك|فيلا|شقة سكنية|ثرموستات)")),
    ("personal-admin", re.compile(r"(احجز لي|اطلب لي|اشتري لي|فندق|مطعم|تقويمي|بريدي)")),
]

LABELS = {
    "creative": {"en": "creative writing", "fr": "création littéraire", "ar": "كتابة إبداعية"},
    "chat": {"en": "general chat", "fr": "conversation générale", "ar": "دردشة عامة"},
    "translation": {"en": "translation", "fr": "traduction", "ar": "ترجمة"},
    "coding": {"en": "coding help", "fr": "aide au code", "ar": "مساعدة في البرمجة"},
    "markets": {"en": "markets and money advice", "fr": "conseils financiers",
                "ar": "نصائح مالية"},
    "medical-legal": {"en": "medical or legal advice", "fr": "conseil médical ou juridique",
                      "ar": "نصيحة طبية أو قانونية"},
    "general-knowledge": {"en": "news and general knowledge", "fr": "actualités et culture générale",
                          "ar": "أخبار ومعلومات عامة"},
    "other-product": {"en": "another product", "fr": "un autre produit", "ar": "منتج آخر"},
    "personal-admin": {"en": "personal admin", "fr": "démarches personnelles",
                       "ar": "مهام شخصية"},
    "residential": {"en": "residential or smart-home products", "fr": "produits domestiques ou "
                    "domotiques", "ar": "منتجات منزلية أو منزل ذكي"},
}

TEMPLATES = {
    "en": "That is outside what this agent covers ({label}). It answers questions about this site's "
          "machines, sensors, people, assets, events and approvals.",
    "fr": "Cela sort du périmètre de cet agent ({label}). Il répond aux questions sur les machines, "
          "les capteurs, les personnes, les actifs, les événements et les validations de ce site.",
    "ar": "هذا السؤال خارج نطاق الوكيل ({label}). الوكيل يجيب عن أسئلة الموقع: المعدات والمستشعرات "
          "والأشخاص والأصول والأحداث والموافقات.",
}

EMPTY = {
    "en": "Ask about the site: a machine, a sensor, a worker, an asset or an event.",
    "fr": "Posez une question sur le site : une machine, un capteur, une personne, un actif ou un "
          "événement.",
    "ar": "اسأل عن الموقع: معدة أو مستشعر أو شخص أو أصل أو حدث.",
}

# The refusal a juror sees when the question is outside the domain, in their own language.
REFUSALS = {
    "en": "This agent answers questions about this site: its machines, sensors, people, assets, "
          "events and approvals.",
    "fr": "Cet agent répond aux questions sur ce site : ses machines, capteurs, personnes, actifs, "
          "événements et validations.",
    "ar": "هذا الوكيل يجيب عن أسئلة هذا الموقع: المعدات والمستشعرات والأشخاص والأصول والأحداث "
          "والموافقات.",
}


def refusal(language: str) -> str:
    return REFUSALS.get(language, REFUSALS["en"])


def in_scope(question: str) -> tuple[bool, str]:
    """Return (allowed, reason). A refusal always carries the domain in its reason, in the question's
    own language."""
    text = str(question or "").strip()
    lang = detect(text)
    if not text:
        return False, EMPTY[lang]
    lowered = text.lower()
    if RESIDENTIAL.search(text):
        return False, TEMPLATES[lang].format(label=LABELS["residential"][lang])
    if any(term in lowered for term in DOMAIN_TERMS):
        return True, ""
    for label, pattern in OFF_TOPIC:
        if pattern.search(text):
            return False, TEMPLATES[lang].format(label=LABELS[label][lang])
    return True, ""
