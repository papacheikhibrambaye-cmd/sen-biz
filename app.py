"""
Sen Biz - interface web : une page par agent.
Lancer : python app.py  puis ouvrir http://127.0.0.1:5000
Variables : GROQ_API_KEY, MOT_DE_PASSE (protège l'espace commerçant).
"""
import os

from flask import Flask, abort, jsonify, render_template_string, request

import agents
import senbiz

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # vocaux courts
senbiz.init_db()

PAGES = {
    "dettes": {"titre": "Dettes", "icone": "💰", "aide": "Je suis les dettes et les paiements de tes clients.",
               "boutons": ["Qui me doit de l'argent ?", "Rappel pour Moussa en wolof", "Awa a payé 2000 FCFA"]},
    "stock": {"titre": "Stock", "icone": "📦", "aide": "Je surveille ton stock.",
              "boutons": ["Quels produits racheter ?", "J'ai reçu 20 Thé Lipton", "Prix de l'huile ?"]},
    "ventes": {"titre": "Ventes", "icone": "📊", "aide": "Je note tes ventes et je fais le bilan.",
               "boutons": ["Bilan de la semaine", "Mes produits gagnants", "J'ai vendu 2 savons"]},
    "assistant": {"titre": "Je ne sais pas", "icone": "🤖", "aide": "Pose ta question : j'appelle le bon agent.",
                  "boutons": ["Combien on me doit ?", "Bilan du jour"]},
    "client": {"titre": "La boutique", "icone": "🛒", "aide": "Bienvenue ! Demande un prix ou un produit.",
               "boutons": ["Voir les prix", "Sucre bi ñaata la ?", "Do you have rice?"]},
}


def verifier_acces():
    """Seul l'espace commerçant est protégé ; la boutique reste ouverte aux clients."""
    attendu = os.environ.get("MOT_DE_PASSE")
    if not attendu:
        if os.environ.get("RENDER"):  # en ligne sans mot de passe : on bloque
            abort(403, "Ajoute la variable MOT_DE_PASSE sur Render.")
        return
    auth = request.authorization
    if auth is None or auth.password != attendu:
        abort(app.response_class("Mot de passe requis", 401,
                                 {"WWW-Authenticate": 'Basic realm="Sen Biz"'}))


@app.get("/")
def accueil():
    return render_template_string(PAGE, vue="accueil", cartes=PAGES, agent=None)


@app.get("/commercant")
def commercant():
    verifier_acces()
    return render_template_string(PAGE, vue="menu", cartes=PAGES, agent=None)


@app.get("/chat/<nom>")
def page_agent(nom):
    if nom not in PAGES:
        abort(404)
    if nom != "client":
        verifier_acces()
    return render_template_string(PAGE, vue="chat", cartes=PAGES, agent=nom)


@app.post("/api/chat/<nom>")
def chat(nom):
    if nom not in PAGES:
        abort(404)
    if nom != "client":
        verifier_acces()
    data = request.get_json(silent=True) or {}
    # La discussion vient du navigateur : chaque visiteur a la sienne.
    historique = [
        {"role": m["role"], "content": str(m.get("content", ""))[:1000]}
        for m in (data.get("historique") or [])[-8:]
        if isinstance(m, dict) and m.get("role") in ("user", "assistant")
    ]
    if not historique or historique[-1]["role"] != "user":
        return jsonify({"erreur": "Message vide"}), 400
    try:
        choisi = nom
        if nom == "assistant":
            # le contexte récent permet de comprendre une réponse comme « oui »
            choisi = agents.orienter("\n".join(m["content"] for m in historique[-3:]))
        reponse = agents.executer(choisi, historique)
    except Exception as e:
        print("[erreur]", e)
        return jsonify({"erreur": "L'agent ne répond pas. Réessaie dans un instant."}), 500
    return jsonify({"reponse": reponse, "agent": PAGES[choisi]["titre"] if nom == "assistant" else None})


@app.post("/api/vocal/<nom>")
def vocal(nom):
    """Transforme un vocal en texte avec Whisper (Groq)."""
    if nom not in PAGES:
        abort(404)
    if nom != "client":
        verifier_acces()
    audio = request.files.get("audio")
    if audio is None:
        return jsonify({"erreur": "Vocal vide"}), 400
    try:
        from groq import Groq

        r = Groq().audio.transcriptions.create(
            file=(audio.filename or "vocal.webm", audio.read()),
            model="whisper-large-v3-turbo",
            prompt="Boutique au Sénégal : dettes, ventes, stock, sucre, riz, huile, FCFA, Moussa, Awa, Ibrahima.",
        )
    except Exception as e:
        print("[erreur vocal]", e)
        return jsonify({"erreur": "Je n'ai pas pu écouter le vocal."}), 500
    return jsonify({"texte": r.text.strip()})


@app.get("/api/donnees")
def donnees():
    verifier_acces()
    conn = senbiz.db()
    stock = [dict(r) for r in conn.execute("SELECT nom, stock, seuil FROM produits ORDER BY nom")]
    conn.close()
    return jsonify({"dettes": senbiz.lister_dettes(), "stock": stock,
                    "bilan": senbiz.bilan_ventes("semaine")})

PAGE = """<!doctype html>
<html lang="fr">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Sen Biz</title>
<style>
*{box-sizing:border-box}
body{margin:0;font:17px/1.45 system-ui,"Segoe UI",Arial,sans-serif;color:#F6F1E7}
main{max-width:640px;margin:0 auto;padding:16px}
a{color:inherit}
h1{font-size:26px;margin:8px 0 16px}
.carte{display:block;padding:22px;margin:12px 0;border-radius:18px;background:#1B3A32;border:2px solid #2FA37A;text-decoration:none;font-size:22px;font-weight:600}
.carte small{display:block;font-size:15px;font-weight:400}
#chat{height:48vh;overflow:auto;display:flex;flex-direction:column;gap:10px;padding:12px;border-radius:16px;background:#1B3A32}
.msg{max-width:88%;padding:10px 14px;border-radius:14px;white-space:pre-wrap;background:#244A3F;align-self:flex-start}
.moi{align-self:flex-end;background:#1F7A59}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
button,input{font:inherit;padding:12px;border-radius:12px;border:1px solid #2FA37A;background:#0C1B17;color:#F6F1E7}
button{cursor:pointer}
.saisie{display:flex;gap:8px}
.saisie input{flex:1;min-width:0}
#envoi{background:#E8A93B;color:#0C1B17;border:0;font-weight:700}
button:disabled{opacity:.5}
#donnees{margin-top:16px}
table{width:100%;border-collapse:collapse}
td{padding:6px;border-bottom:1px solid #2D5247}
.alerte{color:#FF9B8A;font-weight:600}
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
<main>
{% if vue == "accueil" %}
  <h1>Sen Biz</h1>
  <a class="carte" href="/commercant">🏪 Je suis commerçant<small>Dettes, stock et ventes</small></a>
  <a class="carte" href="/chat/client">🛒 Je suis client<small>Prix et livraison</small></a>
{% elif vue == "menu" %}
  <p><a href="/">Accueil</a></p>
  <h1>Que veux-tu faire ?</h1>
  {% for nom, p in cartes.items() if nom != "client" %}
  <a class="carte" href="/chat/{{ nom }}">{{ p.icone }} {{ p.titre }}<small>{{ p.aide }}</small></a>
  {% endfor %}
{% else %}
  <p><a href="{{ '/' if agent == 'client' else '/commercant' }}">Retour</a></p>
  <h1>{{ cartes[agent].icone }} {{ cartes[agent].titre }}</h1>
  <div id="chat" aria-live="polite"><div class="msg">{{ cartes[agent].aide }}</div></div>
  <div class="chips">{% for b in cartes[agent].boutons %}<button type="button">{{ b }}</button>{% endfor %}</div>
  <div class="saisie">
    <input id="texte" placeholder="Écris ton message" aria-label="Ton message" autocomplete="off">
    <button id="micro" type="button" aria-label="Enregistrer un vocal">🎤</button>
    <button id="envoi" type="button">Envoyer</button>
  </div>
  <p id="etat" role="status"></p>
  <div id="donnees"></div>
  <script>
  const AGENT = {{ agent|tojson }}, $ = id => document.getElementById(id), historique = [];
  function bulle(texte, classe = "") {
    const d = document.createElement("div");
    d.className = "msg " + classe;
    d.textContent = texte;
    $("chat").appendChild(d);
    $("chat").scrollTop = $("chat").scrollHeight;
    return d;
  }
  async function envoyer(texte) {
    texte = texte.trim();
    if (!texte || $("envoi").disabled) return;
    $("envoi").disabled = true;
    $("texte").value = "";
    $("etat").textContent = "";
    bulle(texte, "moi");
    historique.push({role: "user", content: texte});
    const attente = bulle("Sen Biz réfléchit…");
    try {
      const r = await fetch("/api/chat/" + AGENT, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({historique})});
      const d = await r.json();
      if (!r.ok) throw new Error(d.erreur);
      attente.textContent = (d.agent ? "[Agent " + d.agent + "] " : "") + d.reponse;
      historique.push({role: "assistant", content: d.reponse});
      if (parVocal && window.speechSynthesis) {
        const voix = new SpeechSynthesisUtterance(d.reponse);
        voix.lang = "fr-FR";
        speechSynthesis.cancel();
        speechSynthesis.speak(voix);
      }
      parVocal = false;
      charger();
    } catch (e) {
      historique.pop();
      attente.textContent = "Pas de réponse. Réessaie dans un instant.";
    }
    $("envoi").disabled = false;
  }
  async function charger() {
    if (!["dettes", "stock", "ventes"].includes(AGENT)) return;
    const d = await (await fetch("/api/donnees")).json();
    let lignes;
    if (AGENT === "dettes") lignes = d.dettes.dettes.map(x => [x.nom, x.solde + " FCFA"]).concat([["Total", d.dettes.total_fcfa + " FCFA"]]);
    else if (AGENT === "stock") lignes = d.stock.map(p => [p.nom, p.stock, p.stock <= p.seuil]);
    else lignes = [["Ventes de la semaine", d.bilan.chiffre_affaires_fcfa + " FCFA"], ["Bénéfice", d.bilan.benefice_fcfa + " FCFA"], ["Articles vendus", d.bilan.articles_vendus]];
    const t = document.createElement("table");
    lignes.forEach(([a, b, alerte]) => {
      const r = t.insertRow();
      if (alerte) r.className = "alerte";
      r.insertCell().textContent = a;
      r.insertCell().textContent = b;
    });
    $("donnees").replaceChildren(t);
  }
  let parVocal = false, enregistreur = null;
  $("micro").onclick = async () => {
    if (enregistreur && enregistreur.state === "recording") return enregistreur.stop();
    if (window.speechSynthesis) speechSynthesis.cancel();
    let flux;
    try {
      flux = await navigator.mediaDevices.getUserMedia({audio: true});
    } catch (e) {
      $("etat").textContent = "Autorise le micro dans ton navigateur.";
      return;
    }
    const morceaux = [];
    enregistreur = new MediaRecorder(flux);
    enregistreur.ondataavailable = e => morceaux.push(e.data);
    enregistreur.onstop = async () => {
      clearTimeout(limite);
      flux.getTracks().forEach(t => t.stop());
      $("micro").textContent = "🎤";
      $("micro").disabled = true;
      $("etat").textContent = "J'écoute ton vocal…";
      const type = enregistreur.mimeType, form = new FormData();
      form.append("audio", new Blob(morceaux, {type}), type.includes("mp4") ? "vocal.mp4" : "vocal.webm");
      try {
        const r = await fetch("/api/vocal/" + AGENT, {method: "POST", body: form});
        const d = await r.json();
        if (!r.ok || !d.texte) throw new Error();
        $("texte").value = d.texte;
        parVocal = true;
        $("etat").textContent = "Vérifie le texte, puis appuie sur Envoyer.";
      } catch (e) {
        $("etat").textContent = "Vocal non compris. Réessaie.";
      }
      $("micro").disabled = false;
    };
    const limite = setTimeout(() => enregistreur.state === "recording" && enregistreur.stop(), 30000);
    enregistreur.start();
    $("micro").textContent = "⏹️";
    $("etat").textContent = "Parle, puis appuie sur ⏹️ (30 secondes maximum).";
  };
  $("envoi").onclick = () => envoyer($("texte").value);
  $("texte").onkeydown = e => { if (e.key === "Enter") envoyer($("texte").value); };
  document.querySelectorAll(".chips button").forEach(b => b.onclick = () => envoyer(b.textContent));
  charger();
  </script>
  {% if agent == "client" %}
<!-- Sen Biz : livraison et paiement (mode Client) -->
<div id="livraison" style="max-width:920px;margin:16px auto;padding:24px;box-sizing:border-box;background:#1c3a30;color:#fff;border-radius:20px">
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
  const val = (id) => document.getElementById(id).value.trim();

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
  {% endif %}
{% endif %}
</main>
</body>
</html>
"""

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
