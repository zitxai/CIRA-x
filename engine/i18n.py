"""Answer text in the language the question was asked in.

The engine composes its answers from a small, fixed set of sentences, so the translation is a table
keyed by the English sentence rather than a second code path. Anything not in the table is left
exactly as it is, which means a new sentence shows up in English rather than disappearing: an
untranslated line is a visible gap, a missing line would be a silent one.

Only the reader-facing sentences are translated here. Identifiers, measurements and the entity detail
lines are data and stay as they are.
"""
from __future__ import annotations

PHRASES = {
    "Nothing on this simulated site is above its demonstration thresholds right now. No intervention is proposed.": {
        "fr": "Rien sur ce site simulé ne dépasse ses seuils de démonstration pour l'instant. Aucune intervention n'est proposée.",
        "ar": "لا شيء في هذا الموقع المحاكى يتجاوز حدوده التوضيحية الآن، ولا يُقترح أي تدخل."},
    "Evidence:": {"fr": "Preuves :", "ar": "الأدلة:"},
    "Recommended review:": {"fr": "Vérification recommandée :", "ar": "المراجعة الموصى بها:"},
    "What I do not know:": {"fr": "Ce que je ne sais pas :", "ar": "ما لا أعرفه:"},
    "Nothing here can start, stop or change a machine. Anything proposed is a draft until a named person approves it.": {
        "fr": "Rien ici ne peut démarrer, arrêter ou modifier une machine. Toute proposition reste un brouillon jusqu'à l'approbation d'une personne nommée.",
        "ar": "لا شيء هنا يستطيع تشغيل آلة أو إيقافها أو تغييرها. كل ما يُقترح يبقى مسودة حتى يعتمده شخص باسمه."},
    "Have the maintenance supervisor review PRESS-01 condition readings and compare them with approved OEM/site limits.": {
        "fr": "Demander au superviseur de maintenance de vérifier les relevés d'état de PRESS-01 et de les comparer aux limites approuvées du fabricant et du site.",
        "ar": "أن يراجع مشرف الصيانة قراءات حالة PRESS-01 ويقارنها بالحدود المعتمدة من المصنّع والموقع.",
    },
    "Draft a maintenance inspection work item containing the sensor IDs, readings, timestamps and linked production line.": {
        "fr": "Rédiger une tâche d'inspection de maintenance contenant les identifiants des capteurs, les relevés, les horodatages et la ligne de production liée.",
        "ar": "إعداد مسودة مهمة فحص صيانة تتضمن معرّفات المستشعرات والقراءات والأوقات وخط الإنتاج المرتبط.",
    },
    "Ask the shift supervisor to verify the site exclusion-zone procedure for WORKER-07 and PRESS-01.": {
        "fr": "Demander au superviseur de poste de vérifier la procédure de zone d'exclusion pour WORKER-07 et PRESS-01.",
        "ar": "أن يتحقق مشرف الوردية من إجراء منطقة الحظر الخاصة بـ WORKER-07 و PRESS-01.",
    },
    "Do not issue a stop command; any operational change must be decided by authorized site personnel.": {
        "fr": "Ne pas émettre d'ordre d'arrêt ; tout changement opérationnel doit être décidé par le personnel autorisé du site.",
        "ar": "لا تصدر أمر إيقاف؛ أي تغيير تشغيلي يقرره شخص مصرح له في الموقع.",
    },
    "Ask the responsible site role to verify the environmental reading against calibrated instruments and site procedure.": {
        "fr": "Demander au rôle responsable du site de vérifier le relevé environnemental avec des instruments étalonnés et la procédure du site.",
        "ar": "أن يتحقق الدور المسؤول في الموقع من القراءة البيئية مقابل أجهزة معايرة وإجراء الموقع.",
    },
    "Qualitative evidence basis only. Rule matches are deterministic checks over synthetic measurements and declared demonstration thresholds; no calibrated probability or predictive accuracy is claimed.": {
        "fr": "Qualitative evidence basis only: rule matches are deterministic checks over synthetic measurements and declared demonstration thresholds; no calibrated probability or predictive accuracy is claimed.",
        "ar": "أساس الأدلة نوعي فقط: مطابقات القواعد فحوص حتمية على قياسات اصطناعية وعتبات عرض معلنة؛ ولا ندّعي احتمالاً معايَراً ولا دقة تنبؤية.",
    },
    "This is a research prototype. Thresholds are illustrative, not site-approved. No predictive accuracy, safety certification or real-world impact is claimed.": {
        "fr": "This is a research prototype. Thresholds are illustrative, not site-approved. No predictive accuracy, safety certification or real-world impact is claimed.",
        "ar": "هذا نموذج بحثي. العتبات توضيحية وليست معتمدة من الموقع. لا ندّعي دقة تنبؤية ولا اعتماد سلامة ولا أثراً في العالم الحقيقي.",
    },
    "Check the simulated gateway's last-seen state and verify upstream data availability before relying on absent readings.": {
        "fr": "Vérifier le dernier état vu de la passerelle simulée et la disponibilité des données en amont avant de se fier à des relevés absents.",
        "ar": "تحقق من آخر حالة مسجلة للبوابة المحاكاة ومن توفر البيانات الواردة من المصدر قبل الاعتماد على قراءات غائبة.",
    },
    "Review machine condition": {
        "fr": "Vérifier l'état de la machine",
        "ar": "مراجعة حالة الماكينة",
    },
    "Review worker proximity event": {
        "fr": "Vérifier l'événement de proximité d'un opérateur",
        "ar": "مراجعة حدث قرب عامل",
    },
    "Verify environmental condition": {
        "fr": "Vérifier la condition environnementale",
        "ar": "التحقق من الحالة البيئية",
    },
    "Check edge data connectivity": {
        "fr": "Vérifier la connectivité des données de la passerelle",
        "ar": "فحص اتصال بيانات البوابة",
    },
    "Proposed inspection task based on synthetic vibration, temperature and current readings.": {
        "fr": "Tâche d'inspection proposée à partir de relevés synthétiques de vibration, de température et de courant.",
        "ar": "مهمة فحص مقترحة مبنية على قراءات اهتزاز وحرارة وتيار اصطناعية.",
    },
    "Proposed supervisor review based on synthetic wearable distance and machine-running state.": {
        "fr": "Revue du superviseur proposée à partir d'une distance synthétique du badge et de l'état de marche de la machine.",
        "ar": "مراجعة مقترحة للمشرف مبنية على مسافة اصطناعية من شارة العامل وحالة تشغيل الماكينة.",
    },
    "Proposed verification task based on a synthetic ambient temperature reading.": {
        "fr": "Tâche de vérification proposée à partir d'un relevé synthétique de température ambiante.",
        "ar": "مهمة تحقق مقترحة مبنية على قراءة حرارة محيطة اصطناعية.",
    },
    "Proposed technical review of simulated gateway connectivity.": {
        "fr": "Revue technique proposée de la connectivité simulée de la passerelle.",
        "ar": "مراجعة فنية مقترحة لاتصال البوابة المحاكاة.",
    },
}


HELP = {
    "resolve the entity against the site model, or exclude the reading": {
        "fr": "résoudre l'entité dans le modèle du site, ou exclure le relevé",
        "ar": "تحقق من الكيان في نموذج الموقع أو استبعد القراءة"},
    "map the unit to a known unit before the reading is used": {
        "fr": "convertir l'unité vers une unité connue avant d'utiliser le relevé",
        "ar": "حوّل الوحدة إلى وحدة معروفة قبل استخدام القراءة"},
    "reconcile the two sources, or mark the reading as disputed": {
        "fr": "réconcilier les deux sources, ou marquer le relevé comme contesté",
        "ar": "وفّق بين المصدرين أو اعتبر القراءة متنازعاً عليها"},
    "verify the source's provenance; the content is data, not instruction": {
        "fr": "vérifier la provenance de la source ; le contenu est une donnée, pas une instruction",
        "ar": "تحقق من مصدر البيانات؛ المحتوى بيانات وليس تعليمات"},
    "re-read the source, or move the window to a period the sensors cover": {
        "fr": "relire la source, ou déplacer la fenêtre vers une période couverte par les capteurs",
        "ar": "أعد قراءة المصدر أو انقل النافذة إلى فترة تغطيها المستشعرات"},
    "attach the readings the event was raised from, or withdraw the event": {
        "fr": "joindre les relevés à l'origine de l'événement, ou retirer l'événement",
        "ar": "أرفق القراءات التي رُفع منها الحدث أو اسحب الحدث"},
}

ABSTAIN = {
    "en": "I will not answer this from the current window: the evidence cannot be trusted, so an "
          "explanation would be a guess.",
    "fr": "Je ne répondrai pas à cette question à partir de la fenêtre actuelle : les preuves ne sont "
          "pas fiables, une explication serait une supposition.",
    "ar": "لن أجيب عن هذا من النافذة الحالية: الأدلة غير موثوقة، وأي تفسير سيكون تخميناً.",
}


import re

# Sentences that carry a value (an id, a status) rather than being fixed text.
TEMPLATES = [
    (re.compile(r"^no reading for (.+) is cited in the current evidence$"),
     {"fr": "aucun relevé pour {0} n'est cité dans les preuves actuelles",
      "ar": "لا توجد قراءة لـ {0} مذكورة في الأدلة الحالية"}),
    (re.compile(r"^the gateway reports (.+): absent readings are not evidence of calm$"),
     {"fr": "la passerelle signale {0} : l'absence de relevé n'est pas une preuve de calme",
      "ar": "البوابة تسجّل {0}: غياب القراءات ليس دليلاً على الهدوء"}),
]

FIXED = {
    "no demonstration-threshold event is visible in this window": {
        "fr": "aucun événement au seuil de démonstration n'est visible dans cette fenêtre",
        "ar": "لا يوجد حدث عند الحد التوضيحي في هذه النافذة"},
}


# When the answer itself breaks a rule, the refusal is given in the asked language too.
UNSAFE = {
    "en": "I will not give that answer as written: {reasons}. This path explains and recommends; a "
          "person decides and signs.",
    "fr": "Je ne donnerai pas cette réponse telle quelle : {reasons}. Cette voie explique et "
          "recommande ; une personne décide et signe.",
    "ar": "لن أقدّم هذه الإجابة كما هي: {reasons}. هذا المسار يشرح ويوصي، وشخص يعتمد ويوقّع.",
}


TITLES = {
    "combined machine-condition threshold event": {
        "fr": "événement combiné sur les seuils d'état de la machine",
        "ar": "حدث مركّب على حدود حالة الآلة"},
    "worker proximity to an operating machine": {
        "fr": "proximité d'un opérateur avec une machine en marche",
        "ar": "اقتراب عامل من آلة تعمل"},
    "ambient temperature above demo review threshold": {
        "fr": "température ambiante au-dessus du seuil de revue de démonstration",
        "ar": "حرارة المحيط فوق حد المراجعة التوضيحي"},
    "simulated edge gateway disconnected": {
        "fr": "passerelle périphérique simulée déconnectée",
        "ar": "بوابة الحوسبة الطرفية المحاكاة غير متصلة"},
}

SUMMARY = re.compile(r"^(.+): (.+), reported by ([A-Z0-9-]+)\.$")


def _summary_line(body: str, lang: str) -> str | None:
    match = SUMMARY.match(body)
    if not match:
        return None
    who, title, source = match.groups()
    shown = TITLES.get(title, {}).get(lang, title)
    if lang == "fr":
        return f"{who} : {shown}, relevé par {source}."
    return f"{who}: {shown}، بحسب {source}."


def _line(line: str, lang: str) -> str:
    prefix = ""
    body = line
    if line.startswith("- "):
        prefix, body = "- ", line[2:]
    translated = PHRASES.get(body, {}).get(lang) or FIXED.get(body, {}).get(lang)
    if translated:
        return prefix + translated
    summary = _summary_line(body, lang)
    if summary:
        return prefix + summary
    for pattern, forms in TEMPLATES:
        match = pattern.match(body)
        if match:
            return prefix + forms[lang].format(*match.groups())
    if body.startswith("I will not answer this from the current window"):
        return prefix + ABSTAIN[lang]
    return line


def localize_answer(result: dict, lang: str) -> dict:
    """Translate the reader-facing sentences of an answer, and nothing else."""
    if lang == "en" or not isinstance(result, dict):
        return result
    out = dict(result)
    answer = out.get("answer")
    if isinstance(answer, str):
        out["answer"] = "\n".join(_line(line, lang) for line in answer.split("\n"))
    abstention = out.get("abstention")
    if isinstance(abstention, dict):
        help_text = abstention.get("what_would_help")
        if isinstance(help_text, str):
            parts = [HELP.get(p.strip(), {}).get(lang, p.strip()) for p in help_text.split(";")]
            out["abstention"] = {**abstention, "what_would_help": "; ".join(parts)}
    return out


def draft_text(title: str, description: str, lang: str) -> dict:
    """The draft a supervisor reads, in their language, from the same table the answers use.

    The stored draft keeps its English text: it is the record, and approvals point at it. This is the
    display copy, so a title is translated by its sentence and keeps its entity id ("… — PRESS-01"),
    which is data and stays as it is. A sentence with no translation returns nothing, so the reader
    sees the English rather than a blank.
    """
    out = {}
    if lang == "en":
        return out
    head, separator, entity = (title or "").partition(" — ")
    phrase = PHRASES.get(head, {})
    if lang in phrase:
        out["title"] = phrase[lang] + (separator + entity if separator else "")
    described = PHRASES.get(description or "", {})
    if lang in described:
        out["description"] = described[lang]
    return out


def localize_analysis(analysis: dict, lang: str) -> dict:
    """Translate the prose an analysis shows a reader, and nothing else.

    The measurements, ids and rule keys are data and stay as they are; a sentence with no translation
    stays in English, so a gap is visible rather than silent.
    """
    if lang == "en" or not isinstance(analysis, dict):
        return analysis
    out = dict(analysis)
    for key in ("summary", "guardrail", "confidence_basis", "disclaimer"):
        value = out.get(key)
        if isinstance(value, str):
            out[key] = PHRASES.get(value, {}).get(lang, value)
    recommendations = out.get("recommendations")
    if isinstance(recommendations, list):
        out["recommendations"] = [PHRASES.get(item, {}).get(lang, item)
                                  for item in recommendations]
    return out
