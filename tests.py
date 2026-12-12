"""Vérifications automatiques du moteur. Sans réseau ni modèle de langue : quelques secondes suffisent.

    .venv\\Scripts\\python tests.py
"""

import unittest
from datetime import date

import capteurs
import config
import medias
import portwatch
import prevision
import referentiel
import score
import verification
from collecte import Article, dedoublonner

JOUR = date(2026, 12, 11)


def fait(n=5, gravite=4, **autres):
    return {"effet": "risque", "gravite": gravite, "nb_sources": n, "proximite": "zone", "categorie": "securite_maritime",
            "date": "2026-12-11", "vu_le": "2026-12-11", "contradiction": "", **autres}


def article(i, titre, domaine, jour="2026-12-11"):
    return Article(titre, f"https://{domaine}/{i}", domaine, domaine, f"{jour}T08:00:00+00:00", "", "google_news", id=i)


class Score(unittest.TestCase):
    def test_ajouter_une_menace_ne_baisse_jamais_le_score(self):
        faits, avant = [], 0.0
        for gravite in (5, 2, 1, 3, 4):
            faits.append(fait(gravite=gravite))
            apres = score.calculer(faits, jour=JOUR)["global"]
            self.assertGreaterEqual(apres, avant)
            avant = apres

    def test_le_nombre_de_medias_exige_ne_change_pas_le_niveau(self):
        ancien, notes = config.MIN_SOURCES, set()
        for config.MIN_SOURCES in (1, 3, 5, 10):
            notes.add(score.calculer([fait(4), fait(2)], jour=JOUR)["global"])
        config.MIN_SOURCES = ancien
        self.assertEqual(len(notes), 1)

    def test_une_rumeur_ne_pese_rien(self):
        self.assertEqual(score.calculer([fait(1, 5)], jour=JOUR)["global"], 0)

    def test_une_bonne_nouvelle_ne_cree_pas_de_risque(self):
        self.assertEqual(score.calculer([fait(effet="opportunite")], jour=JOUR)["global"], 0)

    def test_un_fait_ancien_pese_moins(self):
        self.assertLess(score.poids_evenement(fait(vu_le="2026-12-01"), JOUR), score.poids_evenement(fait(), JOUR))

    def test_une_version_contredite_pese_deux_fois_moins(self):
        self.assertAlmostEqual(score.confiance(5, True) * 2, score.confiance(5))

    def test_la_fourchette_entoure_le_score(self):
        s = score.calculer([fait(3), fait(2, 5), fait(6, 2)], jour=JOUR)
        self.assertLessEqual(s["fourchette"]["bas"], s["global"])
        self.assertGreaterEqual(s["fourchette"]["haut"], s["global"])


class Medias(unittest.TestCase):
    def test_un_agregateur_ne_compte_pas(self):
        self.assertFalse(medias.compte("msn.com"))
        self.assertTrue(medias.compte("reuters.com"))

    def test_une_depeche_recopiee_ne_compte_qu_une_fois(self):
        titre = "Houthis hit cargo ship in the Red Sea with two missiles"
        articles = {i: article(i, titre, d) for i, d in enumerate(("reuters.com", "lemonde.fr", "bbc.com"))}
        self.assertEqual(len(verification.sources_independantes({"articles": [0, 1, 2]}, articles)), 1)

    def test_un_article_isole_ne_rajeunit_pas_un_fait(self):
        articles = {0: article(0, "Houthis seize Bab el-Mandeb", "reuters.com", "2026-11-16"), 1: article(1, "Prise du détroit par les Houthis", "rfi.fr", "2026-11-16"),
                    2: article(2, "Retour sur la prise du détroit", "lemonde.fr", "2026-12-10")}
        ev = {"articles": [0, 1, 2]}
        verification.sources_independantes(ev, articles)
        self.assertEqual(ev["vu_le"], "2026-11-16")

    def test_les_titres_arabes_ne_sont_pas_pris_pour_des_doublons(self):
        articles = [article(0, "هجوم على سفينة في البحر الأحمر", "aawsat.com"), article(1, "ميناء جيبوتي يوقع اتفاقية جديدة", "aawsat.com")]
        self.assertEqual(len(dedoublonner(articles)), 2)


class Titres(unittest.TestCase):
    def test_quatre_langues(self):
        for titre, langue in (("Les Houthis attaquent un navire en mer Rouge", "fr"), ("Houthis attack a ship in the Red Sea", "en"),
                              ("الحوثيون يهاجمون سفينة في البحر الأحمر", "ar"), ("Burcad badeed Soomaali ah oo afduubay markab", "so")):
            self.assertEqual(referentiel.langue(titre), langue)

    def test_hors_sujet(self):
        self.assertIsNone(referentiel.categorie("Le PSG bat Lyon au Parc des Princes"))

    def test_gravite(self):
        self.assertEqual(referentiel.gravite_titre("Les Houthis ferment le détroit de Bab el-Mandeb"), 5)
        self.assertEqual(referentiel.gravite_titre("Houthi missile hits cargo ship in Red Sea"), 4)
        self.assertEqual(referentiel.gravite_titre("Suez Canal traffic reaches highest level since crisis"), 1)

    def test_un_documentaire_n_est_pas_une_attaque(self):
        self.assertEqual(referentiel.gravite_fait([("a", "Drone attack on aircraft carrier in Red Sea"), ("b", "Drone attack on carrier last year, documentary reveals")]), 1)


class Mesures(unittest.TestCase):
    def test_la_prevision_est_un_intervalle(self):
        p = portwatch.prevoir([30 + (i * 7) % 11 for i in range(800)])
        self.assertTrue(p["bas"] <= p["valeur"] <= p["haut"])

    def test_mer_calme_aucune_alerte(self):
        self.assertEqual(capteurs._palier("vague", 0.5), 0)


class Prevision(unittest.TestCase):
    # 60 semaines à 70 navires, puis une chute à 40 : l'alerte est rouge depuis la semaine 58
    SEM = [70.0 + (k % 3) for k in range(60)] + [40.0, 38.0, 37.0, 36.0, 35.0, 35.0]
    NIVEAUX = {k: "rouge" for k in range(58, 66)}

    def test_en_vert_l_actualite_ne_change_rien(self):
        p = prevision.avec_actualite(self.SEM, {}, 1, 50)
        self.assertEqual(p["valeur"], prevision.reference(self.SEM, 1, 50)["valeur"])

    def test_la_correction_n_utilise_que_le_passe(self):
        # effacer les semaines qui suivent 60 ne doit rien changer à la correction connue en 61
        avant = prevision.correction(self.SEM, self.NIVEAUX, 1, 61)
        self.assertEqual(avant, prevision.correction(self.SEM[:61] + [0.0] * 5, self.NIVEAUX, 1, 61))

    def test_en_alerte_la_prevision_suit_la_chute(self):
        o = 63
        ref, act = prevision.reference(self.SEM, 1, o), prevision.avec_actualite(self.SEM, self.NIVEAUX, 1, o)
        self.assertLess(abs(act["valeur"] - self.SEM[o]), abs(ref["valeur"] - self.SEM[o]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
