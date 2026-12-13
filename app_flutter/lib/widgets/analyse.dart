// Ce que montrent à la fois l'accueil et le détail d'une analyse : score, synthèse, catégories, faits.
import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';
import 'commun.dart';

/// Le score sur 100, sa fourchette et la phrase de la mer.
class CarteScore extends StatelessWidget {
  final double? score;
  final Map<String, dynamic>? niveau;
  final Map<String, dynamic>? fourchette;
  final Map<String, dynamic> meteo;
  final String sous;
  const CarteScore({super.key, this.score, this.niveau, this.fourchette, required this.meteo, required this.sous});

  @override
  Widget build(BuildContext context) {
    final couleur = C.niveau(niveau?.t('code'));
    return Apparition(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        child: Card(
          elevation: 8,
          shadowColor: C.fond.withValues(alpha: .25),
          child: Padding(
            padding: const EdgeInsets.all(20),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    if (score != null) Compteur(score!, decimales: 1, style: titre(64, couleur: couleur)) else Text('–', style: titre(64, couleur: C.neutre)),
                    Padding(
                      padding: const EdgeInsets.only(bottom: 10, left: 4),
                      child: Text(
                        '/ 100',
                        style: titre(22, couleur: C.encre2, poids: FontWeight.w600),
                      ),
                    ),
                    const Spacer(),
                    if (niveau != null) Pastille('Niveau ${niveau!.t('label').toLowerCase()}', couleur, plein: true),
                  ],
                ),
                const SizedBox(height: 8),
                if (score != null) Barre(score! / 100, couleur, epaisseur: 12),
                if (fourchette != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 10),
                    child: Text(
                      'Fourchette : entre ${nb(fourchette!.n('bas'))} et ${nb(fourchette!.n('haut'))}'
                      '${fourchette!['solide'] == true ? ', niveau solide.' : ' : le niveau pourrait changer si un fait tombait.'}',
                      style: const TextStyle(color: C.encre2),
                    ),
                  ),
                const SizedBox(height: 10),
                Text(meteo.t('phrase'), style: const TextStyle(fontSize: 16, height: 1.35)),
                const SizedBox(height: 6),
                Text(sous, style: mono(11.5, couleur: C.encre2)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class BlocSynthese extends StatelessWidget {
  final Map<String, dynamic> s;
  final int rang;
  const BlocSynthese(this.s, {super.key, this.rang = 0});

  @override
  Widget build(BuildContext context) {
    final vigilance = s.textes('vigilance'), recos = s.textes('recommandations');
    return Bloc(
      intitule: 'Le journal de bord',
      icone: Icons.menu_book_rounded,
      rang: rang,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(s.t('synthese'), style: const TextStyle(fontSize: 15.5, height: 1.45)),
          if (vigilance.isNotEmpty) ...[
            const SizedBox(height: 14),
            Text('Points de vigilance', style: titre(19, couleur: C.coque)),
            for (final v in vigilance) _Puce(v, C.coque),
          ],
          if (recos.isNotEmpty)
            Theme(
              data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
              child: ExpansionTile(
                tilePadding: EdgeInsets.zero,
                title: Text('Recommandations (${recos.length})', style: titre(19, couleur: C.lagonFonce)),
                children: [for (final r in recos) _Puce(r, C.lagonFonce)],
              ),
            ),
        ],
      ),
    );
  }
}

class _Puce extends StatelessWidget {
  final String texte;
  final Color couleur;
  const _Puce(this.texte, this.couleur);

  @override
  Widget build(BuildContext context) {
    // « Capitainerie : … » : le destinataire en gras
    final i = texte.indexOf(' : ');
    return Padding(
      padding: const EdgeInsets.only(top: 8),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Padding(
            padding: const EdgeInsets.only(top: 6, right: 10),
            child: Icon(Icons.circle, size: 8, color: couleur),
          ),
          Expanded(
            child: Text.rich(
              TextSpan(
                children: [
                  if (i > 0 && i < 40)
                    TextSpan(
                      text: texte.substring(0, i + 3),
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    ),
                  TextSpan(text: i > 0 && i < 40 ? texte.substring(i + 3) : texte),
                ],
              ),
              style: const TextStyle(height: 1.35),
            ),
          ),
        ],
      ),
    );
  }
}

class BlocCategories extends StatelessWidget {
  final List<Map<String, dynamic>> barres;
  final int rang;
  const BlocCategories(this.barres, {super.key, this.rang = 0});

  @override
  Widget build(BuildContext context) {
    return Bloc(
      intitule: 'D\'où vient le risque',
      sous: 'Le score de chaque domaine, sur 100. Le poids dit sa part dans le score global.',
      icone: Icons.stacked_bar_chart_rounded,
      rang: rang,
      child: Column(
        children: [
          for (final b in barres)
            Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(b.t('libelle'), style: const TextStyle(fontWeight: FontWeight.w600)),
                      ),
                      Text(nb(b.n('score')), style: titre(20, couleur: C.niveau(b.t('niveau')))),
                    ],
                  ),
                  const SizedBox(height: 5),
                  Barre((b.n('score') ?? 0) / 100, C.niveau(b.t('niveau'))),
                  Text('poids ${((b.n('poids') ?? 0) * 100).round()} %', style: mono(10.5, couleur: C.encre2)),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

IconData iconeCategorie(String c) {
  final x = c.toLowerCase();
  if (x.contains('pirat')) return Icons.warning_amber_rounded;
  if (x.contains('sécurité')) return Icons.shield_outlined;
  if (x.contains('corridor')) return Icons.local_shipping_outlined;
  if (x.contains('opérations')) return Icons.anchor;
  if (x.contains('commerce')) return Icons.inventory_2_outlined;
  if (x.contains('géopolitique')) return Icons.public;
  if (x.contains('environnement')) return Icons.air;
  return Icons.article_outlined;
}

/// Un fait vérifié : titre, statut, nombre de médias. Toucher ouvre ses sources.
class CarteFait extends StatelessWidget {
  final Map<String, dynamic> f;
  final int minSources;
  const CarteFait(this.f, {super.key, required this.minSources});

  @override
  Widget build(BuildContext context) {
    final couleur = f.t('effet') == 'risque'
        ? (((f.n('gravite') ?? 0) >= 4) ? C.critical : C.serious)
        : f.t('effet') == 'opportunite'
        ? C.good
        : C.neutre;
    return Padding(
      padding: const EdgeInsets.only(bottom: 10),
      child: Material(
        color: C.sel,
        borderRadius: BorderRadius.circular(16),
        child: InkWell(
          borderRadius: BorderRadius.circular(16),
          onTap: () => montrerFait(context, f, minSources),
          child: Padding(
            padding: const EdgeInsets.all(14),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                CircleAvatar(
                  radius: 19,
                  backgroundColor: couleur.withValues(alpha: .15),
                  child: Icon(iconeCategorie(f.t('categorie')), color: couleur, size: 20),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(f.t('titre'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15, height: 1.25)),
                      const SizedBox(height: 6),
                      Wrap(
                        spacing: 6,
                        runSpacing: 6,
                        children: [
                          Pastille(f.t('statut_label', 'Non vérifié'), C.statut(f.t('statut'))),
                          Pastille('${f.t('nb_sources', '0')} médias', C.info),
                          if (f['souvenir'] == true) const Pastille('en mémoire', C.neutre),
                        ],
                      ),
                    ],
                  ),
                ),
                const Icon(Icons.chevron_right, color: C.encre2),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

void montrerFait(BuildContext context, Map<String, dynamic> f, int minSources) {
  final articles = f.l('articles');
  showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    backgroundColor: Colors.white,
    builder: (_) => DraggableScrollableSheet(
      expand: false,
      initialChildSize: .7,
      maxChildSize: .95,
      builder: (context, defile) => ListView(
        controller: defile,
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 30),
        children: [
          Text(f.t('categorie').toUpperCase(), style: mono(11.5, couleur: C.encre2)),
          const SizedBox(height: 6),
          Text(f.t('titre'), style: titre(30)),
          const SizedBox(height: 10),
          Wrap(
            spacing: 6,
            runSpacing: 6,
            children: [
              Pastille(f.t('statut_label', 'Non vérifié'), C.statut(f.t('statut')), plein: true),
              Pastille(f.t('effet_label'), C.neutre),
              Pastille(f.t('proximite'), C.lagon),
              if (f.n('gravite') != null) Pastille('gravité ${f.t('gravite')} / 5', C.serious),
            ],
          ),
          const SizedBox(height: 14),
          Text(f.t('resume'), style: const TextStyle(fontSize: 15, height: 1.4)),
          const SizedBox(height: 12),
          // Les verrous : un par média exigé
          Row(
            children: [
              for (var k = 0; k < minSources; k++)
                Padding(
                  padding: const EdgeInsets.only(right: 6),
                  child: Icon(
                    k < (f.n('nb_sources') ?? 0) ? Icons.lock_open_rounded : Icons.lock_rounded,
                    color: k < (f.n('nb_sources') ?? 0) ? C.good : C.neutre,
                    size: 22,
                  ),
                ),
              const SizedBox(width: 6),
              Expanded(
                child: Text('${f.t('nb_sources')} médias indépendants, $minSources exigés', style: const TextStyle(color: C.encre2)),
              ),
            ],
          ),
          if (f.t('contradiction').isNotEmpty) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: C.critical.withValues(alpha: .08), borderRadius: BorderRadius.circular(12)),
              child: Text('Contradiction : ${f.t('contradiction')}'),
            ),
          ],
          if (f.t('langues').isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 10),
              child: Text('Aussi lu en ${f.t('langues')}.', style: const TextStyle(color: C.encre2)),
            ),
          const SizedBox(height: 18),
          if (articles.isNotEmpty) Text('Les articles', style: titre(22)),
          for (final a in articles)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.open_in_new_rounded, color: C.lagonFonce),
              title: Text(a.t('titre'), maxLines: 2, overflow: TextOverflow.ellipsis),
              subtitle: Text('${a.t('media')} · ${a.t('date')}${a.textes('notes').isEmpty ? '' : ' · ${a.textes('notes').join(', ')}'}'),
              onTap: () => ouvrir(context, a.t('url')),
            ),
        ],
      ),
    ),
  );
}
