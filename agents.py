"""Sen Biz : une équipe d'agents spécialisés qui partagent la même base de données."""
from datetime import date

import senbiz
from lexique_wolof import CONSIGNE


def reapprovisionner(produit: str, quantite: int) -> dict:
    """Ajoute au stock la quantité reçue d'un produit déjà enregistré."""
    quantite = int(quantite)
    if quantite <= 0:
        return {"erreur": "La quantité doit être positive"}
    conn = senbiz.db()
    p = senbiz._trouver_produit(conn, produit)
    if p is None:
        conn.close()
        return {"erreur": f"Produit '{produit}' introuvable"}
    conn.execute("UPDATE produits SET stock = stock + ? WHERE id=?", (quantite, p["id"]))
    conn.commit()
    conn.close()
    return {"produit": p["nom"], "nouveau_stock": p["stock"] + quantite}


AGENTS = {
    "dettes": {
        "role": "Tu es l'agent Dettes. Tu gères les dettes, les paiements et les rappels.",
        "outils": [senbiz.ajouter_dette, senbiz.enregistrer_paiement,
                   senbiz.lister_dettes, senbiz.preparer_rappel_dette],
    },
    "stock": {
        "role": "Tu es l'agent Stock. Tu gères les ruptures, les réapprovisionnements et les prix.",
        "outils": [senbiz.verifier_stock, reapprovisionner, senbiz.chercher_produit],
    },
    "ventes": {
        "role": "Tu es l'agent Ventes. Tu enregistres les ventes, fais le bilan et trouves les produits gagnants.",
        "outils": [senbiz.enregistrer_vente, senbiz.bilan_ventes,
                   senbiz.produits_gagnants, senbiz.chercher_produit],
    },
    "client": {
        "role": "Tu es l'agent Client. Tu donnes le prix et la disponibilité. Pour commander, "
                "le client remplit le formulaire de livraison sous la discussion.",
        "outils": senbiz.OUTILS_CLIENT,
    },
}


def prompt(nom):
    base = senbiz.PROMPT_BASE + (senbiz.PROMPT_CLIENT if nom == "client" else senbiz.PROMPT_COMMERCANT)
    return (f"{base}\n\n{AGENTS[nom]['role']}\n"
            "Si la demande concerne une autre tâche, dis en une phrase quel agent ouvrir "
            "(Dettes, Stock ou Ventes). Écris en texte simple, sans Markdown.\n"
            f"Date du jour : {date.today().isoformat()}.\n{CONSIGNE}")


def executer(nom, historique):
    messages = [{"role": "system", "content": prompt(nom)}] + historique
    return senbiz.repondre(messages, AGENTS[nom]["outils"])


def orienter(texte):
    """Orchestrateur : un LLM choisit l'agent du commerçant qui doit répondre."""
    from groq import Groq

    r = Groq().chat.completions.create(
        model=senbiz.MODEL,
        temperature=0,
        messages=[
            {"role": "system", "content": "Classe la demande d'un commerçant (français, anglais ou wolof). "
             "dettes = dettes, paiements, rappels. stock = ruptures, réapprovisionnement, prix. "
             "ventes = ventes, bilan, bénéfice, produits gagnants. Réponds par un seul mot : dettes, stock ou ventes.\n" + CONSIGNE},
            {"role": "user", "content": texte},
        ],
    )
    mot = (r.choices[0].message.content or "").lower()
    return next((n for n in ("dettes", "stock", "ventes") if n in mot), "ventes")
