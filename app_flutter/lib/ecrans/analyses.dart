// Les analyses : la liste, le détail d'une analyse, le lancement d'une nouvelle et son suivi en direct.
import 'dart:async';

import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';
import '../widgets/analyse.dart';
import '../widgets/commun.dart';
import '../widgets/mer.dart';
import '../widgets/salle.dart';
import 'connexion.dart';

const etapes = [
  ('Le Guetteur', 'Collecte', Icons.visibility_rounded),
  ('Le Grutier', 'Regroupement', Icons.view_in_ar_rounded),
  ('Le Douanier', 'Vérification', Icons.approval_rounded),
  ('Le Météorologue', 'Score de risque', Icons.air_rounded),
  ('Le Capitaine', 'Synthèse', Icons.sailing_rounded),
];

Color couleurEtat(String etat) => switch (etat) {
  'termine' => C.good,
  'en_cours' => C.info,
  'interrompu' => C.warning,
  _ => C.critical,
};

class EcranAnalyses extends StatefulWidget {
  const EcranAnalyses({super.key});
  @override
  State<EcranAnalyses> createState() => _EcranAnalysesState();
}

class _EcranAnalysesState extends State<EcranAnalyses> {
  Key _cle = UniqueKey();

  @override
  Widget build(BuildContext context) {
    return Chargeur(
      key: _cle,
      charger: Api.analyses,
      construire: (context, d, _) {
        final liste = d.l('analyses');
        return Stack(
          children: [
            ListView(
              physics: const AlwaysScrollableScrollPhysics(),
              padding: EdgeInsets.only(top: MediaQuery.paddingOf(context).top + 12, bottom: 100),
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 0, 20, 14),
                  child: Entete('${liste.length} analyses · de la plus récente à la plus ancienne', 'Le journal des analyses', couleur: C.encre),
                ),
                for (final (i, a) in liste.indexed) Apparition(rang: i, child: _Ligne(a)),
              ],
            ),
            Positioned(
              right: 16,
              bottom: 16,
              child: FloatingActionButton.extended(
                backgroundColor: C.corail,
                foregroundColor: Colors.white,
                onPressed: () async {
                  await lancerAnalyse(context, d.m('formulaire') ?? {});
                  setState(() => _cle = UniqueKey());
                },
                icon: const Icon(Icons.rocket_launch_rounded),
                label: const Text('Lancer une analyse'),
              ),
            ),
          ],
        );
      },
    );
  }
}

class _Ligne extends StatelessWidget {
  final Map<String, dynamic> a;
  const _Ligne(this.a);

  @override
  Widget build(BuildContext context) {
    final niveau = a.m('niveau');
    final couleur = niveau != null ? C.niveau(niveau.t('code')) : couleurEtat(a.t('etat'));
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 10),
      child: Card(
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: () => a.t('etat') == 'en_cours' ? ouvrirDirect(context, a.t('id')) : ouvrirAnalyse(context, a.t('id')),
          child: IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Container(
                  width: 84,
                  color: couleur.withValues(alpha: .14),
                  alignment: Alignment.center,
                  child: a.n('score') != null
                      ? Text(nb(a.n('score')), style: titre(28, couleur: Color.lerp(couleur, C.encre, .3)))
                      : Icon(a.t('etat') == 'en_cours' ? Icons.play_arrow_rounded : Icons.remove, color: couleur),
                ),
                Expanded(
                  child: Padding(
                    padding: const EdgeInsets.all(12),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(a.t('date'), style: const TextStyle(fontWeight: FontWeight.w700)),
                        const SizedBox(height: 4),
                        Text(
                          a['collecte_seule'] == true
                              ? 'Collecte seule · ${a.t('nb_articles')} articles'
                              : '${a.t('nb_articles')} articles · ${a.t('nb_evenements')} faits · ${a.t('fournisseur')}',
                          style: const TextStyle(color: C.encre2, fontSize: 13),
                        ),
                        const SizedBox(height: 6),
                        Wrap(
                          spacing: 6,
                          runSpacing: 4,
                          children: [
                            Pastille(a.t('etat_label'), couleurEtat(a.t('etat'))),
                            if (niveau != null) Pastille(niveau.t('label'), C.niveau(niveau.t('code'))),
                            if (a['incomplet'] == true) const Pastille('incomplète', C.warning),
                          ],
                        ),
                      ],
                    ),
                  ),
                ),
                const Padding(
                  padding: EdgeInsets.only(right: 8),
                  child: Icon(Icons.chevron_right, color: C.encre2),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

void ouvrirAnalyse(BuildContext context, String id) => Navigator.push(context, MaterialPageRoute(builder: (_) => EcranAnalyse(id)));

void ouvrirDirect(BuildContext context, String id) => Navigator.push(context, MaterialPageRoute(builder: (_) => EcranDirect(id)));

class EcranAnalyse extends StatelessWidget {
  final String id;
  const EcranAnalyse(this.id, {super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Chargeur(
        charger: () => Api.analyse(id),
        construire: (context, d, recharger) {
          final meteo = d.m('meteo') ?? {};
          final mer = Mer.de(meteo.t('mer'));
          final minSources = (d.n('min_sources') ?? 5).toInt();
          var rang = 0;
          return CustomScrollView(
            slivers: [
              SliverToBoxAdapter(
                child: Column(
                  children: [
                    SceneMer(
                      mer: mer,
                      hauteur: 250,
                      enfant: SafeArea(
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(4, 0, 16, 0),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              BackButton(color: mer.texte),
                              Expanded(
                                child: Padding(
                                  padding: const EdgeInsets.only(top: 10),
                                  child: Entete('Analyse du ${d.t('date')}', meteo.t('nom'), couleur: mer.texte),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ),
                    ),
                    Transform.translate(
                      offset: const Offset(0, -30),
                      child: CarteScore(
                        score: d.n('score'),
                        niveau: d.m('niveau'),
                        fourchette: d.m('fourchette'),
                        meteo: meteo,
                        sous: '${d.t('nb_articles')} articles · ${d.t('nb_medias')} médias · ${d.t('etat_label').toLowerCase()}',
                      ),
                    ),
                  ],
                ),
              ),
              SliverList.list(
                children: [
                  if (d.textes('avertissements').isNotEmpty)
                    Bloc(
                      intitule: 'Analyse incomplète',
                      icone: Icons.report_problem_rounded,
                      rang: rang++,
                      child: Column(children: [for (final a in d.textes('avertissements')) Text(a)]),
                    ),
                  if (d.m('synthese') != null) BlocSynthese(d.m('synthese')!, rang: rang++),
                  if (d.l('barres').isNotEmpty) BlocCategories(d.l('barres'), rang: rang++),
                  if (d.m('validation') != null)
                    SalleValidation(id: id, validation: d.m('validation')!, faits: d.l('evenements'), recharger: recharger, rang: rang++),
                  if (d.l('evenements').isNotEmpty)
                    Bloc(
                      intitule: 'Tous les faits (${d.l('evenements').length})',
                      sous: 'Un fait est confirmé quand $minSources médias indépendants le rapportent.',
                      icone: Icons.campaign_rounded,
                      rang: rang++,
                      child: Column(children: [for (final f in d.l('evenements')) CarteFait(f, minSources: minSources)]),
                    ),
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 0, 16, 24),
                    child: Wrap(
                      spacing: 10,
                      runSpacing: 10,
                      children: [
                        if (d.t('rapport').isNotEmpty)
                          FilledButton.icon(
                            onPressed: () => ouvrir(context, d.t('rapport')),
                            icon: const Icon(Icons.description_rounded),
                            label: const Text('Le rapport complet'),
                          ),
                        OutlinedButton.icon(
                          onPressed: () => ouvrir(context, d.t('page')),
                          icon: const Icon(Icons.open_in_browser_rounded),
                          label: const Text('Ouvrir sur le site'),
                        ),
                      ],
                    ),
                  ),
                ],
              ),
            ],
          );
        },
      ),
    );
  }
}

/// La fenêtre de lancement : modèle, période, exigence de sources. Il faut un compte d'officier ou de validateur.
Future<void> lancerAnalyse(BuildContext context, Map<String, dynamic> f) async {
  if (!Session.peut('lancer')) {
    if (Session.compte.value == null && Session.comptesActifs) {
      if (!await seConnecter(context) || !context.mounted) return;
    }
    if (!Session.peut('lancer')) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Votre rôle (${Session.roleLabel.toLowerCase()}) ne permet pas de lancer une analyse.')));
      }
      return;
    }
  }
  await showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    showDragHandle: true,
    backgroundColor: Colors.white,
    builder: (_) => Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: _Lancement(f),
    ),
  );
}

class _Lancement extends StatefulWidget {
  final Map<String, dynamic> f;
  const _Lancement(this.f);
  @override
  State<_Lancement> createState() => _LancementState();
}

class _LancementState extends State<_Lancement> {
  late final defauts = widget.f.m('defauts') ?? {};
  late String fournisseur = widget.f.textes('choix').contains(defauts.t('fournisseur'))
      ? defauts.t('fournisseur')
      : (widget.f.textes('choix').firstOrNull ?? 'gemini');
  late double jours = (defauts.n('jours') ?? 7);
  late double sources = (defauts.n('min_sources') ?? 5);
  bool collecteSeule = false, envoi = false;
  String? erreur;

  static const noms = {'local': 'Modèles locaux', 'gemini': 'Gemini', 'claude': 'Claude'};

  Future<void> _lancer() async {
    setState(() {
      envoi = true;
      erreur = null;
    });
    try {
      final r = await Api.lancer({
        'fournisseur': fournisseur,
        'jours': jours.round(),
        'min_sources': sources.round(),
        'collecte_seule': collecteSeule,
      });
      if (!mounted) return;
      Navigator.pop(context);
      ouvrirDirect(context, r.t('id'));
    } on ErreurApi catch (e) {
      setState(() {
        erreur = e.message;
        envoi = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final f = widget.f;
    final modeles = f.m('modeles') ?? {};
    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(24, 0, 24, 30),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Envoyer l\'équipage', style: titre(34)),
          const SizedBox(height: 4),
          const Text('L\'agent lit la presse, vérifie les faits et calcule le score. Comptez 5 à 15 minutes.', style: TextStyle(color: C.encre2)),
          const SizedBox(height: 18),
          Text('Le modèle', style: titre(20)),
          const SizedBox(height: 8),
          Wrap(
            spacing: 8,
            children: [
              for (final c in f.textes('choix'))
                ChoiceChip(label: Text('${noms[c] ?? c} · ${modeles.t(c)}'), selected: fournisseur == c, onSelected: (_) => setState(() => fournisseur = c)),
            ],
          ),
          const SizedBox(height: 14),
          Text('Période : ${jours.round()} derniers jours', style: titre(20)),
          Slider(value: jours, min: 1, max: 30, divisions: 29, label: '${jours.round()}', onChanged: (v) => setState(() => jours = v)),
          Text('Médias exigés pour confirmer un fait : ${sources.round()}', style: titre(20)),
          Slider(value: sources, min: 1, max: 10, divisions: 9, label: '${sources.round()}', onChanged: (v) => setState(() => sources = v)),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            title: const Text('Collecte seule (sans modèle, rapide)'),
            value: collecteSeule,
            onChanged: (v) => setState(() => collecteSeule = v),
          ),
          if (Api.adresse == Api.enLigne) ...[
            Text('Lancée par ${Session.compte.value?.t('nom') ?? 'le poste du projet'}.', style: const TextStyle(color: C.encre2)),
            const Padding(
              padding: EdgeInsets.only(top: 6),
              child: Text(
                'Le site gratuit s\'endort après 15 minutes sans visite et oublie alors les analyses faites en ligne : gardez l\'app ouverte.',
                style: TextStyle(fontSize: 12, color: C.encre2),
              ),
            ),
          ],
          if (erreur != null)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Text(
                erreur!,
                style: const TextStyle(color: C.critical, fontWeight: FontWeight.w600),
              ),
            ),
          const SizedBox(height: 18),
          SizedBox(
            width: double.infinity,
            child: FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: C.corail, padding: const EdgeInsets.all(16)),
              onPressed: envoi ? null : _lancer,
              icon: envoi
                  ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : const Icon(Icons.rocket_launch_rounded),
              label: Text(envoi ? 'Départ…' : 'Lancer l\'analyse'),
            ),
          ),
        ],
      ),
    );
  }
}

/// Le suivi en direct : les cinq agents s'allument l'un après l'autre, le journal défile.
class EcranDirect extends StatefulWidget {
  final String id;
  const EcranDirect(this.id, {super.key});
  @override
  State<EcranDirect> createState() => _EcranDirectState();
}

class _EcranDirectState extends State<EcranDirect> {
  Map<String, dynamic>? s;
  String? erreur;
  Timer? _minuterie;
  final _defile = ScrollController();

  @override
  void initState() {
    super.initState();
    _lire();
    _minuterie = Timer.periodic(const Duration(seconds: 3), (_) => _lire());
  }

  Future<void> _lire() async {
    try {
      final r = await Api.statut(widget.id);
      if (!mounted) return;
      setState(() {
        s = r;
        erreur = null;
      });
      if (r.t('etat') != 'en_cours') _minuterie?.cancel();
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (_defile.hasClients) _defile.animateTo(_defile.position.maxScrollExtent, duration: const Duration(milliseconds: 400), curve: Curves.easeOut);
      });
    } on ErreurApi catch (e) {
      if (mounted) setState(() => erreur = e.message);
    }
  }

  @override
  void dispose() {
    _minuterie?.cancel();
    _defile.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final d = s;
    final agents = d?.textes('agents') ?? List.filled(5, 'a_venir');
    final fini = d != null && d.t('etat') != 'en_cours';
    final ecoule = d?.n('ecoule_s')?.toInt();
    return Scaffold(
      backgroundColor: C.basalte,
      appBar: AppBar(
        backgroundColor: C.basalte,
        foregroundColor: Colors.white,
        title: Text(fini ? 'Analyse ${d.t('etat') == 'termine' ? 'terminée' : 'arrêtée'}' : 'En direct', style: titre(26, couleur: Colors.white)),
        actions: [
          if (d != null && !fini && Session.peut('arreter'))
            IconButton(
              tooltip: 'Arrêter l\'analyse',
              icon: const Icon(Icons.stop_circle_rounded, color: C.corail, size: 30),
              onPressed: () async {
                final oui = await showDialog<bool>(
                  context: context,
                  builder: (c) => AlertDialog(
                    title: const Text('Arrêter l\'analyse ?'),
                    content: const Text('L\'équipage rentre au port : ce qui est fait est gardé, le reste est abandonné.'),
                    actions: [
                      TextButton(onPressed: () => Navigator.pop(c, false), child: const Text('Continuer')),
                      FilledButton(onPressed: () => Navigator.pop(c, true), child: const Text('Arrêter')),
                    ],
                  ),
                );
                if (oui == true) {
                  try {
                    await Api.arreter(widget.id);
                    _lire();
                  } on ErreurApi catch (e) {
                    if (context.mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
                  }
                }
              },
            ),
        ],
      ),
      body: d == null
          ? (erreur != null ? Erreur(message: erreur!, reessayer: _lire) : const Center(child: CircularProgressIndicator(color: C.soleil)))
          : Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 4, 16, 8),
                  child: Row(
                    children: [for (final (i, e) in etapes.indexed) Expanded(child: _Agent(e.$1, e.$2, e.$3, i < agents.length ? agents[i] : 'a_venir'))],
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: Row(
                    children: [
                      for (final (v, l) in [
                        (d.t('nb_articles', '0'), 'articles'),
                        (d.t('nb_evenements', '0'), 'faits'),
                        (d.t('nb_appels', '0'), 'appels au modèle'),
                      ])
                        Expanded(
                          child: Column(
                            children: [
                              AnimatedSwitcher(
                                duration: const Duration(milliseconds: 400),
                                transitionBuilder: (c, a) => SlideTransition(
                                  position: Tween(begin: const Offset(0, .6), end: Offset.zero).animate(a),
                                  child: FadeTransition(opacity: a, child: c),
                                ),
                                child: Text(
                                  v,
                                  key: ValueKey(v),
                                  style: titre(34, couleur: C.soleil),
                                ),
                              ),
                              Text(l, style: const TextStyle(color: Colors.white70, fontSize: 12)),
                            ],
                          ),
                        ),
                    ],
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 10, 16, 6),
                  child: Text(
                    [
                      if (d.t('libelle').isNotEmpty) d.t('libelle'),
                      if (d.t('message').isNotEmpty) d.t('message'),
                      if (ecoule != null) '${ecoule ~/ 60} min ${ecoule % 60} s',
                    ].join(' · '),
                    style: const TextStyle(color: Colors.white),
                    textAlign: TextAlign.center,
                  ),
                ),
                Expanded(
                  child: Container(
                    margin: const EdgeInsets.fromLTRB(12, 0, 12, 12),
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(color: Colors.black.withValues(alpha: .35), borderRadius: BorderRadius.circular(16)),
                    child: SingleChildScrollView(
                      controller: _defile,
                      child: Text(d.t('journal'), style: mono(11, couleur: const Color(0xFF9FE6D8))),
                    ),
                  ),
                ),
                if (fini)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 0, 16, 20),
                    child: SizedBox(
                      width: double.infinity,
                      child: FilledButton.icon(
                        style: FilledButton.styleFrom(backgroundColor: C.lagon, padding: const EdgeInsets.all(16)),
                        onPressed: () => Navigator.pushReplacement(context, MaterialPageRoute(builder: (_) => EcranAnalyse(widget.id))),
                        icon: const Icon(Icons.flag_rounded),
                        label: const Text('Voir le résultat'),
                      ),
                    ),
                  ),
              ],
            ),
    );
  }
}

class _Agent extends StatefulWidget {
  final String nom, tache, etat;
  final IconData icone;
  const _Agent(this.nom, this.tache, this.icone, this.etat);
  @override
  State<_Agent> createState() => _AgentState();
}

class _AgentState extends State<_Agent> with SingleTickerProviderStateMixin {
  late final AnimationController _a = AnimationController(vsync: this, duration: const Duration(milliseconds: 900))..repeat(reverse: true);
  @override
  void dispose() {
    _a.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final couleur = switch (widget.etat) {
      'fait' => C.good,
      'actif' => C.soleil,
      'echec' => C.critical,
      _ => Colors.white24,
    };
    return Column(
      children: [
        AnimatedBuilder(
          animation: _a,
          builder: (_, enfant) => Transform.scale(scale: widget.etat == 'actif' ? 1 + .1 * _a.value : 1, child: enfant),
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 500),
            width: 50,
            height: 50,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: couleur.withValues(alpha: .2),
              border: Border.all(color: couleur, width: 2.5),
              boxShadow: widget.etat == 'actif' ? [BoxShadow(color: C.soleil.withValues(alpha: .5), blurRadius: 16)] : null,
            ),
            child: Icon(widget.etat == 'fait' ? Icons.check_rounded : widget.icone, color: widget.etat == 'a_venir' ? Colors.white38 : Colors.white),
          ),
        ),
        const SizedBox(height: 6),
        Text(
          widget.tache,
          textAlign: TextAlign.center,
          style: TextStyle(color: widget.etat == 'a_venir' ? Colors.white38 : Colors.white, fontSize: 11),
        ),
      ],
    );
  }
}
