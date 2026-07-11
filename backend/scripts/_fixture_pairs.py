"""Shared EN -> FR translation pairs for the S3 ingest fixture generators.

50 short, obviously-paired everyday phrases. Used by both
``generate_xliff_fixture.py`` and ``generate_xlsx_fixture.py`` so the
two files contain the same content in different formats.
"""

from __future__ import annotations

from typing import List, Tuple


PAIRS: List[Tuple[str, str]] = [
    ("Hello world",                                 "Bonjour le monde"),
    ("Good morning",                                "Bonjour"),
    ("Good evening",                                "Bonsoir"),
    ("Thank you",                                   "Merci"),
    ("Please",                                      "S'il vous plaît"),
    ("Yes",                                         "Oui"),
    ("No",                                          "Non"),
    ("Excuse me",                                   "Excusez-moi"),
    ("How are you?",                                "Comment allez-vous ?"),
    ("I am fine",                                   "Je vais bien"),
    ("What is your name?",                          "Comment vous appelez-vous ?"),
    ("My name is John",                             "Je m'appelle John"),
    ("Nice to meet you",                            "Enchanté de faire votre connaissance"),
    ("See you later",                               "À plus tard"),
    ("See you tomorrow",                            "À demain"),
    ("Goodbye",                                     "Au revoir"),
    ("Where are you from?",                         "D'où venez-vous ?"),
    ("I am from France",                            "Je viens de France"),
    ("Do you speak English?",                       "Parlez-vous anglais ?"),
    ("I do not understand",                         "Je ne comprends pas"),
    ("Can you repeat that?",                        "Pouvez-vous répéter ?"),
    ("Speak more slowly please",                    "Parlez plus lentement s'il vous plaît"),
    ("How much does this cost?",                    "Combien ça coûte ?"),
    ("Where is the bathroom?",                      "Où sont les toilettes ?"),
    ("I am hungry",                                 "J'ai faim"),
    ("I am thirsty",                                "J'ai soif"),
    ("I am tired",                                  "Je suis fatigué"),
    ("The weather is nice today",                   "Il fait beau aujourd'hui"),
    ("It is raining",                               "Il pleut"),
    ("It is cold",                                  "Il fait froid"),
    ("It is hot",                                   "Il fait chaud"),
    ("The book is on the table",                    "Le livre est sur la table"),
    ("The cat is sleeping",                         "Le chat dort"),
    ("The dog is barking",                          "Le chien aboie"),
    ("I love you",                                  "Je t'aime"),
    ("I miss you",                                  "Tu me manques"),
    ("Happy birthday",                              "Joyeux anniversaire"),
    ("Merry Christmas",                             "Joyeux Noël"),
    ("Happy New Year",                              "Bonne année"),
    ("Welcome",                                     "Bienvenue"),
    ("Congratulations",                             "Félicitations"),
    ("Good luck",                                   "Bonne chance"),
    ("Be careful",                                  "Faites attention"),
    ("The meeting is at three o'clock",             "La réunion est à trois heures"),
    ("I will be there soon",                        "J'arrive bientôt"),
    ("Please wait a moment",                        "Veuillez patienter un instant"),
    ("I need help",                                 "J'ai besoin d'aide"),
    ("Where can I find a taxi?",                    "Où puis-je trouver un taxi ?"),
    ("The train leaves at five",                    "Le train part à cinq heures"),
    ("The flight is delayed",                       "Le vol est retardé"),
]


assert len(PAIRS) == 50, f"Expected 50 pairs, got {len(PAIRS)}"
