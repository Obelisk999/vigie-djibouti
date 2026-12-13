// L'accueil : la mer du jour, le score, le journal de bord, les faits, le trafic et sa prévision, l'équipage.
import 'dart:math';

import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';
import '../widgets/analyse.dart';
import '../widgets/commun.dart';
import '../widgets/mer.dart';
import 'analyses.dart';
import 'connexion.dart';
import 'question.dart';
import 'reglages.dart';

class EcranPort extends StatelessWidget {
  const EcranPort({super.key});

  @override
  Widget build(BuildContext context) {
    return Chargeur(
      charger: Api.accueil,
      construire: (context, d, recharger) {
        final meteo = d.m('meteo') ?? {};
        final mer = Mer.de(meteo.t('mer'));
        final derniere = d.m('derniere');
        final minSources = (d.n('min_sources') ?? 5).toInt();
        var rang = 0;
        return CustomScrollView(
          physics: const AlwaysScrollableScrollPhysics(),
          slivers: [
            SliverToBoxAdapter(
              child: Column(
                children: [
                  SceneMer(
                    mer: mer,
                    hauteur: 330,
                    enfant: SafeArea(
                      child: Padding(
                        padding: const EdgeInsets.fromLTRB(20, 8, 8, 0),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Expanded(child: Entete('Port de Djibouti · la mer du jour', meteo.t('nom'), couleur: mer.texte)),
                            IconButton(
                              tooltip: 'Demander à la Vigie',
                              icon: Icon(Icons.travel_explore_rounded, color: mer.texte),
                              onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const EcranQuestion())),
                            ),
                            ValueListenableBuilder(
                              valueListenable: Session.compte,
                              builder: (context, c, _) => IconButton(
                                tooltip: c == null ? 'Se connecter' : '${c.t('nom')} · ${c.t('role_label')}',
                                icon: Icon(c == null ? Icons.account_circle_outlined : iconeRole(c.t('role')), color: mer.texte),
                                onPressed: () async {
                                  await montrerCompte(context);
                                  recharger();
                                },
                              ),
                            ),
                            IconButton(
                              tooltip: 'Réglages',
                              icon: Icon(Icons.tune_rounded, color: mer.texte),
                              onPressed: () async {
                                await Navigator.push(context, MaterialPageRoute(builder: (_) => const EcranReglages()));
                                recharger();
                              },
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                  Transform.translate(
                    offset: const Offset(0, -34),
                    child: CarteScore(
                      score: d.n('score'),
                      niveau: derniere?.m('niveau'),
                      fourchette: d.m('fourchette'),
                      meteo: meteo,
                      sous: derniere == null
                          ? 'Aucune analyse pour l\'instant.'
                          : 'Analyse du ${derniere.t('date')} · ${derniere.t('nb_articles')} articles lus',
                    ),
                  ),
                ],
              ),
            ),
            if (d.t('direct').isNotEmpty)
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                  child: FilledButton.icon(
                    style: FilledButton.styleFrom(backgroundColor: C.corail, padding: const EdgeInsets.all(16)),
                    onPressed: () => ouvrirDirect(context, d.t('direct')),
                    icon: const Icon(Icons.play_circle_fill_rounded),
                    label: const Text('Une analyse est en cours : la suivre en direct'),
                  ),
                ),
              ),
            SliverList.list(
              children: [
                if (d.m('synthese') != null) BlocSynthese(d.m('synthese')!, rang: rang++),
                if (d.l('evenements').isNotEmpty)
                  Bloc(
                    intitule: 'Les faits du moment',
                    sous: 'Rangés du plus lourd au plus léger. Touchez un fait pour lire ses sources.',
                    icone: Icons.campaign_rounded,
                    rang: rang++,
                    child: Column(children: [for (final f in d.l('evenements').take(8)) CarteFait(f, minSources: minSources)]),
                  ),
                if (d.l('barres').isNotEmpty) BlocCategories(d.l('barres'), rang: rang++),
                if (d.m('trafic') != null) _Trafic(d.m('trafic')!, rang: rang++),
                if (d.m('previsions') != null) _Previsions(d.m('previsions')!, rang: rang++),
                if (d.l('equipage').isNotEmpty) _Equipage(d.l('equipage'), rang: rang++),
                if (d.l('historique').length > 1) _Historique(d.l('historique'), rang: rang++),
                const SizedBox(height: 24),
              ],
            ),
          ],
        );
      },
    );
  }
}

class _Trafic extends StatelessWidget {
  final Map<String, dynamic> t;
  final int rang;
  const _Trafic(this.t, {required this.rang});

  @override
  Widget build(BuildContext context) {
    return Bloc(
      intitule: t.t('titre', 'Le trafic'),
      sous: t.t('phrase'),
      icone: Icons.directions_boat_rounded,
      rang: rang,
      child: Column(
        children: [
          for (final l in t.l('lieux'))
            Padding(
              padding: const EdgeInsets.only(bottom: 18),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(child: Text(l.t('nom'), style: titre(20))),
                      Pastille(l.t('variation_txt'), (l.n('variation') ?? 0) <= -15 ? C.critical : ((l.n('variation') ?? 0) >= 15 ? C.good : C.neutre)),
                    ],
                  ),
                  Text.rich(
                    TextSpan(
                      children: [
                        TextSpan(
                          text: l.t('recent_txt'),
                          style: titre(28, couleur: C.lagonFonce),
                        ),
                        TextSpan(
                          text: '  ${l.t('unite')}',
                          style: const TextStyle(color: C.encre2),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 6),
                  Courbe([for (final s in (l['semaines'] as List? ?? const [])) ((s as List)[1] as num).toDouble()], reference: l.n('avant')),
                  Text('Pointillés : le niveau d\'avant la crise (${l.t('avant_txt')}).', style: mono(10.5, couleur: C.encre2)),
                  if (l.m('prevision') != null)
                    Padding(
                      padding: const EdgeInsets.only(top: 6),
                      child: Text(
                        'Semaine prochaine : entre ${l.m('prevision')!.t('bas_txt')} et ${l.m('prevision')!.t('haut_txt')}.',
                        style: const TextStyle(fontWeight: FontWeight.w600),
                      ),
                    ),
                ],
              ),
            ),
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              onPressed: () => ouvrir(context, t.t('source')),
              icon: const Icon(Icons.open_in_new, size: 16),
              label: const Text('Mesures PortWatch (FMI)'),
            ),
          ),
        ],
      ),
    );
  }
}

class _Previsions extends StatelessWidget {
  final Map<String, dynamic> p;
  final int rang;
  const _Previsions(this.p, {required this.rang});

  @override
  Widget build(BuildContext context) {
    return Bloc(
      intitule: 'Les trois semaines qui viennent',
      sous: p.t('phrase'),
      icone: Icons.insights_rounded,
      rang: rang,
      child: Column(
        children: [
          for (final l in p.l('lieux'))
            Padding(
              padding: const EdgeInsets.only(bottom: 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(l.t('nom'), style: titre(19)),
                  Text(l.t('unite'), style: mono(10.5, couleur: C.encre2)),
                  const SizedBox(height: 6),
                  Row(
                    children: [
                      for (final h in l.l('horizons'))
                        Expanded(
                          child: Container(
                            margin: const EdgeInsets.only(right: 6),
                            padding: const EdgeInsets.symmetric(vertical: 10, horizontal: 6),
                            decoration: BoxDecoration(color: C.eau.withValues(alpha: .6), borderRadius: BorderRadius.circular(12)),
                            child: Column(
                              children: [
                                Text(
                                  h.t('dates'),
                                  style: mono(10, couleur: C.encre2),
                                  textAlign: TextAlign.center,
                                ),
                                Text(h['corrige'] == true ? h.t('act') : h.t('valeur'), style: titre(26, couleur: C.fond)),
                                Text('${h.t('bas')} – ${h.t('haut')}', style: const TextStyle(fontSize: 12, color: C.encre2)),
                                if (h['corrige'] == true) Text('corrigé ${h.t('correction')}', style: const TextStyle(fontSize: 11, color: C.coque)),
                              ],
                            ),
                          ),
                        ),
                    ],
                  ),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

class _Equipage extends StatelessWidget {
  final List<Map<String, dynamic>> e;
  final int rang;
  const _Equipage(this.e, {required this.rang});

  static const icones = {
    'guetteur': Icons.visibility_rounded,
    'grutier': Icons.view_in_ar_rounded,
    'douanier': Icons.approval_rounded,
    'meteo': Icons.air_rounded,
    'capitaine': Icons.sailing_rounded,
  };

  @override
  Widget build(BuildContext context) {
    return Bloc(
      intitule: 'L\'équipage de l\'agent',
      sous: 'Cinq agents, une étape chacun. Ce qu\'ils ont fait lors de la dernière analyse :',
      icone: Icons.groups_rounded,
      rang: rang,
      child: Column(
        children: [
          for (final (i, a) in e.indexed)
            Apparition(
              rang: i,
              child: ListTile(
                contentPadding: EdgeInsets.zero,
                leading: CircleAvatar(
                  backgroundColor: C.fond,
                  child: Icon(icones[a.t('role')] ?? Icons.person, color: C.soleil),
                ),
                title: Text('${a.t('nom')} · ${a.t('tache')}', style: const TextStyle(fontWeight: FontWeight.w700)),
                subtitle: Text(a.t('bilan')),
                onTap: () => showDialog(
                  context: context,
                  builder: (_) => AlertDialog(
                    title: Text(a.t('nom'), style: titre(28)),
                    content: Text('« ${a.t('phrase')} »'),
                  ),
                ),
              ),
            ),
        ],
      ),
    );
  }
}

class _Historique extends StatelessWidget {
  final List<Map<String, dynamic>> h;
  final int rang;
  const _Historique(this.h, {required this.rang});

  @override
  Widget build(BuildContext context) {
    return Bloc(
      intitule: 'Le score au fil des analyses',
      sous: 'Orange à partir de 35, rouge à partir de 65.',
      icone: Icons.show_chart_rounded,
      rang: rang,
      child: TweenAnimationBuilder<double>(
        tween: Tween(begin: 0, end: 1),
        duration: const Duration(milliseconds: 1500),
        curve: Curves.easeInOutCubic,
        builder: (_, p, _) => SizedBox(
          height: 170,
          width: double.infinity,
          child: CustomPaint(painter: _PeintreHistorique(h, p)),
        ),
      ),
    );
  }
}

class _PeintreHistorique extends CustomPainter {
  final List<Map<String, dynamic>> h;
  final double p;
  _PeintreHistorique(this.h, this.p);

  @override
  void paint(Canvas canvas, Size s) {
    const g = 26.0;
    final l = s.width - g;
    double y(double v) => s.height - 18 - v / 100 * (s.height - 26);
    double x(int i) => g + i * l / max(1, h.length - 1);
    // Les bandes vert, orange, rouge
    for (final (bas, haut, c) in [(0.0, 35.0, C.good), (35.0, 65.0, C.serious), (65.0, 100.0, C.critical)]) {
      canvas.drawRect(Rect.fromLTRB(g, y(haut), s.width, y(bas)), Paint()..color = c.withValues(alpha: .08));
    }
    final tp = TextPainter(textDirection: TextDirection.ltr);
    for (final v in [0, 35, 65, 100]) {
      tp.text = TextSpan(
        text: '$v',
        style: const TextStyle(fontSize: 10, color: C.encre2),
      );
      tp.layout();
      tp.paint(canvas, Offset(0, y(v.toDouble()) - 6));
    }
    final n = max(2, (h.length * p).ceil()).clamp(0, h.length);
    final ligne = Path()..moveTo(x(0), y(h[0].n('score') ?? 0));
    for (var i = 1; i < n; i++) {
      ligne.lineTo(x(i), y(h[i].n('score') ?? 0));
    }
    canvas.drawPath(
      ligne,
      Paint()
        ..color = C.fond
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2,
    );
    for (var i = 0; i < n; i++) {
      canvas.drawCircle(Offset(x(i), y(h[i].n('score') ?? 0)), 5, Paint()..color = Colors.white);
      canvas.drawCircle(Offset(x(i), y(h[i].n('score') ?? 0)), 3.6, Paint()..color = C.niveau(h[i].t('niveau')));
    }
    for (final i in {0, h.length - 1}) {
      tp.text = TextSpan(
        text: h[i].t('date').substring(0, 10),
        style: const TextStyle(fontSize: 10, color: C.encre2),
      );
      tp.layout();
      tp.paint(canvas, Offset((x(i) - tp.width / 2).clamp(g, s.width - tp.width), s.height - 13));
    }
  }

  @override
  bool shouldRepaint(covariant _PeintreHistorique old) => old.p != p;
}
