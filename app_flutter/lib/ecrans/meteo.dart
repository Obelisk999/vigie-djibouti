// Le port en ce moment : temps, vent, mer, cinq jours, alertes, séismes, image satellite.
import 'dart:math';

import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';
import '../widgets/commun.dart';

class EcranMeteo extends StatelessWidget {
  const EcranMeteo({super.key});

  @override
  Widget build(BuildContext context) {
    return Chargeur(
      charger: Api.capteurs,
      construire: (context, c, _) {
        final m = c.m('meteo');
        final mer = c.m('mer');
        final causes = c.m('causes') ?? {};
        return ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: EdgeInsets.only(top: MediaQuery.paddingOf(context).top + 12, bottom: 24),
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 14),
              child: Entete('Port de Djibouti · en ce moment', 'La météo du port', couleur: C.encre),
            ),
            if (m == null)
              Bloc(
                intitule: 'Météo indisponible',
                icone: Icons.cloud_off_rounded,
                child: Text(
                  'Les services météo ne répondent pas pour l\'instant${causes['meteo'] != null ? ' (${causes['meteo']})' : ''}. Tirez vers le bas pour réessayer.',
                ),
              )
            else ...[
              Apparition(child: _Maintenant(m, mer)),
              Bloc(
                intitule: 'Les cinq jours',
                icone: Icons.date_range_rounded,
                rang: 1,
                child: Column(
                  children: [
                    for (final (i, j) in m.l('prevision').indexed)
                      Padding(
                        padding: const EdgeInsets.symmetric(vertical: 6),
                        child: Row(
                          children: [
                            SizedBox(
                              width: 96,
                              child: Text(i == 0 ? 'Aujourd\'hui' : _majuscule(j.t('jour')), style: const TextStyle(fontWeight: FontWeight.w700)),
                            ),
                            IconeCiel(j.t('icone'), taille: 30),
                            const SizedBox(width: 10),
                            Expanded(
                              child: Text(j.t('ciel'), style: const TextStyle(color: C.encre2)),
                            ),
                            Text('${j.t('temperature')}°', style: titre(24)),
                            const SizedBox(width: 12),
                            SizedBox(
                              width: 74,
                              child: Text(
                                '${j.t('rafale')} nœuds',
                                textAlign: TextAlign.right,
                                style: mono(11, couleur: C.encre2),
                              ),
                            ),
                          ],
                        ),
                      ),
                  ],
                ),
              ),
            ],
            Bloc(
              intitule: 'Alertes',
              icone: Icons.notifications_active_rounded,
              rang: 2,
              child: c.l('alertes').isEmpty
                  ? const Row(
                      children: [
                        Icon(Icons.check_circle_rounded, color: C.good),
                        SizedBox(width: 10),
                        Expanded(child: Text('Aucune alerte : ni coup de vent, ni forte houle, ni tempête de poussière, ni séisme.')),
                      ],
                    )
                  : Column(
                      children: [
                        for (final a in c.l('alertes'))
                          ListTile(
                            contentPadding: EdgeInsets.zero,
                            leading: const Icon(Icons.warning_rounded, color: C.serious),
                            title: Text(a.t('texte')),
                          ),
                      ],
                    ),
            ),
            if (c.l('seismes').isNotEmpty)
              Bloc(
                intitule: 'Séismes récents',
                sous: 'Moins de 400 km, deux dernières semaines (USGS). Djibouti est posé sur le rift de l\'Afar.',
                icone: Icons.waves_rounded,
                rang: 3,
                child: Column(
                  children: [
                    for (final s in c.l('seismes'))
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: CircleAvatar(
                          backgroundColor: C.sable,
                          child: Text(nb(s.n('magnitude')), style: const TextStyle(fontWeight: FontWeight.w800)),
                        ),
                        title: Text(s.t('lieu')),
                        subtitle: Text(s.t('date')),
                      ),
                  ],
                ),
              ),
            if (c.m('satellite')?.t('url').isNotEmpty ?? false)
              Bloc(
                intitule: 'Vu du ciel',
                sous: 'Le golfe d\'Aden et le détroit, photographiés par le satellite NOAA-20 (NASA), le ${c.m('satellite')!.t('date')}.',
                icone: Icons.satellite_alt_rounded,
                rang: 4,
                child: ClipRRect(
                  borderRadius: BorderRadius.circular(14),
                  child: InteractiveViewer(
                    maxScale: 5,
                    child: Image.network(
                      c.m('satellite')!.t('url'),
                      loadingBuilder: (_, enfant, p) => p == null ? enfant : const SizedBox(height: 200, child: Center(child: CircularProgressIndicator())),
                      errorBuilder: (_, _, _) => const Text('Image indisponible.'),
                    ),
                  ),
                ),
              ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 20),
              child: Text(
                m == null
                    ? ''
                    : m.t('source') == 'MET Norway'
                    ? 'Temps : MET Norway (Open-Meteo refuse le serveur pour l\'instant, rafales estimées). Séismes : USGS. Relevé à ${m.t('heure')}.'
                    : 'Open-Meteo pour le temps et la mer, USGS pour les séismes. Relevé à ${m.t('heure')}, heure de Djibouti.',
                style: mono(11, couleur: C.encre2),
              ),
            ),
          ],
        );
      },
    );
  }
}

String _majuscule(String s) => s.isEmpty ? s : s[0].toUpperCase() + s.substring(1);

class _Maintenant extends StatelessWidget {
  final Map<String, dynamic> m;
  final Map<String, dynamic>? mer;
  const _Maintenant(this.m, this.mer);

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
      child: Container(
        padding: const EdgeInsets.all(20),
        decoration: BoxDecoration(
          borderRadius: BorderRadius.circular(26),
          gradient: LinearGradient(
            begin: Alignment.topLeft,
            end: Alignment.bottomRight,
            colors: m['jour'] == true ? const [Color(0xFF5FD6E2), Color(0xFF0A8F97)] : const [Color(0xFF132A32), Color(0xFF053C48)],
          ),
        ),
        child: Column(
          children: [
            Row(
              children: [
                IconeCiel(m.t('icone'), taille: 92),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Compteur(
                        m.n('temperature') ?? 0,
                        suffixe: '°',
                        style: titre(76, couleur: Colors.white),
                      ),
                      Text(
                        m.t('ciel'),
                        style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w600),
                      ),
                    ],
                  ),
                ),
              ],
            ),
            const SizedBox(height: 18),
            Row(
              children: [
                Expanded(
                  child: _Case(
                    enfant: RoseVent(m.n('cap') ?? 0),
                    valeur: '${m.t('vent')} nœuds',
                    legende: 'vent ${_de(m.t('direction'))}, rafales ${m.t('rafale')}',
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: mer != null
                      ? _Case(enfant: const Houle(), valeur: '${nb(mer!.n('vague'))} m', legende: 'de vagues au détroit')
                      : _Case(
                          enfant: const Icon(Icons.water_drop_rounded, color: Colors.white, size: 40),
                          valeur: '${m.t('humidite')} %',
                          legende: 'd\'humidité',
                        ),
                ),
              ],
            ),
            if (m['visibilite'] != null) ...[
              const SizedBox(height: 10),
              Text('Visibilité ${m.t('visibilite')} km', style: const TextStyle(color: Colors.white70)),
            ],
          ],
        ),
      ),
    );
  }

  String _de(String d) => d.startsWith('d') ? d : (d.startsWith(RegExp('[eo]')) ? 'd\'$d' : 'du $d');
}

class _Case extends StatelessWidget {
  final Widget enfant;
  final String valeur, legende;
  const _Case({required this.enfant, required this.valeur, required this.legende});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: Colors.white.withValues(alpha: .14), borderRadius: BorderRadius.circular(18)),
      child: Column(
        children: [
          SizedBox(height: 64, child: Center(child: enfant)),
          Text(valeur, style: titre(26, couleur: Colors.white)),
          Text(
            legende,
            textAlign: TextAlign.center,
            style: const TextStyle(color: Colors.white70, fontSize: 12.5),
          ),
        ],
      ),
    );
  }
}

/// La rose des vents : la flèche tourne jusqu'au cap du vent, puis oscille un peu.
class RoseVent extends StatefulWidget {
  final double cap;
  const RoseVent(this.cap, {super.key});
  @override
  State<RoseVent> createState() => _RoseVentState();
}

class _RoseVentState extends State<RoseVent> with SingleTickerProviderStateMixin {
  late final AnimationController _a = AnimationController(vsync: this, duration: const Duration(seconds: 3))..repeat(reverse: true);
  @override
  void dispose() {
    _a.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: widget.cap - 180, end: widget.cap),
      duration: const Duration(milliseconds: 1600),
      curve: Curves.elasticOut,
      builder: (_, cap, _) => AnimatedBuilder(
        animation: _a,
        builder: (_, _) => CustomPaint(size: const Size(64, 64), painter: _Rose(cap + 4 * sin(_a.value * pi * 2))),
      ),
    );
  }
}

class _Rose extends CustomPainter {
  final double cap;
  _Rose(this.cap);
  @override
  void paint(Canvas canvas, Size s) {
    final c = s.center(Offset.zero);
    final blanc = Paint()
      ..color = Colors.white.withValues(alpha: .7)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.6;
    canvas.drawCircle(c, s.width / 2 - 2, blanc);
    final tp = TextPainter(
      text: const TextSpan(
        text: 'N',
        style: TextStyle(color: Colors.white, fontSize: 10, fontWeight: FontWeight.w800),
      ),
      textDirection: TextDirection.ltr,
    )..layout();
    tp.paint(canvas, Offset(c.dx - tp.width / 2, 3));
    canvas.save();
    canvas.translate(c.dx, c.dy);
    // Le vent vient du cap : la flèche pointe là où il souffle
    canvas.rotate(cap * pi / 180);
    final fleche = Paint()
      ..color = C.soleil
      ..strokeWidth = 3
      ..strokeCap = StrokeCap.round;
    canvas.drawLine(const Offset(0, -20), const Offset(0, 20), fleche);
    canvas.drawLine(const Offset(0, 20), const Offset(-7, 11), fleche);
    canvas.drawLine(const Offset(0, 20), const Offset(7, 11), fleche);
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _Rose old) => old.cap != cap;
}

/// Deux petites vagues qui roulent.
class Houle extends StatefulWidget {
  const Houle({super.key});
  @override
  State<Houle> createState() => _HouleState();
}

class _HouleState extends State<Houle> with SingleTickerProviderStateMixin {
  late final AnimationController _a = AnimationController(vsync: this, duration: const Duration(seconds: 2))..repeat();
  @override
  void dispose() {
    _a.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: _a,
    builder: (_, _) => CustomPaint(size: const Size(70, 44), painter: _Vaguelettes(_a.value)),
  );
}

class _Vaguelettes extends CustomPainter {
  final double t;
  _Vaguelettes(this.t);
  @override
  void paint(Canvas canvas, Size s) {
    for (var k = 0; k < 2; k++) {
      final p = Path();
      for (var x = 0.0; x <= s.width; x += 2) {
        final y = s.height * (.4 + k * .3) + 5 * sin((x / s.width * 2 + t * (k == 0 ? 1 : -1)) * 2 * pi);
        x == 0 ? p.moveTo(x, y) : p.lineTo(x, y);
      }
      canvas.drawPath(
        p,
        Paint()
          ..color = Colors.white.withValues(alpha: k == 0 ? .95 : .6)
          ..style = PaintingStyle.stroke
          ..strokeWidth = 3
          ..strokeCap = StrokeCap.round,
      );
    }
  }

  @override
  bool shouldRepaint(covariant _Vaguelettes old) => old.t != t;
}

/// Les icônes du ciel, dessinées et animées : soleil qui tourne, nuage qui dérive, pluie qui tombe.
class IconeCiel extends StatefulWidget {
  final String icone;
  final double taille;
  const IconeCiel(this.icone, {super.key, this.taille = 48});
  @override
  State<IconeCiel> createState() => _IconeCielState();
}

class _IconeCielState extends State<IconeCiel> with SingleTickerProviderStateMixin {
  late final AnimationController _a = AnimationController(vsync: this, duration: const Duration(seconds: 8))..repeat();
  @override
  void dispose() {
    _a.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => RepaintBoundary(
    child: AnimatedBuilder(
      animation: _a,
      builder: (_, _) => CustomPaint(size: Size.square(widget.taille), painter: _Ciel(widget.icone, _a.value)),
    ),
  );
}

class _Ciel extends CustomPainter {
  final String icone;
  final double t;
  _Ciel(this.icone, this.t);

  void _soleil(Canvas c, Offset o, double r) {
    final p = Paint()..color = C.soleil;
    c.drawCircle(o, r, p);
    final rayon = Paint()
      ..color = C.soleil
      ..strokeWidth = r * .22
      ..strokeCap = StrokeCap.round;
    for (var k = 0; k < 8; k++) {
      final a = k * pi / 4 + t * 2 * pi / 4;
      c.drawLine(o + Offset(cos(a), sin(a)) * r * 1.35, o + Offset(cos(a), sin(a)) * r * 1.75, rayon);
    }
  }

  void _nuage(Canvas c, Offset o, double r, Color couleur, {bool ombre = true}) {
    // Une ombre légère d'abord : le nuage blanc reste visible sur une carte blanche
    if (ombre) _nuage(c, o + Offset(0, r * .1), r * 1.06, const Color(0x40053C48), ombre: false);
    final p = Paint()..color = couleur;
    c.drawCircle(o + Offset(-r * .55, r * .1), r * .55, p);
    c.drawCircle(o + Offset(r * .05, -r * .2), r * .72, p);
    c.drawCircle(o + Offset(r * .65, r * .15), r * .5, p);
    c.drawRRect(RRect.fromRectAndRadius(Rect.fromLTRB(o.dx - r * 1.1, o.dy, o.dx + r * 1.15, o.dy + r * .62), Radius.circular(r * .3)), p);
  }

  @override
  void paint(Canvas canvas, Size s) {
    final w = s.width;
    final derive = sin(t * 2 * pi) * w * .04;
    switch (icone) {
      case 'soleil':
        _soleil(canvas, s.center(Offset.zero), w * .22);
      case 'soleil-nuage':
        _soleil(canvas, Offset(w * .38, w * .36), w * .17);
        _nuage(canvas, Offset(w * .55 + derive, w * .58), w * .26, Colors.white);
      case 'nuage':
        _nuage(canvas, Offset(w * .5 + derive, w * .5), w * .3, const Color(0xFFE6EEF0));
      case 'brume':
        for (var k = 0; k < 3; k++) {
          canvas.drawLine(
            Offset(w * .15 + derive * (k.isEven ? 1 : -1), w * (.35 + k * .15)),
            Offset(w * .85 + derive * (k.isEven ? 1 : -1), w * (.35 + k * .15)),
            Paint()
              ..color = Colors.white.withValues(alpha: .85)
              ..strokeWidth = w * .07
              ..strokeCap = StrokeCap.round,
          );
        }
      case 'pluie' || 'orage':
        _nuage(canvas, Offset(w * .5, w * .38), w * .27, const Color(0xFFCFDDE2));
        for (var k = 0; k < 3; k++) {
          final y = w * .62 + ((t * 4 + k * .33) % 1) * w * .3;
          canvas.drawLine(
            Offset(w * (.32 + k * .18), y),
            Offset(w * (.29 + k * .18), y + w * .09),
            Paint()
              ..color = C.info
              ..strokeWidth = w * .045
              ..strokeCap = StrokeCap.round,
          );
        }
        if (icone == 'orage' && (t * 4) % 1 < .15) {
          final eclair = Path()
            ..moveTo(w * .52, w * .55)
            ..lineTo(w * .42, w * .75)
            ..lineTo(w * .52, w * .75)
            ..lineTo(w * .44, w * .95)
            ..lineTo(w * .62, w * .68)
            ..lineTo(w * .52, w * .68)
            ..close();
          canvas.drawPath(eclair, Paint()..color = C.soleil);
        }
      default:
        _soleil(canvas, s.center(Offset.zero), w * .22);
    }
  }

  @override
  bool shouldRepaint(covariant _Ciel old) => old.t != t || old.icone != icone;
}
