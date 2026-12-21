"""
Sen Biz - assistant IA des commerçants sénégalais (prototype hackathon)
Version OLLAMA : modèle local, gratuit, SANS clé API.

Mise en route :
    1. Installer Ollama : https://ollama.com/download
    2. Télécharger un modèle :   ollama pull llama3.2:3b
    3. pip install ollama python-dotenv
    4. python senbiz.py

Pour changer de modèle (sans toucher au code), crée un fichier .env avec :
    OLLAMA_MODEL=qwen2.5:7b
"""
import json
import os
import random
import sqlite3
from datetime import date, timedelta

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")
DB = "senbiz.db"

# ---------------------------------------------------------------- PROMPT
PROMPT_BASE = """Tu es Sen Biz, l'assistant IA des commerçants sénégalais.
Tu aides à : suivre les dettes des clients, faire le bilan des ventes,
alerter sur les ruptures de stock, identifier les produits gagnants,
et répondre aux clients.

Règles :
- Réponds dans la langue de l'interlocuteur : français, anglais ou wolof.
- Ton simple, chaleureux, respectueux. Phrases courtes.
- Montants toujours en FCFA.
- Pour toute donnée chiffrée (dette, stock, ventes), utilise
  TOUJOURS les outils. N'invente jamais un chiffre.
- Pour les rappels de dette : reste poli et jamais menaçant.
- Si tu n'es pas sûr d'une phrase en wolof, dis-le et propose
  une formulation simple plutôt que d'inventer."""

PROMPT_COMMERCANT = """

Tu parles avec le COMMERÇANT (le propriétaire). Tu peux lui donner les dettes,
les ventes, les marges et le stock.
- Avant d'ajouter une dette, un paiement ou une vente, reformule et
  demande confirmation, sauf si le commerçant a déjà été très clair.
- Réponses courtes (WhatsApp) : le chiffre clé en premier, pas de tableaux.
- Si le stock passe sous le seuil après une vente, préviens-le.
- Dès qu'une question parle de dettes, de ventes, de stock ou de produits,
  appelle l'outil correspondant avant de répondre.
- Pour un rappel de dette, appelle preparer_rappel_dette puis recopie le
  message prêt à envoyer tel quel, sans le modifier ni le traduire."""

PROMPT_CLIENT = """

Tu parles avec un CLIENT de la boutique. Tu peux seulement donner le prix et
la disponibilité des produits. Tu ne révèles JAMAIS les dettes, les ventes,
les marges, le prix d'achat ni les données d'autres clients.
Si on te demande une de ces informations (dette, vente, marge, autre client),
réponds poliment, dans la langue du client : "Je ne peux pas donner cette
information. Merci de voir directement le commerçant." Ne dis jamais que
l'information est introuvable.
Pour un prix ou une disponibilité, appelle l'outil chercher_produit."""


# ---------------------------------------------------------------- BASE
def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS produits(
            id INTEGER PRIMARY KEY, nom TEXT UNIQUE,
            prix_achat INTEGER, prix_vente INTEGER,
            stock INTEGER, seuil INTEGER);
        CREATE TABLE IF NOT EXISTS clients(
            id INTEGER PRIMARY KEY, nom TEXT UNIQUE, telephone TEXT);
        CREATE TABLE IF NOT EXISTS dettes(
            id INTEGER PRIMARY KEY, client_id INTEGER,
            montant INTEGER, date TEXT, note TEXT);   -- montant < 0 = paiement
        CREATE TABLE IF NOT EXISTS ventes(
            id INTEGER PRIMARY KEY, produit_id INTEGER,
            quantite INTEGER, prix_unitaire INTEGER, date TEXT);
        """
    )
    if conn.execute("SELECT COUNT(*) FROM produits").fetchone()[0] == 0:
        seed(conn)
    conn.commit()
    conn.close()


def seed(conn):
    """Données fictives pour la démo."""
    produits = [
        ("Sucre 1kg", 650, 750, 40, 10),
        ("Riz brisé sac 50kg", 17000, 19000, 12, 5),
        ("Huile 1L", 1100, 1300, 8, 10),
        ("Lait en poudre 400g", 1800, 2200, 15, 6),
        ("Savon", 200, 300, 60, 20),
        ("Thé Lipton", 900, 1100, 3, 8),
    ]
    conn.executemany(
        "INSERT INTO produits(nom,prix_achat,prix_vente,stock,seuil) VALUES(?,?,?,?,?)",
        produits,
    )
    for nom, tel in [("Moussa", "770000001"), ("Awa", "770000002"), ("Ibrahima", "770000003")]:
        conn.execute("INSERT INTO clients(nom,telephone) VALUES(?,?)", (nom, tel))
    today = date.today()
    for cid, montant, jours, note in [(1, 15000, 12, "riz et huile"), (2, 4500, 3, "lait"), (3, 8000, 20, "sucre")]:
        conn.execute(
            "INSERT INTO dettes(client_id,montant,date,note) VALUES(?,?,?,?)",
            (cid, montant, (today - timedelta(days=jours)).isoformat(), note),
        )
    random.seed(7)
    for jours in range(30):
        d = (today - timedelta(days=jours)).isoformat()
        for pid in range(1, 7):
            if random.random() < 0.6:
                p = conn.execute("SELECT prix_vente FROM produits WHERE id=?", (pid,)).fetchone()
                conn.execute(
                    "INSERT INTO ventes(produit_id,quantite,prix_unitaire,date) VALUES(?,?,?,?)",
                    (pid, random.randint(1, 5), p["prix_vente"], d),
                )


# ---------------------------------------------------------------- OUTILS
# Le modèle lit le nom, les types et la description (docstring) de chaque
# fonction pour savoir quand l'utiliser. Ne les supprime pas.
def _trouver_client(conn, nom, creer=False):
    row = conn.execute("SELECT * FROM clients WHERE nom LIKE ?", (f"%{nom}%",)).fetchone()
    if row is None and creer:
        cur = conn.execute("INSERT INTO clients(nom) VALUES(?)", (nom.strip().title(),))
        row = conn.execute("SELECT * FROM clients WHERE id=?", (cur.lastrowid,)).fetchone()
    return row


def _trouver_produit(conn, nom):
    return conn.execute("SELECT * FROM produits WHERE nom LIKE ?", (f"%{nom}%",)).fetchone()


def ajouter_dette(client: str, montant: int, note: str = "") -> dict:
    """Ajoute une dette à un client (crée le client s'il n'existe pas). Montant en FCFA."""
    conn = db()
    c = _trouver_client(conn, client, creer=True)
    conn.execute(
        "INSERT INTO dettes(client_id,montant,date,note) VALUES(?,?,?,?)",
        (c["id"], abs(int(montant)), date.today().isoformat(), note),
    )
    conn.commit()
    solde = conn.execute("SELECT SUM(montant) FROM dettes WHERE client_id=?", (c["id"],)).fetchone()[0]
    conn.close()
    return {"client": c["nom"], "nouveau_solde_fcfa": solde}


def enregistrer_paiement(client: str, montant: int) -> dict:
    """Enregistre un paiement d'un client qui réduit sa dette. Montant en FCFA."""
    conn = db()
    c = _trouver_client(conn, client)
    if c is None:
        conn.close()
        return {"erreur": f"Client '{client}' introuvable"}
    conn.execute(
        "INSERT INTO dettes(client_id,montant,date,note) VALUES(?,?,?,?)",
        (c["id"], -abs(int(montant)), date.today().isoformat(), "paiement"),
    )
    conn.commit()
    solde = conn.execute("SELECT SUM(montant) FROM dettes WHERE client_id=?", (c["id"],)).fetchone()[0]
    conn.close()
    return {"client": c["nom"], "nouveau_solde_fcfa": solde}


FILTRES_VIDES = {
    "tout", "tous", "tout le monde", "tous les clients", "all", "everyone",
    "total", "*", "none", "null", "aucun", "n/a", "client", "clients",
}


def lister_dettes(client: str = "") -> dict:
    """Liste les clients qui doivent de l'argent, avec le total. Filtre optionnel par nom de client."""
    if client.strip().lower() in FILTRES_VIDES:
        client = ""  # le modèle a mis un mot générique : on liste tout le monde
    conn = db()
    sql = """SELECT c.nom, c.telephone, SUM(d.montant) AS solde, MIN(d.date) AS plus_ancienne
             FROM clients c JOIN dettes d ON d.client_id=c.id"""
    params = ()
    if client:
        sql += " WHERE c.nom LIKE ?"
        params = (f"%{client}%",)
    sql += " GROUP BY c.id HAVING solde > 0 ORDER BY solde DESC"
    rows = [dict(r) for r in conn.execute(sql, params)]
    conn.close()
    return {"dettes": rows, "total_fcfa": sum(r["solde"] for r in rows)}


# Modèles de messages de rappel : écrits à l'avance pour rester polis et fiables.
# ATTENTION : fais relire le modèle wolof par un locuteur natif avant la démo.
MODELES_RAPPEL = {
    "français": (
        "Bonjour {nom}, j'espère que vous allez bien. Petit rappel amical : "
        "vous avez une dette de {montant} FCFA à la boutique. Pourriez-vous "
        "passer la régler quand c'est possible ? Merci beaucoup !"
    ),
    "anglais": (
        "Hello {nom}, I hope you are well. A friendly reminder: you have an "
        "outstanding balance of {montant} FCFA at the shop. Could you please "
        "settle it when you can? Thank you very much!"
    ),
    "wolof": (
        "Salaam {nom}, naka nga def ? Dama lay fàttali ne yaa ma war "
        "{montant} FCFA. Boo ko amee, jox ma ko. Jërëjëf !"
    ),
}
ALIAS_LANGUES = {
    "francais": "français", "french": "français", "fr": "français",
    "english": "anglais", "en": "anglais",
}


def preparer_rappel_dette(client: str, langue: str = "français") -> dict:
    """Prépare un message de rappel de dette poli, prêt à envoyer, pour un client. La langue est 'français', 'anglais' ou 'wolof'."""
    langue = ALIAS_LANGUES.get(langue.lower().strip(), langue.lower().strip())
    if langue not in MODELES_RAPPEL:
        langue = "français"
    conn = db()
    row = conn.execute(
        """SELECT c.nom, SUM(d.montant) AS solde FROM clients c
           JOIN dettes d ON d.client_id=c.id WHERE c.nom LIKE ? GROUP BY c.id""",
        (f"%{client}%",),
    ).fetchone()
    conn.close()
    if row is None:
        return {"erreur": f"Client '{client}' introuvable"}
    if row["solde"] <= 0:
        return {"client": row["nom"], "message_pret": "Ce client ne doit rien."}
    montant = f"{row['solde']:,}".replace(",", " ")
    return {
        "client": row["nom"],
        "dette_fcfa": row["solde"],
        "langue": langue,
        "message_pret": MODELES_RAPPEL[langue].format(nom=row["nom"], montant=montant),
    }


def enregistrer_vente(produit: str, quantite: int) -> dict:
    """Enregistre une vente d'un produit et met à jour le stock. Prévient si le stock passe sous le seuil."""
    quantite = int(quantite)
    conn = db()
    p = _trouver_produit(conn, produit)
    if p is None:
        conn.close()
        return {"erreur": f"Produit '{produit}' introuvable"}
    if p["stock"] < quantite:
        conn.close()
        return {"erreur": f"Stock insuffisant : il reste {p['stock']}"}
    conn.execute(
        "INSERT INTO ventes(produit_id,quantite,prix_unitaire,date) VALUES(?,?,?,?)",
        (p["id"], quantite, p["prix_vente"], date.today().isoformat()),
    )
    conn.execute("UPDATE produits SET stock = stock - ? WHERE id=?", (quantite, p["id"]))
    conn.commit()
    reste = p["stock"] - quantite
    conn.close()
    return {
        "produit": p["nom"],
        "total_fcfa": quantite * p["prix_vente"],
        "stock_restant": reste,
        "alerte_rupture": reste <= p["seuil"],
    }


def bilan_ventes(periode: str = "jour") -> dict:
    """Bilan des ventes : chiffre d'affaires, bénéfice et produit star. La période est 'jour', 'semaine' ou 'mois'."""
    jours = {"jour": 1, "semaine": 7, "mois": 30}.get(periode, 1)
    debut = (date.today() - timedelta(days=jours - 1)).isoformat()
    conn = db()
    tot = conn.execute(
        """SELECT COALESCE(SUM(v.quantite*v.prix_unitaire),0) AS ca,
                  COALESCE(SUM(v.quantite*(v.prix_unitaire-p.prix_achat)),0) AS benefice,
                  COALESCE(SUM(v.quantite),0) AS articles
           FROM ventes v JOIN produits p ON p.id=v.produit_id WHERE v.date >= ?""",
        (debut,),
    ).fetchone()
    top = conn.execute(
        """SELECT p.nom, SUM(v.quantite) AS quantite FROM ventes v
           JOIN produits p ON p.id=v.produit_id WHERE v.date >= ?
           GROUP BY p.id ORDER BY quantite DESC LIMIT 1""",
        (debut,),
    ).fetchone()
    conn.close()
    return {
        "periode": periode,
        "chiffre_affaires_fcfa": tot["ca"],
        "benefice_fcfa": tot["benefice"],
        "articles_vendus": tot["articles"],
        "produit_star": dict(top) if top else None,
    }


def verifier_stock() -> dict:
    """Liste les produits dont le stock est sous le seuil d'alerte, donc à racheter."""
    conn = db()
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT nom, stock, seuil FROM produits WHERE stock <= seuil ORDER BY stock"
        )
    ]
    conn.close()
    return {"produits_a_racheter": rows}


def produits_gagnants(jours: int = 30, top: int = 5) -> dict:
    """Classe les produits qui rapportent le plus de bénéfice sur les derniers jours."""
    jours, top = int(jours), int(top)
    debut = (date.today() - timedelta(days=jours - 1)).isoformat()
    conn = db()
    rows = [
        dict(r)
        for r in conn.execute(
            """SELECT p.nom, SUM(v.quantite) AS quantite_vendue,
                      SUM(v.quantite*v.prix_unitaire) AS ca_fcfa,
                      SUM(v.quantite*(v.prix_unitaire-p.prix_achat)) AS benefice_fcfa,
                      p.stock AS stock_actuel
               FROM ventes v JOIN produits p ON p.id=v.produit_id
               WHERE v.date >= ? GROUP BY p.id ORDER BY benefice_fcfa DESC LIMIT ?""",
            (debut, top),
        )
    ]
    conn.close()
    return {"jours": jours, "classement_par_benefice": rows}


def chercher_produit(nom: str) -> dict:
    """Donne le prix (FCFA) et la disponibilité d'un produit de la boutique."""
    conn = db()
    rows = [
        {"nom": r["nom"], "prix_fcfa": r["prix_vente"], "disponible": r["stock"] > 0}
        for r in conn.execute("SELECT * FROM produits WHERE nom LIKE ?", (f"%{nom}%",))
    ]
    conn.close()
    return {"resultats": rows}


# Outils selon le mode : le client ne voit QUE chercher_produit.
OUTILS_COMMERCANT = [
    ajouter_dette, enregistrer_paiement, lister_dettes, preparer_rappel_dette,
    enregistrer_vente, bilan_ventes, verifier_stock, produits_gagnants, chercher_produit,
]
OUTILS_CLIENT = [chercher_produit]


def afficher_alertes_stock():
    """Affiche automatiquement les produits à racheter au lancement (mode commerçant)."""
    produits = verifier_stock()["produits_a_racheter"]
    if not produits:
        print("[OK] Stock : aucun produit sous le seuil d'alerte.\n")
        return
    print("[ALERTE STOCK] Produits à racheter :")
    for p in produits:
        etat = "RUPTURE" if p["stock"] == 0 else f"{p['stock']} restant(s)"
        print(f"   - {p['nom']} : {etat} (seuil : {p['seuil']})")
    print()


# ---------------------------------------------------------------- AGENT
def schema_outil(f):
    """Décrit une fonction Python au format attendu par Groq."""
    import inspect

    proprietes, requis = {}, []
    for nom, p in inspect.signature(f).parameters.items():
        proprietes[nom] = {"type": "integer" if p.annotation is int else "string"}
        if p.default is p.empty:
            requis.append(nom)
    return {
        "type": "function",
        "function": {
            "name": f.__name__,
            "description": f.__doc__,
            "parameters": {"type": "object", "properties": proprietes, "required": requis},
        },
    }


def repondre(messages, outils):
    """Boucle d'agent : le modèle répond, appelle des outils si besoin, puis conclut."""
    from groq import Groq

    client = Groq()  # lit GROQ_API_KEY dans l'environnement
    autorises = {f.__name__: f for f in outils}
    for _ in range(6):
        r = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            tools=[schema_outil(f) for f in outils],
            temperature=0.3,
        )
        msg = r.choices[0].message
        reponse = {"role": "assistant", "content": msg.content or ""}
        if msg.tool_calls:
            reponse["tool_calls"] = [a.model_dump() for a in msg.tool_calls]
        messages.append(reponse)
        if not msg.tool_calls:
            return msg.content or ""
        for appel in msg.tool_calls:
            nom = appel.function.name
            try:
                arguments = json.loads(appel.function.arguments or "{}")
                if nom in autorises:
                    sortie = autorises[nom](**arguments)
                else:
                    sortie = {"erreur": "Outil non autorisé dans ce mode"}
            except Exception as e:
                sortie = {"erreur": str(e)}
            print("[outil]", nom, "->", str(sortie)[:200])
            messages.append({
                "role": "tool",
                "tool_call_id": appel.id,
                "content": json.dumps(sortie, ensure_ascii=False),
            })
    return "Désolé, je n'ai pas réussi à répondre. Peux-tu reformuler ?"



def main():
    init_db()
    print("=== Sen Biz (modèle local :", MODEL, ") ===")
    mode = ""
    while mode not in ("commercant", "client"):
        mode = input("Mode (commercant / client) : ").strip().lower()
    commercant = mode == "commercant"
    if commercant:
        afficher_alertes_stock()
    outils = OUTILS_COMMERCANT if commercant else OUTILS_CLIENT
    systeme = PROMPT_BASE + (PROMPT_COMMERCANT if commercant else PROMPT_CLIENT)
    messages = [{"role": "system", "content": systeme}]
    print("Écris ton message (Ctrl+C pour quitter)\n")
    while True:
        try:
            texte = input("Toi : ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nJërëjëf ! À bientôt.")
            break
        if not texte:
            continue
        messages.append({"role": "user", "content": texte})
        try:
            print("Sen Biz :", repondre(messages, outils), "\n")
        except Exception as e:
            print(f"[Erreur] {e}")
            print("Vérifie que l'application Ollama est lancée et que le modèle est téléchargé")
            print(f"(commande : ollama pull {MODEL}).\n")
            messages.pop()  # retire le message qui a échoué


if __name__ == "__main__":
    main()
