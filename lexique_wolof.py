# Dictionnaire wolof de Sen Biz. À faire relire par un locuteur natif.
# Pour ajouter un mot : "mot wolof": "sens en français",
LEXIQUE = {
    "nanga def": "comment vas-tu", "jërëjëf": "merci", "waaw": "oui", "déedéet": "non",
    "ñaata": "combien", "njëg": "prix", "jaay": "vendre", "jënd": "acheter",
    "bor": "dette", "fey": "payer", "xaalis": "argent", "jox": "donner",
    "bëgg": "vouloir", "am na": "il y en a", "amul": "il n'y en a pas", "jeex": "être épuisé",
    "tey": "aujourd'hui", "démb": "hier", "ayu-bis": "semaine", "weer": "mois",
    "suukar": "sucre", "ceeb": "riz", "diw": "huile", "meew": "lait",
    "saabu": "savon", "attaya": "thé",
    "benn": "1", "ñaar": "2", "ñett": "3", "ñent": "4", "juróom": "5",
    "fukk": "10", "téeméer": "100", "junni": "1000",
}

CONSIGNE = (
    "Lexique wolof (wolof = français) : "
    + "; ".join(f"{w} = {f}" for w, f in LEXIQUE.items())
    + ".\nPour chercher un produit dans les outils, utilise son nom en français."
    "\nAttention : en wolof, les montants sont souvent comptés en dërëm (1 dërëm = 5 FCFA), "
    "par exemple « téeméer » peut vouloir dire 500 FCFA. Avant d'enregistrer un montant dit "
    "en wolof, demande de confirmer la somme en FCFA."
)
