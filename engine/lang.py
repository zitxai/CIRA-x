"""Which language a question is in, so the answer can be given in it.

Three languages to start: Arabic, English, French. The detection is deliberately simple and readable
rather than clever: Arabic by script share, French by words that only French uses, English otherwise.
It only ever decides which sentence to reply in, so a wrong guess costs a juror a sentence, not a
decision.
"""
from __future__ import annotations

import re

ARABIC = re.compile(r"[\u0600-\u06FF]")
WORD = re.compile(r"[a-zàâçéèêëîïôûùüÿœ']+")

# Words that are French and not English. Deliberately excludes words the two share, such as site,
# machine, maintenance and sensor, which would make every English question look French.
FRENCH_ONLY = {
    "le", "la", "les", "des", "une", "est", "et", "pour", "avec", "dans", "sur", "que", "qui",
    "quoi", "comment", "pourquoi", "arrêter", "arrêt", "équipe", "données", "usine", "ligne",
    "capteur", "capteurs", "danger", "travailleur", "atelier", "pompe", "vanne", "révision",
    "incident", "sécurité", "seuil", "vibration", "température", "usure", "ordre", "travail",
}

LANGUAGES = ("ar", "en", "fr")


def detect(text: str) -> str:
    """Return 'ar', 'fr' or 'en'."""
    raw = str(text or "")
    letters = [c for c in raw if c.isalpha()]
    if letters:
        arabic = len(ARABIC.findall(raw))
        if arabic / len(letters) > 0.3:
            return "ar"
    words = set(WORD.findall(raw.lower()))
    if len(words & FRENCH_ONLY) >= 1 and not words & {"the", "is", "what", "why", "how", "should"}:
        return "fr"
    return "en"
