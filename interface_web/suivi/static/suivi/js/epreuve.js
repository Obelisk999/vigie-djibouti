// La crise de 2023 rejouée : la mer, la flotte et la frise suivent la semaine choisie.
(() => {
  const semaines = JSON.parse(document.getElementById("donnees-frise").textContent);
  if (!semaines.length) return;
  const $ = (id) => document.getElementById(id);
  const scene = $("rejeu"), curseur = $("r-curseur"), bouton = $("r-jouer"), flotte = $("rejeu-flotte");
  const barres = [...document.querySelectorAll(".barre-sem")];
  const maxi = Math.ceil(Math.max(...semaines.map((s) => s.navires)));
  flotte.innerHTML = Array.from({ length: maxi }, (_, i) => `<i style="--i:${i}"></i>`).join("");
  const bateaux = [...flotte.children];
  const CLASSE = { vert: "good", orange: "serious", rouge: "critical" };
  let minuterie = null;

  function aller(k) {
    const s = semaines[k];
    curseur.value = k;
    scene.dataset.mer = document.body.dataset.mer = s.niveau;
    $("r-jour").textContent = `Semaine du ${s.jour}`;
    const n = $("r-niveau");
    n.className = `pastille ${CLASSE[s.niveau]}`;
    n.innerHTML = `<span class="icone">${s.niveau_aff.icone}</span>Niveau ${s.niveau}`;
    $("r-score").textContent = Math.round(s.score);
    $("r-navires").textContent = Math.round(s.navires);
    $("r-fait").textContent = s.principaux[0] ? s.principaux[0].titre : "Rien à signaler dans la presse.";
    barres.forEach((b, i) => { b.classList.toggle("vu-sem", i <= k); b.classList.toggle("ici", i === k); });
    $("r-trait").setAttribute("x1", s.x); $("r-trait").setAttribute("x2", s.x);
    bateaux.forEach((b, i) => b.classList.toggle("parti", i >= Math.round(s.navires)));
  }
  function arreter() { clearInterval(minuterie); minuterie = null; bouton.textContent = "▶ Rejouer la crise"; }
  bouton.addEventListener("click", () => {
    if (minuterie) return arreter();
    let k = +curseur.value >= semaines.length - 1 ? 0 : +curseur.value;
    bouton.textContent = "❚❚ Pause";
    scene.scrollIntoView({ behavior: "smooth" });
    aller(k);
    minuterie = setInterval(() => { if (++k >= semaines.length) return arreter(); aller(k); }, 1300);
  });
  curseur.addEventListener("input", () => { arreter(); aller(+curseur.value); });
  barres.forEach((b) => b.addEventListener("click", () => { arreter(); aller(+b.dataset.k); }));
  aller(0);
})();
