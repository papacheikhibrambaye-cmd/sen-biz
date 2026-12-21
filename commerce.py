"""Sen Biz : stock, commandes et page boutique des clients."""
from datetime import date

from flask import Blueprint, jsonify, redirect, render_template_string, request

import senbiz

bp = Blueprint("commerce", __name__)


# ---------- Base de données
def init():
    senbiz.init_db()
    conn = senbiz.db()
    conn.execute(
        """CREATE TABLE IF NOT EXISTS commandes(
            id INTEGER PRIMARY KEY, client TEXT, telephone TEXT, produit_id INTEGER,
            quantite INTEGER, total INTEGER, statut TEXT DEFAULT 'nouvelle', date TEXT)"""
    )
    conn.commit()
    conn.close()


# ---------- Outils de l'agent
def proposer_produits() -> dict:
    """Liste les produits disponibles avec leur prix, pour faire des propositions au client."""
    conn = senbiz.db()
    rows = conn.execute("SELECT nom, prix_vente FROM produits WHERE stock > 0 ORDER BY nom")
    produits = [{"nom": r["nom"], "prix_fcfa": r["prix_vente"]} for r in rows]
    conn.close()
    return {"produits": produits}


def passer_commande(produit: str, quantite: int, client: str, telephone: str) -> dict:
    """Envoie la commande confirmée d'un client au commerçant. Il faut le nom et le téléphone du client."""
    quantite = int(quantite)
    if quantite <= 0 or not client.strip() or not telephone.strip():
        return {"erreur": "Il faut une quantité, un nom et un téléphone"}
    conn = senbiz.db()
    p = conn.execute("SELECT * FROM produits WHERE nom LIKE ?", (f"%{produit}%",)).fetchone()
    if p is None or p["stock"] < quantite:
        conn.close()
        return {"erreur": "Produit ou quantité non disponible"}
    total = quantite * p["prix_vente"]
    conn.execute(
        "INSERT INTO commandes(client,telephone,produit_id,quantite,total,date) VALUES(?,?,?,?,?,?)",
        (client.strip(), telephone.strip(), p["id"], quantite, total, date.today().isoformat()),
    )
    conn.commit()
    conn.close()
    return {"commande_envoyee": p["nom"], "quantite": quantite, "total_fcfa": total}


init()
for liste in (senbiz.OUTILS_CLIENT, senbiz.OUTILS_COMMERCANT):
    liste.extend([proposer_produits, passer_commande])
senbiz.PROMPT_CLIENT += """
Tu peux aussi prendre les commandes. Propose des produits avec proposer_produits.
Avant d'envoyer, demande le nom, le téléphone, le produit et la quantité, récapitule
avec le total et attends un "oui". Puis appelle passer_commande et dis au client que
le commerçant doit encore valider."""


# ---------- Pages
STYLE = """<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{font-family:system-ui,sans-serif;max-width:760px;margin:auto;padding:16px;background:#fff;color:#14231c}
h1,h2{color:#0b6b43}input,button{font:inherit;padding:10px;border:1px solid #9bb5a8;border-radius:6px}
button{background:#0b6b43;color:#fff;cursor:pointer}table{width:100%;border-collapse:collapse}
td,th{padding:8px;border-bottom:1px solid #dde7e2;text-align:left}form{display:flex;flex-wrap:wrap;gap:8px}
.scroll{overflow-x:auto}</style>"""

STOCK = STYLE + """<title>Stock et commandes</title>
<p><a href="/">Retour à l'agent</a></p>
<h1>Commandes des clients</h1><div class="scroll"><table>
{% for c in commandes %}<tr><td>{{c.client}}<br>{{c.telephone}}</td><td>{{c.quantite}} × {{c.nom}}<br>{{c.total}} FCFA</td>
<td>{% if c.statut == 'nouvelle' %}<form method="post" action="/commande/{{c.id}}">
<button name="action" value="valider">Valider</button><button name="action" value="annuler">Annuler</button></form>
{% else %}{{c.statut}}{% endif %}</td></tr>
{% else %}<tr><td>Aucune commande pour le moment.</td></tr>{% endfor %}</table></div>
<h2>Ajouter ou modifier un produit</h2>
<form method="post"><input name="nom" placeholder="Nom du produit" required>
<input name="prix_achat" type="number" min="0" placeholder="Prix d'achat" required>
<input name="prix_vente" type="number" min="0" placeholder="Prix de vente" required>
<input name="stock" type="number" min="0" placeholder="Stock" required>
<input name="seuil" type="number" min="0" placeholder="Seuil d'alerte" required>
<button>Enregistrer le produit</button></form>
<h2>Mon stock</h2><div class="scroll"><table><tr><th>Produit</th><th>Achat</th><th>Vente</th><th>Stock</th></tr>
{% for p in produits %}<tr><td>{{p.nom}}</td><td>{{p.prix_achat}}</td><td>{{p.prix_vente}}</td>
<td>{{p.stock}}{% if p.stock <= p.seuil %} (à racheter){% endif %}</td></tr>{% endfor %}</table></div>"""


@bp.route("/stock", methods=["GET", "POST"])
def stock():
    conn = senbiz.db()
    if request.method == "POST":
        f = request.form
        valeurs = [max(0, int(f[k])) for k in ("prix_achat", "prix_vente", "stock", "seuil")]
        conn.execute(
            """INSERT INTO produits(nom,prix_achat,prix_vente,stock,seuil) VALUES(?,?,?,?,?)
               ON CONFLICT(nom) DO UPDATE SET prix_achat=excluded.prix_achat,
               prix_vente=excluded.prix_vente, stock=excluded.stock, seuil=excluded.seuil""",
            [f["nom"].strip()] + valeurs,
        )
        conn.commit()
        conn.close()
        return redirect("/stock")
    produits = conn.execute("SELECT * FROM produits ORDER BY nom").fetchall()
    commandes = conn.execute(
        """SELECT c.*, p.nom FROM commandes c JOIN produits p ON p.id=c.produit_id
           ORDER BY c.id DESC LIMIT 50"""
    ).fetchall()
    conn.close()
    return render_template_string(STOCK, produits=produits, commandes=commandes)


@bp.route("/commande/<int:num>", methods=["POST"])
def traiter(num):
    conn = senbiz.db()
    c = conn.execute("SELECT * FROM commandes WHERE id=? AND statut='nouvelle'", (num,)).fetchone()
    if c and request.form.get("action") == "annuler":
        conn.execute("UPDATE commandes SET statut='annulée' WHERE id=?", (num,))
    elif c:
        ok = conn.execute(
            "UPDATE produits SET stock=stock-? WHERE id=? AND stock>=?",
            (c["quantite"], c["produit_id"], c["quantite"]),
        ).rowcount
        if ok:
            conn.execute(
                "INSERT INTO ventes(produit_id,quantite,prix_unitaire,date) VALUES(?,?,?,?)",
                (c["produit_id"], c["quantite"], c["total"] // c["quantite"], date.today().isoformat()),
            )
            conn.execute("UPDATE commandes SET statut='validée' WHERE id=?", (num,))
    conn.commit()
    conn.close()
    return redirect("/stock")


BOUTIQUE = STYLE + """<title>Boutique Sen Biz</title><h1>Boutique Sen Biz</h1>
<p>Salaam ! Demandez un prix ou passez votre commande.</p><div id="fil"></div><p id="props">
<button>Quels produits avez-vous ?</button> <button>Je veux commander</button>
<button>Combien coûte le riz ?</button></p>
<form id="f"><input id="t" placeholder="Votre message" style="flex:1" required><button>Envoyer</button></form>
<script>
const historique=[], fil=document.getElementById('fil'), champ=document.getElementById('t');
function bulle(qui,texte){const p=document.createElement('p');p.style.whiteSpace='pre-wrap';
p.textContent=qui+' : '+texte;fil.appendChild(p);p.scrollIntoView();}
let occupe=false;
async function envoyer(texte){if(occupe)return;occupe=true;bulle('Vous',texte);
historique.push({role:'user',content:texte});
try{const r=await fetch('/boutique/chat',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({messages:historique.slice(-10)})});const d=await r.json();
historique.push({role:'assistant',content:d.reponse});bulle('Sen Biz',d.reponse);}
catch(e){bulle('Sen Biz','Message non envoyé. Réessayez dans un instant.');}occupe=false;}
document.getElementById('f').onsubmit=e=>{e.preventDefault();envoyer(champ.value);champ.value='';};
document.querySelectorAll('#props button').forEach(b=>b.onclick=()=>envoyer(b.textContent));
</script>"""


@bp.route("/boutique")
def boutique():
    return render_template_string(BOUTIQUE)


@bp.route("/boutique/chat", methods=["POST"])
def boutique_chat():
    recus = (request.get_json(silent=True) or {}).get("messages", [])[-10:]
    messages = [{"role": "system", "content": senbiz.PROMPT_BASE + senbiz.PROMPT_CLIENT}]
    for m in recus:
        if m.get("role") in ("user", "assistant"):
            messages.append({"role": m["role"], "content": str(m.get("content", ""))[:500]})
    try:
        reponse = senbiz.repondre(messages, senbiz.OUTILS_CLIENT)
    except Exception as e:
        print("[Erreur]", e)
        reponse = "Le service est occupé. Réessayez dans une minute."
    return jsonify(reponse=reponse)