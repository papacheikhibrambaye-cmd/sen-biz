"""
Sen Biz - interface web (chat + tableau de bord du commerçant)

Lancer (dans le dossier qui contient senbiz.py) :
    pip install flask
    python app.py
Puis ouvrir dans le navigateur : http://127.0.0.1:5000
(Ollama doit tourner et le modèle doit être téléchargé.)
"""
import threading

from flask import Flask, jsonify, render_template_string, request

import senbiz
import commerce

app = Flask(__name__)
app.register_blueprint(commerce.bp)
import os


@app.before_request
def verifier_mot_de_passe():
    if request.path.startswith("/boutique"):
        return
    attendu = os.environ.get("MOT_DE_PASSE")
    auth = request.authorization
    if attendu and (auth is None or auth.password != attendu):
        return "Mot de passe requis", 401, {"WWW-Authenticate": 'Basic realm="Sen Biz"'}
VERROU = threading.Lock()  # une seule question à la fois pour le modèle local
senbiz.init_db()


def nouvelle_conversation(mode):
    commercant = mode == "commercant"
    systeme = senbiz.PROMPT_BASE + (
        senbiz.PROMPT_COMMERCANT if commercant else senbiz.PROMPT_CLIENT
    )
    return [{"role": "system", "content": systeme}]


HISTORIQUES = {m: nouvelle_conversation(m) for m in ("commercant", "client")}


def outils(mode):
    return senbiz.OUTILS_COMMERCANT if mode == "commercant" else senbiz.OUTILS_CLIENT


@app.get("/")
def accueil():
    return render_template_string(PAGE)


@app.post("/api/chat")
def chat():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode")
    texte = (data.get("message") or "").strip()
    if mode not in HISTORIQUES or not texte:
        return jsonify({"erreur": "Message vide ou mode inconnu"}), 400
    with VERROU:
        historique = HISTORIQUES[mode]
        taille = len(historique)
        historique.append({"role": "user", "content": texte})
        try:
            reponse = senbiz.repondre(historique, outils(mode))
        except Exception as e:
            del historique[taille:]  # annule les messages de ce tour
            return jsonify({
                "erreur": f"{e} — Vérifie qu'Ollama est lancé et que le modèle est téléchargé."
            }), 500
    return jsonify({"reponse": reponse})


@app.post("/api/reset")
def reset():
    data = request.get_json(silent=True) or {}
    mode = data.get("mode")
    if mode not in HISTORIQUES:
        return jsonify({"erreur": "Mode inconnu"}), 400
    with VERROU:
        HISTORIQUES[mode] = nouvelle_conversation(mode)
    return jsonify({"ok": True})


@app.get("/api/donnees")
def donnees():
    """Données du tableau de bord (vue du commerçant, prototype local)."""
    conn = senbiz.db()
    stock = [
        dict(r)
        for r in conn.execute(
            "SELECT nom, stock, seuil, prix_vente FROM produits ORDER BY nom"
        )
    ]
    conn.close()
    return jsonify({
        "dettes": senbiz.lister_dettes(),
        "stock": stock,
        "bilan": senbiz.bilan_ventes("semaine"),
        "gagnants": senbiz.produits_gagnants(30, 3),
    })


PAGE = """<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sen Biz</title>
<style>
:root{--bg:#F6F1E7;--fg:#10231E;--card:#FFFFFF;--line:#D8CFBD;--accent:#2FA37A;--warn:#C0392B;--gold:#B8731A;--bot:#E9E2D0}
@media (prefers-color-scheme: dark){:root{--bg:#0C1B17;--fg:#F6F1E7;--card:#1B3A32;--line:#2D5247;--bot:#244A3F;--gold:#E8A93B}}
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,"Segoe UI",Arial,sans-serif;background:var(--bg);color:var(--fg)}
header{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;padding:12px 20px;background:#10231E;color:#F6F1E7}
header h1{margin:0;font-size:22px}
.modes button{border:1px solid #F6F1E7;background:transparent;color:#F6F1E7;padding:8px 14px;border-radius:999px;cursor:pointer;font-size:14px}
.modes button.actif{background:#E8A93B;border-color:#E8A93B;color:#10231E;font-weight:600}
.wrap{display:grid;grid-template-columns:minmax(300px,1fr) minmax(300px,1fr);gap:16px;padding:16px;height:calc(100vh - 62px)}
.wrap.solo{grid-template-columns:minmax(300px,640px);justify-content:center}
.panneau{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px;min-height:0;display:flex;flex-direction:column}
.panneau[hidden]{display:none}
#chat{flex:1;overflow:auto;display:flex;flex-direction:column;gap:10px;padding:4px}
.msg{max-width:85%;padding:10px 14px;border-radius:14px;line-height:1.4;white-space:pre-wrap}
.msg.moi{align-self:flex-end;background:var(--accent);color:#fff}
.msg.bot{align-self:flex-start;background:var(--bot)}
.msg.attente{opacity:.6;font-style:italic}
.msg.erreur{background:#F8D7D3;color:#7A1F16}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:10px 0}
.chips button{border:1px solid var(--line);background:transparent;color:var(--fg);padding:6px 12px;border-radius:999px;cursor:pointer;font-size:13px}
.saisie{display:flex;gap:8px}
.saisie input{flex:1;padding:12px;border-radius:12px;border:1px solid var(--line);background:var(--bg);color:var(--fg);font-size:15px}
.saisie button{padding:12px 18px;border:0;border-radius:12px;background:var(--accent);color:#fff;font-size:15px;cursor:pointer}
.saisie button:disabled{opacity:.5;cursor:default}
#tableau{overflow:auto;gap:14px}
#tableau h2{margin:0 0 6px;font-size:16px}
.kpi{display:flex;gap:10px;flex-wrap:wrap}
.kpi div{flex:1;min-width:110px;background:var(--bg);border-radius:10px;padding:10px}
.kpi b{display:block;font-size:18px}
table{width:100%;border-collapse:collapse;font-size:14px}
th{text-align:left;padding:6px 8px;border-bottom:2px solid var(--line)}
td{padding:6px 8px;border-bottom:1px solid var(--line)}
tr.alerte td{color:var(--warn);font-weight:600}
.petit{font-size:12px;opacity:.7}
@media (max-width:800px){.wrap{grid-template-columns:1fr;height:auto}#chat{min-height:320px}}
/* Sen Biz : arrière-plan uniquement. La messagerie n'est pas modifiée.
   Motif inspiré des pagnes, avec une lumière chaude de boutique le soir. */

html {
  min-height: 100%;
}

body {
  min-height: 100vh;
  background-color: #0c1b17 !important;
  background-image:
    /* lueur ocre en haut à droite (couleur du bouton Client) */
    radial-gradient(ellipse 60% 55% at 90% 8%, rgba(232, 169, 58, 0.22), transparent 70%),
    /* lueur verte en bas à gauche (couleur des messages) */
    radial-gradient(ellipse 55% 60% at 5% 95%, rgba(47, 164, 122, 0.24), transparent 70%),
    /* motif tissé, très discret */
    url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='80' height='80' fill='none'%3E%3Cpath d='M40 4 76 40 40 76 4 40Z' stroke='%232fa47a' stroke-opacity='.16' stroke-width='1.5'/%3E%3Cpath d='M40 22 58 40 40 58 22 40Z' stroke='%23e8a93a' stroke-opacity='.14' stroke-width='1.5'/%3E%3Ccircle cx='40' cy='40' r='3' fill='%23e8a93a' fill-opacity='.22'/%3E%3Ccircle cx='0' cy='0' r='3' fill='%232fa47a' fill-opacity='.25'/%3E%3Ccircle cx='80' cy='0' r='3' fill='%232fa47a' fill-opacity='.25'/%3E%3Ccircle cx='0' cy='80' r='3' fill='%232fa47a' fill-opacity='.25'/%3E%3Ccircle cx='80' cy='80' r='3' fill='%232fa47a' fill-opacity='.25'/%3E%3C/svg%3E") !important;
  background-attachment: fixed !important;
  background-repeat: no-repeat, no-repeat, repeat !important;
}
</style>
</head>
<body>
<header>
  <h1>Sen Biz</h1>
  <div class="modes">
    <button id="btn-commercant" class="actif" onclick="changerMode('commercant')">Commerçant</button>
    <button id="btn-client" onclick="changerMode('client')">Client</button>
  </div>
</header>
<div class="wrap" id="wrap">
  <section class="panneau">
    <div id="chat"></div>
    <div class="chips" id="chips"></div>
    <div class="saisie">
      <input id="texte" placeholder="Écris ton message…" autocomplete="off">
      <button id="envoi" onclick="envoyer()">Envoyer</button>
    </div>
  </section>
  <section class="panneau" id="tableau">
    <div><h2>Dettes des clients</h2><div id="dettes"></div></div>
    <div><h2>Stock</h2><div id="stock"></div></div>
    <div><h2>Bilan de la semaine</h2><div id="bilan"></div></div>
    <div><h2>Produits gagnants (30 jours)</h2><div id="gagnants"></div></div>
    <p class="petit">Tableau de bord réservé au commerçant (prototype local).</p>
  </section>
</div>
<script>
const $ = id => document.getElementById(id);
let mode = "commercant";
let occupe = false;
const SUGGESTIONS = {
  commercant: ["Combien on me doit en tout ?", "Bilan de la semaine", "Quels produits je dois racheter ?", "Rappel pour Moussa en wolof", "Quels sont mes produits gagnants ?"],
  client: ["Salaam, sucre bi ñaata la ?", "Do you have rice ?", "Combien coûte l’huile ?"]
};
const fcfa = n => Number(n).toLocaleString("fr-FR") + " FCFA";

function bulle(role, texte){
  const d = document.createElement("div");
  d.className = "msg " + role;
  d.textContent = texte;
  $("chat").appendChild(d);
  $("chat").scrollTop = $("chat").scrollHeight;
  return d;
}
function tableau(entetes, lignes, alertes){
  const t = document.createElement("table");
  const h = t.insertRow();
  entetes.forEach(e => { const th = document.createElement("th"); th.textContent = e; h.appendChild(th); });
  lignes.forEach((l, i) => {
    const r = t.insertRow();
    if (alertes && alertes[i]) r.className = "alerte";
    l.forEach(c => { r.insertCell().textContent = c; });
  });
  return t;
}
function kpi(paires){
  const k = document.createElement("div");
  k.className = "kpi";
  paires.forEach(([nom, val]) => {
    const d = document.createElement("div");
    d.textContent = nom;
    const b = document.createElement("b");
    b.textContent = val;
    d.appendChild(b);
    k.appendChild(d);
  });
  return k;
}
function remplir(id, el){ $(id).replaceChildren(el); }

async function charger(){
  if (mode !== "commercant") return;
  try {
    const d = await (await fetch("/api/donnees")).json();
    const dettes = d.dettes.dettes;
    const bloc = document.createElement("div");
    bloc.appendChild(kpi([["Total dû", fcfa(d.dettes.total_fcfa)]]));
    if (dettes.length) bloc.appendChild(tableau(["Client", "Dette"], dettes.map(x => [x.nom, fcfa(x.solde)])));
    remplir("dettes", bloc);
    remplir("stock", tableau(["Produit", "Stock", "Seuil"], d.stock.map(p => [p.nom, p.stock, p.seuil]), d.stock.map(p => p.stock <= p.seuil)));
    const b = d.bilan;
    remplir("bilan", kpi([["Chiffre d’affaires", fcfa(b.chiffre_affaires_fcfa)], ["Bénéfice", fcfa(b.benefice_fcfa)], ["Articles", b.articles_vendus], ["Produit star", b.produit_star ? b.produit_star.nom : "—"]]));
    remplir("gagnants", tableau(["Produit", "Bénéfice"], d.gagnants.classement_par_benefice.map(p => [p.nom, fcfa(p.benefice_fcfa)])));
  } catch (e) { /* tableau indisponible : le chat continue */ }
}

function afficherSuggestions(){
  const c = $("chips");
  c.replaceChildren();
  SUGGESTIONS[mode].forEach(s => {
    const b = document.createElement("button");
    b.textContent = s;
    b.onclick = () => { $("texte").value = s; envoyer(); };
    c.appendChild(b);
  });
}

async function envoyer(){
  const texte = $("texte").value.trim();
  if (!texte || occupe) return;
  occupe = true;
  $("envoi").disabled = true;
  $("texte").value = "";
  bulle("moi", texte);
  const attente = bulle("bot attente", "Sen Biz réfléchit… (la première réponse peut être lente)");
  try {
    const r = await fetch("/api/chat", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({mode, message: texte})});
    const d = await r.json();
    attente.remove();
    if (r.ok) bulle("bot", d.reponse); else bulle("bot erreur", d.erreur || "Erreur");
  } catch (e) {
    attente.remove();
    bulle("bot erreur", "Impossible de joindre le serveur.");
  }
  occupe = false;
  $("envoi").disabled = false;
  $("texte").focus();
  charger();
}

async function changerMode(m){
  mode = m;
  $("btn-commercant").classList.toggle("actif", m === "commercant");
  $("btn-client").classList.toggle("actif", m === "client");
  $("wrap").classList.toggle("solo", m === "client");
  $("tableau").hidden = m !== "commercant";
  $("chat").replaceChildren();
  afficherSuggestions();
  await fetch("/api/reset", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({mode: m})});
  bulle("bot", m === "commercant" ? "Salaam ! Je suis Sen Biz. Je t’aide pour tes dettes, tes ventes et ton stock." : "Bienvenue à la boutique ! Demande-moi un prix ou si un produit est disponible.");
  charger();
}

$("texte").addEventListener("keydown", e => { if (e.key === "Enter") envoyer(); });
changerMode("commercant");
</script>
<!-- Sen Biz : livraison et paiement (mode Client) -->
<div id="livraison" hidden style="max-width:920px;margin:16px auto;padding:24px;box-sizing:border-box;background:#1c3a30;color:#fff;border-radius:20px">
  <h2 style="margin-top:0">Demander une livraison</h2>
  <input id="liv-nom" placeholder="Nom et prénom">
  <input id="liv-tel" type="tel" placeholder="Ton téléphone">
  <input id="liv-adresse" placeholder="Adresse de livraison">
  <input id="liv-produits" placeholder="Produits (ex : 2 kg de sucre, 1 L d'huile)">
  <fieldset>
    <legend>Choisir le mode de paiement</legend>
    <label><input type="radio" name="liv-paiement" value="Wave"><img src="/static/wave.png" alt="" onerror="this.remove()"><span>Wave</span></label>
    <label><input type="radio" name="liv-paiement" value="Orange Money"><img src="/static/om.png" alt="" onerror="this.remove()"><span>Orange Money</span></label>
    <label><input type="radio" name="liv-paiement" value="Espèces à la livraison"><span>Espèces à la livraison</span></label>
  </fieldset>
  <button type="button" id="liv-envoyer">Commander sur WhatsApp</button>
  <p id="liv-info" role="status"></p>
</div>
<style>
  #livraison input, #livraison select, #livraison button {
    display:block; width:100%; box-sizing:border-box; margin:8px 0;
    padding:12px; border-radius:10px; font-size:16px;
    border:1px solid #2fa47a; background:#0c1b17; color:#fff;
  }
  #livraison button { background:#e8a93a; color:#0c1b17; border:0; font-weight:bold; cursor:pointer; }
  #livraison fieldset { border:0; padding:0; margin:8px 0; }
  #livraison label { display:flex; align-items:center; gap:10px; margin:8px 0; cursor:pointer; }
  #livraison input[type="radio"] { display:inline-block; width:auto; margin:0; accent-color:#e8a93a; }
  #livraison label img { width:36px; height:36px; object-fit:contain; border-radius:8px; }
</style>
<script>
(function () {
  const NUMERO = "221709030373"; // numéro WhatsApp du commerçant, sans + ni espaces
  const bloc = document.getElementById("livraison");
  const val = (id) => document.getElementById(id).value.trim();

  document.getElementById("btn-client").addEventListener("click", () => bloc.hidden = false);
  document.getElementById("btn-commercant").addEventListener("click", () => bloc.hidden = true);
  bloc.hidden = !document.getElementById("btn-client").classList.contains("actif");

  document.getElementById("liv-envoyer").addEventListener("click", () => {
    const champs = ["liv-nom", "liv-tel", "liv-adresse", "liv-produits"].map(val);
    const choix = document.querySelector('input[name="liv-paiement"]:checked');
    champs.push(choix ? choix.value : "");
    const info = document.getElementById("liv-info");
    if (champs.includes("")) {
      info.textContent = "Remplis tous les champs.";
      return;
    }
    const [nom, tel, adresse, produits, paiement] = champs;
    const message = `Demande de livraison
Nom et prénom : ${nom}
Téléphone : ${tel}
Adresse : ${adresse}
Produits : ${produits}
Paiement : ${paiement}`;
    info.textContent = "Envoie le message dans WhatsApp pour valider ta commande.";
    window.open("https://wa.me/" + NUMERO + "?text=" + encodeURIComponent(message), "_blank");
  });
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    print("Sen Biz : ouvre http://127.0.0.1:5000 dans ton navigateur (Ctrl+C pour arrêter)")
    app.run(host="127.0.0.1", port=5000, debug=False)
