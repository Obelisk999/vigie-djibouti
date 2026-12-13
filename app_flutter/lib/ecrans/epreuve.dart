// L'agent à l'épreuve : la crise de la mer Rouge (fin 2023) rejouée semaine par semaine, et les mesures des modèles.
import 'dart:math';

import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';
import '../widgets/commun.dart';

class EcranEpreuve extends StatelessWidget {
  const EcranEpreuve({super.key});

  @override
  Widget build(BuildContext context) {
    return Chargeur(
      charger: Api.epreuve,
      construire: (context, d, _) {
        final semaines = d.l('semaines');
        return ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: EdgeInsets.only(top: MediaQuery.paddingOf(context).top + 12, bottom: 24),
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 14),
              child: Entete('L\'agent à l\'épreuve', 'La crise de 2023 rejouée', couleur: C.encre),
            ),
            if (semaines.isNotEmpty)
              Bloc(
                intitule: 'L\'alerte est-elle venue à temps ?',
                sous:
                    'Chaque barre : le score que l\'agent aurait donné cette semaine-là, avec la presse de l\'époque. '
                    'La ligne : les navires passés par ${d.t('lieu', 'Bab el-Mandeb')} (PortWatch).',
                icone: Icons.history_rounded,
                child: Column(
                  children: [
                    TweenAnimationBuilder<double>(
                      tween: Tween(begin: 0, end: 1),
                      duration: const Duration(milliseconds: 1800),
                      curve: Curves.easeOutCubic,
                      builder: (_, p, _) => SizedBox(
                        height: 220,
                        width: double.infinity,
                        child: CustomPaint(painter: _Rejeu(semaines, p)),
                      ),
                    ),
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 12,
                      runSpacing: 6,
                      children: [
                        for (final (n, c) in [('vert', C.good), ('orange', C.serious), ('rouge', C.critical)])
                          Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Container(
                                width: 12,
                                height: 12,
                                decoration: BoxDecoration(color: c, borderRadius: BorderRadius.circular(3)),
                              ),
                              const SizedBox(width: 4),
                              Text('score $n', style: const TextStyle(fontSize: 12)),
                            ],
                          ),
                        Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Container(width: 16, height: 2.5, color: C.fond),
                            const SizedBox(width: 4),
                            const Text('navires par jour', style: TextStyle(fontSize: 12)),
                          ],
                        ),
                      ],
                    ),
                  ],
                ),
              ),
            if (d.l('mesures').isNotEmpty)
              Bloc(
                intitule: 'Les mesures des modèles',
                sous: 'Chaque modèle de l\'agent, mesuré sur des données qu\'il n\'avait jamais vues.',
                icone: Icons.science_rounded,
                rang: 1,
                child: Column(
                  children: [
                    for (final m in d.l('mesures'))
                      Padding(
                        padding: const EdgeInsets.only(bottom: 14),
                        child: Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            SizedBox(
                              width: 82,
                              child: Text(m.t('valeur'), style: titre(32, couleur: C.lagonFonce)),
                            ),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(m.t('nom'), style: const TextStyle(fontWeight: FontWeight.w700)),
                                  Text(m.t('role'), style: const TextStyle(fontStyle: FontStyle.italic)),
                                  Text('${m.t('unite')}. ${m.t('detail')}', style: const TextStyle(color: C.encre2, fontSize: 13)),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                  ],
                ),
              ),
          ],
        );
      },
    );
  }
}

class _Rejeu extends CustomPainter {
  final List<Map<String, dynamic>> s;
  final double p;
  _Rejeu(this.s, this.p);

  @override
  void paint(Canvas canvas, Size taille) {
    final h = taille.height - 18, w = taille.width / s.length;
    final maxi = s.map((x) => x.n('navires') ?? 0).reduce(max) * 1.1;
    // Les barres montent l'une après l'autre
    for (var i = 0; i < s.length; i++) {
      final local = ((p * s.length * 1.3 - i) / 3).clamp(0.0, 1.0);
      final v = (s[i].n('score') ?? 0) / 100 * h * local;
      canvas.drawRRect(
        RRect.fromRectAndCorners(
          Rect.fromLTWH(i * w + w * .15, h - max(v, 2), w * .7, max(v, 2)),
          topLeft: const Radius.circular(4),
          topRight: const Radius.circular(4),
        ),
        Paint()..color = C.niveau(s[i].t('niveau')).withValues(alpha: .85),
      );
    }
    final n = max(2, (s.length * p).ceil()).clamp(0, s.length);
    final ligne = Path();
    for (var i = 0; i < n; i++) {
      final pt = Offset(i * w + w / 2, h - (s[i].n('navires') ?? 0) / maxi * h);
      i == 0 ? ligne.moveTo(pt.dx, pt.dy) : ligne.lineTo(pt.dx, pt.dy);
    }
    canvas.drawPath(
      ligne,
      Paint()
        ..color = C.fond
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.5
        ..strokeJoin = StrokeJoin.round,
    );
    final tp = TextPainter(textDirection: TextDirection.ltr);
    for (final i in {0, s.length - 1}) {
      tp.text = TextSpan(
        text: s[i].t('debut'),
        style: const TextStyle(fontSize: 10, color: C.encre2),
      );
      tp.layout();
      tp.paint(canvas, Offset((i * w + w / 2 - tp.width / 2).clamp(0, taille.width - tp.width), h + 4));
    }
  }

  @override
  bool shouldRepaint(covariant _Rejeu old) => old.p != p;
}
