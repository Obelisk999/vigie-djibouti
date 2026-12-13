// Page d'une exécution : onglets, suivi en direct des agents, rejeu.
(() => {
  const $ = (id) => document.getElementById(id);
  const AGENT = { fait: "fini", actif: "travail", echec: "panne", a_venir: "repos" };
  const PANNEAUX = ["vue", "evenements", "validation", "bulletin", "appels", "articles", "journal"];
  const postes = () => [...document.querySelectorAll(".poste")];

  // --- Onglets, mémorisés dans l'adresse (#appels) ; #evt-3 ouvre le conteneur 3 ------------------
  let onglet = "vue";
  function ouvrir(nom) {
    onglet = nom;
    document.querySelectorAll("[data-onglet]").forEach((b) => b.setAttribute("aria-selected", b.dataset.onglet === nom));
    document.querySelectorAll(".panneau").forEach((p) => (p.hidden = p.id !== "p-" + nom));
    if (nom === "journal") $("journal").scrollTop = $("journal").scrollHeight;
  }
  function suivreAncre() {
    const ancre = location.hash.slice(1);
    if (PANNEAUX.includes(ancre)) return ouvrir(ancre);
    if (!ancre.startsWith("evt-") || !$(ancre)) return;
    ouvrir("evenements");
    $(ancre).hidden = false;
    $(ancre).open = true;
    requestAnimationFrame(() => $(ancre).scrollIntoView({ behavior: "smooth", block: "start" }));
  }
  ouvrir("vue");
  suivreAncre();
  addEventListener("hashchange", suivreAncre);

  // Les écouteurs sont posés sur le document : ils survivent au remplacement du contenu pendant le direct
  document.addEventListener("click", (e) => {
    const b = e.target.closest("[data-onglet]");
    if (b) { ouvrir(b.dataset.onglet); history.replaceState(null, "", "#" + b.dataset.onglet); }
    const lien = e.target.closest("a[href*='#evt-']");
    if (lien && lien.hash === location.hash) suivreAncre(); // même ancre : pas de hashchange
    const f = e.target.closest("#filtres button");
    if (f) {
      document.querySelectorAll("#filtres button").forEach((x) => x.setAttribute("aria-pressed", x === f));
      document.querySelectorAll(".evt").forEach((ev) => (ev.hidden = f.dataset.filtre && ev.dataset.statut !== f.dataset.filtre));
    }
  });
  function filtrerArticles() {
    const q = $("recherche").value.toLowerCase(), seuls = $("ignores")?.checked;
    document.querySelectorAll("#table-articles tbody tr").forEach((tr) => {
      tr.hidden = !tr.textContent.toLowerCase().includes(q) || (seuls && tr.dataset.ignore !== "1");
    });
  }
  document.addEventListener("input", (e) => { if (e.target.matches("#recherche, #ignores")) filtrerArticles(); });

  // --- Salle de validation : chaque décision recalcule le niveau ------------------------------------
  const reste = () => {
    const f = $("signer"), bouton = $("v-signer");
    if (!f) return;
    const n = f.querySelectorAll("[name=coche]:not(:checked)").length;
    bouton.disabled = n > 0;
    $("v-reste").textContent = n ? `Encore ${n} point${n > 1 ? "s" : ""} à contrôler` : "Prêt à signer";
  };
  reste();
  document.addEventListener("change", (e) => { if (e.target.name === "coche") reste(); });
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-choix]");
    if (!b) return;
    const fait = b.closest("[data-fait]"), salle = $("salle");
    const choix = fait.dataset.decision === b.dataset.choix ? "" : b.dataset.choix; // un second clic annule
    const avant = fait.dataset.decision;
    fait.dataset.decision = choix;
    const corps = new FormData();
    corps.set("numero", fait.dataset.fait); corps.set("decision", choix);
    corps.set("csrfmiddlewaretoken", document.querySelector("[name=csrfmiddlewaretoken]").value);
    try {
      const r = await fetch(salle.dataset.decider, { method: "POST", body: corps });
      const d = await r.json().catch(() => ({ ok: false, erreur: r.status === 403 ? "rôle sans ce droit" : "" }));
      if (!d.ok) throw new Error(d.erreur);
      $("v-score").textContent = d.score.toLocaleString("fr-FR", { maximumFractionDigits: 1 });
      $("v-niveau").textContent = `niveau ${d.niveau.label.toLowerCase()}`;
      $("cadran").className = `cadran ${d.niveau.code} bouge`;
      document.body.dataset.mer = d.niveau.code; // la mer change sous les yeux du responsable
      setTimeout(() => $("cadran").classList.remove("bouge"), 700);
    } catch (err) { fait.dataset.decision = avant; $("v-niveau").textContent = err.message || "décision non enregistrée"; }
  });

  // --- Bulletin radio : lu par la voix du navigateur --------------------------------------------------
  const taire = () => {
    window.speechSynthesis?.cancel();
    $("radio")?.classList.remove("parle");
    if ($("ecouter")) $("ecouter").textContent = "▶ Écouter";
    document.querySelectorAll(".dit").forEach((x) => x.classList.remove("dit"));
  };
  addEventListener("pagehide", taire);
  document.addEventListener("click", (e) => {
    const l = e.target.closest("[data-langue]");
    if (l) {
      taire();
      document.querySelectorAll("[data-langue]").forEach((x) => x.setAttribute("aria-pressed", x === l));
      document.querySelectorAll("[data-bulletin]").forEach((x) => (x.hidden = x.dataset.bulletin !== l.dataset.langue));
      $("radio-note").textContent = "";
    }
    if (!e.target.closest("#ecouter")) return;
    if (!("speechSynthesis" in window)) { $("radio-note").textContent = "Ce navigateur ne sait pas parler."; return; }
    if ($("radio").classList.contains("parle")) return taire();
    const bloc = document.querySelector("[data-bulletin]:not([hidden])"), code = bloc.dataset.bulletin;
    const voix = speechSynthesis.getVoices().find((v) => v.lang.toLowerCase().startsWith(code));
    if (!voix) { $("radio-note").textContent = "Ce PC n'a pas de voix pour cette langue : le texte reste à lire."; return; }
    $("radio").classList.add("parle");
    $("ecouter").textContent = "■ Arrêter";
    const phrases = [...bloc.querySelectorAll("span")];
    phrases.forEach((p, i) => {
      const u = new SpeechSynthesisUtterance(p.textContent);
      u.voice = voix; u.lang = voix.lang; u.rate = 0.96;
      u.onstart = () => phrases.forEach((x) => x.classList.toggle("dit", x === p));
      u.onend = () => { if (i === phrases.length - 1) taire(); };
      speechSynthesis.speak(u);
    });
  });
  window.speechSynthesis?.getVoices(); // certains navigateurs chargent leurs voix au premier appel

  // --- Les agents sur le quai ----------------------------------------------------------------------
  function poser(etats) {
    postes().forEach((p, i) => {
      if (p.dataset.etat === etats[i]) return;
      p.dataset.etat = etats[i];
      p.querySelector(".ag").dataset.etat = AGENT[etats[i]];
    });
    tapis(etats.indexOf("actif"));
  }
  function parler(texte) {
    const actif = document.querySelector(".poste[data-etat=actif]");
    document.querySelectorAll(".bulle").forEach((b) => { if (b.parentElement !== actif) b.remove(); });
    if (!actif || !texte) return;
    if (texte.length > 66) texte = texte.slice(0, 64).trimEnd() + "…";
    let b = actif.querySelector(".bulle");
    if (!b) { b = document.createElement("div"); b.className = "bulle"; actif.append(b); }
    if (b.textContent !== texte) b.textContent = texte;
  }
  // Des conteneurs roulent sur le ponton jusqu'à l'agent qui travaille
  const COULEURS = ["#f4562f", "#0aa6a0", "#ffc22e", "#2f6fd0"];
  let minuterieTapis = null, cibleTapis = -1;
  function tapis(i) {
    if (i === cibleTapis) return;
    cibleTapis = i;
    clearInterval(minuterieTapis);
    if (i < 0) return;
    let n = 0;
    const envoyer = () => {
      if (document.hidden || !Vigie.animees()) return;
      const ponton = $("ponton"), poste = postes()[i];
      if (!poste) return;
      const fin = poste.getBoundingClientRect().left + poste.offsetWidth / 2 - 23;
      const c = document.createElement("i");
      c.className = "colis";
      c.style.setProperty("--k", COULEURS[n++ % COULEURS.length]);
      ponton.append(c);
      c.animate([{ transform: "translateX(-60px)" }, { transform: `translateX(${fin}px)`, opacity: 1, offset: 0.92 },
        { transform: `translateX(${fin}px) translateY(-30px) scale(.4)`, opacity: 0 }],
        { duration: 2600 + fin * 2.2, easing: "linear" }).onfinish = () => c.remove();
    };
    envoyer();
    minuterieTapis = setInterval(envoyer, 1900);
  }
  function confettis() {
    if (!Vigie.animees()) return;
    const quai = $("quai");
    for (let i = 0; i < 46; i++) {
      const c = document.createElement("i");
      c.className = "confetti";
      c.style.cssText = `left:${Math.random() * 100}%;--k:${COULEURS[i % 4]};--t:${2.4 + Math.random() * 2}s;--d:${Math.random()}s;--x:${(Math.random() - 0.5) * 260}px;--r:${Math.random() * 1400}deg`;
      quai.append(c);
      setTimeout(() => c.remove(), 6000);
    }
  }

  // --- Suivi en direct : l'état toutes les 3 s, le contenu remplacé quand il change ---------------------
  const config = $("config").dataset;
  const duree = (s) => (s == null ? "" : `${Math.floor(s / 60)} min ${String(s % 60).padStart(2, "0")} s`);
  const connu = { etat: config.etat, etape: +config.etape, appels: +config.appels, evenements: +config.evenements };
  // Ce que dit l'agent : [pendant que le modèle lit, pendant qu'il écrit]
  const VOIX = { 2: ["Je lis les étiquettes…", "J'empile les conteneurs…"], 3: ["Vos papiers, s'il vous plaît.", "Je compare les versions…"],
    5: ["Je relis mes notes…", "J'écris le journal de bord…"] };
  const phrase = (s) => {
    if (VOIX[s.etape]) {
      const t = s.message.match(/écrit, (\d+) tokens/);
      if (t) return `${VOIX[s.etape][1]} (${t[1]} tokens)`;
      if (/ lit /.test(s.message)) return VOIX[s.etape][0];
    }
    if (s.etape !== 1) return s.message;
    const lignes = s.journal.trim().split("\n"); // pendant la collecte, la dernière source relevée
    return (lignes[lignes.length - 1] || s.message).trim().replace(/\s{2,}/g, " : ").slice(0, 90);
  };

  async function rafraichir() {
    const html = await (await fetch(location.pathname, { cache: "no-store" })).text();
    const neuf = new DOMParser().parseFromString(html, "text/html");
    const echanger = () => {
      const y = scrollY, ouverts = [...document.querySelectorAll(".evt[open]")].map((d) => d.id);
      $("vif").replaceWith(neuf.getElementById("vif"));
      document.querySelector(".entete-run").replaceWith(neuf.querySelector(".entete-run"));
      document.body.dataset.mer = neuf.body.dataset.mer;
      ouverts.forEach((id) => { if ($(id)) $(id).open = true; });
      ouvrir(onglet);
      Vigie.observer($("vif"));
      scrollTo({ top: y, behavior: "instant" });
    };
    echanger();
  }

  async function suivre() {
    try {
      const s = await (await fetch(config.statut, { cache: "no-store" })).json();
      const fini = s.etat !== "en_cours";
      poser(s.agents);
      parler(fini ? "" : phrase(s));
      $("d-message").textContent = s.message;
      $("d-ecoule").textContent = duree(s.ecoule_s);
      if (!fini) $("d-titre").textContent = `Étape ${s.etape} sur ${s.total} : ${s.libelle}`;
      const j = $("journal"), enBas = j.scrollTop + j.clientHeight >= j.scrollHeight - 20;
      if (s.journal) j.textContent = s.journal;
      if (enBas) j.scrollTop = j.scrollHeight;
      if (s.etat !== connu.etat || s.etape !== connu.etape || s.nb_appels !== connu.appels || s.nb_evenements !== connu.evenements) {
        Object.assign(connu, { etat: s.etat, etape: s.etape, appels: s.nb_appels, evenements: s.nb_evenements });
        await rafraichir();
      }
      if (fini) {
        $("d-titre").textContent = s.etat === "termine" ? "Analyse terminée" : "Analyse arrêtée";
        if (s.etat === "termine") confettis();
        return;
      }
    } catch (e) { /* serveur momentanément indisponible : on réessaie */ }
    setTimeout(suivre, document.hidden ? 10000 : 3000);
  }
  if (config.etat === "en_cours") {
    tapis(postes().findIndex((p) => p.dataset.etat === "actif"));
    suivre();
  }

  // --- Rejeu : le journal de l'exécution rejoué par les agents, en une minute environ ---------------------
  let rejeu = 0;
  const dormir = (ms) => new Promise((r) => setTimeout(r, ms));
  document.addEventListener("click", async (e) => {
    const bouton = e.target.closest("#rejouer");
    if (!bouton) return;
    if (rejeu) { location.reload(); return; }
    const etapes = JSON.parse($("donnees-rejeu").textContent), ma = ++rejeu;
    const finaux = postes().map((p) => p.dataset.etat);
    bouton.textContent = "■ Arrêter le rejeu";
    scrollTo({ top: 0, behavior: "smooth" });
    for (let i = 0; i < 5 && rejeu === ma; i++) {
      if (finaux[i] === "a_venir") break;
      poser(finaux.map((f, k) => (k < i ? (finaux[k] === "echec" ? "echec" : "fait") : k === i ? "actif" : "a_venir")));
      $("d-titre").textContent = `Rejeu : ${postes()[i].dataset.nom}`;
      const lignes = etapes[i].length ? etapes[i] : [config.message];
      const pas = Math.max(420, Math.min(1500, 9000 / lignes.length));
      for (const ligne of lignes) { parler(ligne); $("d-message").textContent = ligne; await dormir(pas); }
      await dormir(Math.max(0, 4500 - pas * lignes.length));
    }
    poser(finaux);
    parler("");
    if (finaux[4] === "fait") confettis();
    $("d-titre").textContent = "Fin du rejeu";
    $("d-message").textContent = config.message;
    bouton.textContent = "▶ Rejouer";
    rejeu = 0;
  });
})();
