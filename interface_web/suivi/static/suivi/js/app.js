// Comportements communs à toutes les pages : apparitions, agents, infobulle, fenêtre de lancement.
(() => {
  const racine = document.documentElement;
  const animees = () => racine.dataset.anim !== "off";

  // --- Animations : bascule mémorisée -------------------------------------------------
  const bascule = document.getElementById("anim");
  if (bascule) {
    const libelle = () => (bascule.textContent = animees() ? "Couper les animations" : "Remettre les animations");
    libelle();
    bascule.addEventListener("click", () => {
      racine.dataset.anim = animees() ? "off" : "on";
      try { localStorage.setItem("anim", racine.dataset.anim); } catch (e) { /* navigation privée */ }
      libelle();
    });
  }

  // --- Apparitions au défilement, et pause de ce qui n'est pas à l'écran ------------------
  const entree = new IntersectionObserver((vus) => vus.forEach((v) => {
    if (!v.isIntersecting) return;
    v.target.classList.add("vu");
    entree.unobserve(v.target);
    // une fois posé, un conteneur reprend des transitions courtes pour le survol
    if (v.target.matches("a.boite")) setTimeout(() => v.target.classList.add("pose"), 1900);
  }), { threshold: 0.12, rootMargin: "0px 0px -4% 0px" });
  const champ = new IntersectionObserver((vus) => vus.forEach((v) => {
    v.target.classList.toggle("hors-champ", !v.isIntersecting);
    if (v.target.pauseAnimations) v.isIntersecting && animees() ? v.target.unpauseAnimations() : v.target.pauseAnimations();
  }));
  function observer(zone) {
    zone.querySelectorAll("[data-entre]:not(.vu), [data-vu]:not(.vu)").forEach((e) => entree.observe(e));
    zone.querySelectorAll("[data-scene]").forEach((e) => champ.observe(e));
  }
  observer(document);
  // Secours : rien ne doit rester invisible (impression, onglet ouvert en arrière-plan)
  addEventListener("beforeprint", () => document.querySelectorAll("[data-entre]").forEach((e) => e.classList.add("vu")));

  // --- Chariot de portique : progression de la lecture ------------------------------------
  const portique = document.getElementById("portique");
  if (portique) {
    const lire = () => {
      const total = racine.scrollHeight - innerHeight;
      portique.classList.toggle("visible", scrollY > 240);
      portique.style.setProperty("--lu", total > 0 ? Math.min(1, scrollY / total).toFixed(4) : 0);
    };
    addEventListener("scroll", () => requestAnimationFrame(lire), { passive: true });
    lire();
  }

  // --- Infobulle : tout élément portant data-tip ; data-x déplace le curseur du graphique ----
  const bulle = document.getElementById("infobulle");
  document.addEventListener("mousemove", (e) => {
    const cible = e.target.closest?.("[data-tip]");
    document.querySelectorAll("svg.graph .curseur").forEach((c) => (c.style.visibility = "hidden"));
    if (!cible) { bulle.style.display = "none"; return; }
    bulle.textContent = cible.dataset.tip;
    bulle.style.display = "block";
    bulle.style.left = Math.min(e.clientX + 16, innerWidth - bulle.offsetWidth - 10) + "px";
    bulle.style.top = Math.min(e.clientY + 18, innerHeight - bulle.offsetHeight - 10) + "px";
    if (cible.dataset.x) {
      const curseur = cible.closest("svg").querySelector(".curseur");
      curseur.setAttribute("x1", cible.dataset.x); curseur.setAttribute("x2", cible.dataset.x);
      curseur.style.visibility = "visible";
    }
  });

  // --- Les agents suivent la souris du regard, et montrent leur métier quand on clique --------
  let attente = false;
  document.addEventListener("pointermove", (e) => {
    if (attente || !animees()) return;
    attente = true;
    requestAnimationFrame(() => {
      attente = false;
      document.querySelectorAll(".ag[data-etat=veille]").forEach((ag) => {
        const r = ag.getBoundingClientRect();
        if (r.bottom < 0 || r.top > innerHeight) return;
        const dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height * 0.55);
        const d = Math.hypot(dx, dy) || 1, force = Math.min(1, d / 160);
        ag.style.setProperty("--px", ((dx / d) * 4.5 * force).toFixed(1) + "px");
        ag.style.setProperty("--py", ((dy / d) * 5.5 * force).toFixed(1) + "px");
      });
    });
  }, { passive: true });
  document.addEventListener("click", (e) => {
    const hublot = e.target.closest("[data-agent]");
    if (!hublot) return;
    const ag = hublot.querySelector(".ag");
    clearTimeout(ag._fin);
    ag.style.removeProperty("--px"); ag.style.removeProperty("--py");
    ag.dataset.etat = "travail";
    ag._fin = setTimeout(() => {
      ag.dataset.etat = "fini";
      ag._fin = setTimeout(() => (ag.dataset.etat = "veille"), 3400);
    }, 6000);
  });

  // --- Le requin-baleine saute quand on le touche ------------------------------------------
  const requin = document.getElementById("requin");
  requin?.addEventListener("click", () => {
    requin.classList.remove("bondit"); void requin.offsetWidth; requin.classList.add("bondit");
    setTimeout(() => requin.classList.remove("bondit"), 1400);
  });

  // --- Carte : la crise, ou les navires en direct --------------------------------------------
  // La carte VesselFinder n'est chargée qu'à la demande : rien ne part sur Internet avant le clic.
  document.querySelectorAll("[data-carte]").forEach((carte) => {
    const cadre = carte.querySelector(".direct-cadre");
    function montrerNavires(vue) {
      const [lat, lon, zoom] = vue.split(",");
      cadre.querySelector("iframe")?.remove();
      cadre.querySelector(".direct-attente").textContent = navigator.onLine
        ? "Recherche des navires…" : "Pas de connexion Internet : les navires en direct ne peuvent pas s'afficher.";
      if (!navigator.onLine) return;
      const f = document.createElement("iframe");
      f.title = "Carte des navires en direct, par VesselFinder";
      f.src = "https://www.vesselfinder.com/aismap?" + new URLSearchParams({
        zoom, lat, lon, width: "100%", height: cadre.clientHeight, names: true, track: false, fleet: false,
        fleet_name: false, fleet_hide_old_positions: false, clicktoact: false, store_pos: false, ra: location.origin });
      cadre.append(f);
    }
    // Les navires au port : demandés une fois, quand la carte arrive à l'écran
    const port = carte.querySelector("[data-panneau=port]");
    let demande = null;
    const chargerPort = () => (demande ??= fetch(port.dataset.adresse, { cache: "no-store" }).then((r) => (r.ok ? r.text() : Promise.reject()))
      .then((page) => {
        port.innerHTML = page;
        const total = port.querySelector("svg.rade")?.dataset.total;
        if (total) carte.querySelector("[data-compte]").textContent = `${total} navires au port`; else demande = null;
        observer(port);
      }).catch(() => { demande = null; port.querySelector(".direct-attente").textContent = "La liste des navires n'est pas disponible pour l'instant."; }));
    new IntersectionObserver((vus, o) => { if (vus.some((v) => v.isIntersecting)) { o.disconnect(); chargerPort(); } }, { rootMargin: "300px" }).observe(carte);
    for (const [debut, fin] of [["mouseover", "mouseout"], ["focusin", "focusout"]]) {
      const eclairer = (e, oui) => { const n = e.target.closest?.("[data-nav]")?.dataset.nav; if (n) port.querySelectorAll(`[data-nav="${n}"]`).forEach((x) => x.classList.toggle("eclaire", oui)); };
      port.addEventListener(debut, (e) => eclairer(e, true)); port.addEventListener(fin, (e) => eclairer(e, false));
    }
    const presser = (groupe, bouton) => groupe.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b === bouton));
    carte.addEventListener("click", (e) => {
      const volet = e.target.closest("[data-volet]"), vue = e.target.closest("[data-vue]");
      if (volet) {
        presser(volet.parentElement, volet);
        carte.querySelectorAll("[data-panneau]").forEach((p) => (p.hidden = p.dataset.panneau !== volet.dataset.volet));
        const choisie = carte.querySelector("[data-vue][aria-pressed=true]");
        if (volet.dataset.volet === "direct") montrerNavires(choisie.dataset.vue);
        else cadre.querySelector("iframe")?.remove();
        if (volet.dataset.volet === "port") chargerPort();
        const ciel = carte.querySelector(".satellite");
        if (volet.dataset.volet === "satellite" && !ciel.querySelector("img")) ciel.prepend(Object.assign(new Image(), { src: ciel.dataset.image, alt: "La mer Rouge, Bab el-Mandeb et Djibouti vus du ciel" }));
      }
      if (vue) { presser(vue.parentElement, vue); montrerNavires(vue.dataset.vue); }
    });
  });

  // --- Morceaux de page chargés quand ils arrivent à l'écran (météo du port) ------------------
  document.querySelectorAll("[data-fragment]").forEach((zone) => new IntersectionObserver((vus, o) => {
    if (!vus.some((v) => v.isIntersecting)) return;
    o.disconnect();
    fetch(zone.dataset.fragment, { cache: "no-store" }).then((r) => (r.ok ? r.text() : Promise.reject())).then((page) => { zone.innerHTML = page; })
      .catch(() => { zone.textContent = "La météo n'est pas disponible pour l'instant."; });
  }, { rootMargin: "400px" }).observe(zone));

  // --- Demander à la Vigie ------------------------------------------------------------------------
  const question = document.getElementById("question");
  if (question) {
    const reponse = document.getElementById("reponse");
    const texte = (balise, contenu, plus = {}) => Object.assign(document.createElement(balise), { textContent: contenu }, plus);
    question.addEventListener("submit", async (e) => {
      e.preventDefault();
      reponse.replaceChildren(texte("p", "La Vigie cherche", { className: "patiente" }));
      try {
        const d = await (await fetch(`${question.getAttribute("action")}?${new URLSearchParams(new FormData(question))}`, { cache: "no-store" })).json();
        if (d.erreur) return reponse.replaceChildren(texte("p", d.erreur));
        if (!d.faits.length) return reponse.replaceChildren(texte("p", "Je ne sais pas : aucun fait de la dernière analyse n'en parle."));
        const confirme = d.faits.some((f) => f.statut === "confirme");
        reponse.replaceChildren(texte("p", confirme ? "Voici ce que l'agent sait :" : "Voici ce qu'en dit la presse, sans confirmation suffisante :"), ...d.faits.map((f, i) => {
          const a = texte("a", "", { href: f.adresse });
          a.style.setProperty("--i", i);
          a.append(texte("b", f.titre, { dir: "auto" }), texte("small", `${f.statut_label}, ${f.medias} média${f.medias > 1 ? "s" : ""}${f.sources.length ? " : " + f.sources.join(", ") : ""}`));
          return a;
        }));
      } catch (err) { reponse.replaceChildren(texte("p", "La Vigie n'a pas pu répondre. Réessayez.")); }
    });
    document.querySelectorAll(".suggestions button").forEach((b) => b.addEventListener("click", () => { question.q.value = b.textContent; question.requestSubmit(); }));
  }

  // --- Fenêtre de lancement ------------------------------------------------------------------
  async function sante() {
    const ligne = document.getElementById("sante");
    if (!ligne) return;
    try {
      const s = await (await fetch("/sante/", { cache: "no-store" })).json();
      ligne.textContent = !s.ollama ? (s.probleme ? `✕ ${s.probleme}` : "✕ Ollama est fermé : ouvrez l'application Ollama")
        : s.modele_installe ? "✓ Ollama est prêt" : `✕ Modèle absent : lancez « ollama pull ${s.modele} »`;
    } catch (e) { ligne.textContent = "État d'Ollama inconnu"; }
  }
  document.addEventListener("click", (e) => {
    const ouvre = e.target.closest("[data-ouvre]"), ferme = e.target.closest("[data-ferme]");
    if (ouvre) { document.getElementById(ouvre.dataset.ouvre).showModal(); sante(); }
    if (ferme) document.getElementById(ferme.dataset.ferme).close();
    if (e.target.matches("dialog")) e.target.close(); // clic sur le voile
  });
  document.querySelectorAll("input[type=range][data-unite]").forEach((r) => {
    const sortie = document.querySelector(`output[for=${r.id}]`);
    const afficher = () => (sortie.textContent = `${r.value} ${r.dataset.unite}${r.value > 1 ? "s" : ""}`);
    r.addEventListener("input", afficher); afficher();
  });

  // --- La barre du haut : les liens tant qu'ils tiennent ; sinon « Menu » ouvre le tiroir -----------------------
  const barre = document.getElementById("barre"), tiroir = document.getElementById("tiroir");
  const burger = barre && barre.querySelector(".burger");
  if (barre && tiroir && burger) {
    const deborde = () => {
      const droite = barre.getBoundingClientRect().right - parseFloat(getComputedStyle(barre).paddingRight) + 1;
      return barre.scrollWidth > barre.clientWidth + 1 || [...barre.children].some((e) => e.offsetParent && e.getBoundingClientRect().right > droite);
    };
    const mesurer = () => {
      barre.classList.remove("repliee", "repliee-tout");
      if (deborde()) barre.classList.add("repliee");
      if (deborde()) barre.classList.add("repliee-tout");
    };
    let attente = 0;
    addEventListener("resize", () => { cancelAnimationFrame(attente); attente = requestAnimationFrame(mesurer); });
    mesurer();
    if (document.fonts) document.fonts.ready.then(mesurer);
    const ouvrir = () => {
      tiroir.hidden = false; document.documentElement.classList.add("tiroir-ouvert");
      requestAnimationFrame(() => requestAnimationFrame(() => tiroir.classList.add("ouvert")));
      burger.setAttribute("aria-expanded", "true");
      (tiroir.querySelector("[aria-current=page]") || tiroir.querySelector("nav a")).focus({ preventScroll: true });
    };
    const fermer = () => {
      if (tiroir.hidden) return;
      tiroir.classList.remove("ouvert"); document.documentElement.classList.remove("tiroir-ouvert");
      burger.setAttribute("aria-expanded", "false");
      setTimeout(() => { if (!tiroir.classList.contains("ouvert")) tiroir.hidden = true; }, document.documentElement.dataset.anim === "off" ? 0 : 450);
    };
    burger.addEventListener("click", ouvrir);
    tiroir.addEventListener("click", (e) => { if (e.target.closest("[data-ferme-tiroir]")) fermer(); });
    addEventListener("keydown", (e) => { if (e.key === "Escape") fermer(); });
  }

  window.Vigie = { observer, animees };
})();
