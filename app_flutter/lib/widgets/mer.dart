// La scène du port : ciel, montagnes, houle et porte-conteneurs. Plus le risque monte, plus la mer se creuse.
import 'dart:math';

import 'package:flutter/material.dart';

import '../theme.dart';

class SceneMer extends StatefulWidget {
  final Mer mer;
  final double hauteur;
  final Widget? enfant;
  final bool bateau;
  const SceneMer({super.key, required this.mer, this.hauteur = 300, this.enfant, this.bateau = true});

  @override
  State<SceneMer> createState() => _SceneMerState();
}

class _SceneMerState extends State<SceneMer> with SingleTickerProviderStateMixin {
  // Une horloge qui tourne sans fin : la scène se dessine d'après le temps écoulé.
  late final AnimationController _horloge = AnimationController(vsync: this, duration: const Duration(seconds: 60))..repeat();

  @override
  void dispose() {
    _horloge.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: widget.hauteur,
      child: Stack(
        fit: StackFit.expand,
        children: [
          // Le changement de niveau se fait en fondu
          AnimatedSwitcher(
            duration: const Duration(milliseconds: 900),
            child: RepaintBoundary(
              key: ValueKey(widget.mer),
              // SizedBox.expand : dans l'AnimatedSwitcher, la scène reçoit des contraintes lâches et prendrait sinon une taille nulle
              child: SizedBox.expand(child: CustomPaint(painter: _Peintre(widget.mer, _horloge, widget.bateau))),
            ),
          ),
          if (widget.enfant != null) widget.enfant!,
        ],
      ),
    );
  }
}

class _Peintre extends CustomPainter {
  final Mer mer;
  final Animation<double> horloge;
  final bool bateau;
  _Peintre(this.mer, this.horloge, this.bateau) : super(repaint: horloge);

  double get _t => horloge.value * 60; // secondes

  double _vague(double x, int couche, Size s) {
    final lambda = s.width / (1.2 + couche * .35);
    final phase = couche * 1.7;
    final vitesse = (couche.isEven ? 1 : -1) * (1 + couche * .25) / mer.cadence;
    final amp = mer.houle * (1 - couche * .12);
    return amp * sin(2 * pi * (x / lambda + _t * vitesse) + phase) + amp * .35 * sin(2 * pi * (x / (lambda * .43) - _t * vitesse * 1.6) + phase * 2);
  }

  @override
  void paint(Canvas canvas, Size s) {
    final r = Offset.zero & s;
    // Le ciel
    canvas.drawRect(r, Paint()..shader = LinearGradient(begin: Alignment.topCenter, end: Alignment.bottomCenter, colors: mer.ciel).createShader(r));
    // L'astre, qui respire
    final pulse = 1 + .04 * sin(_t * 1.3);
    final centre = Offset(s.width * .2, s.height * .26);
    canvas.drawCircle(centre, 46 * pulse, Paint()..color = mer.astre.withValues(alpha: .18));
    canvas.drawCircle(centre, 30, Paint()..color = mer.astre);
    // Les montagnes du golfe de Tadjourah
    for (var i = 0; i < 2; i++) {
      final base = s.height * (.55 + i * .04);
      final p = Path()..moveTo(0, base);
      for (var x = 0.0; x <= s.width; x += 8) {
        p.lineTo(x, base - (40 - i * 12) * (.6 + .4 * sin(x / (90 + i * 50) + i * 2)) * (1 - (x / s.width - .55).abs()));
      }
      p
        ..lineTo(s.width, s.height)
        ..lineTo(0, s.height)
        ..close();
      canvas.drawPath(p, Paint()..color = mer.monts[i]);
    }
    // La houle : quatre couches, de la plus lointaine à la plus proche
    for (var c = 0; c < 4; c++) {
      final niveau = s.height * (.60 + c * .095);
      if (c == 2 && bateau) _bateau(canvas, s, niveau);
      final p = Path()..moveTo(0, s.height);
      for (var x = 0.0; x <= s.width + 6; x += 6) {
        p.lineTo(x, niveau + _vague(x, c, s) * (.45 + c * .2));
      }
      p
        ..lineTo(s.width, s.height)
        ..close();
      canvas.drawPath(p, Paint()..color = mer.eaux[c]);
    }
    // Un éclair de temps en temps, par tempête
    if (identical(mer, Mer.rouge)) {
      final cycle = _t % 7;
      if (cycle < .12 || (cycle > .22 && cycle < .3)) canvas.drawRect(r, Paint()..color = Colors.white.withValues(alpha: .22));
    }
  }

  void _bateau(Canvas canvas, Size s, double niveau) {
    final x = s.width * .68 + 10 * sin(_t * .2);
    final amp = .45 + 2 * .2;
    final y = niveau + _vague(x, 2, s) * amp - 6;
    final pente = (_vague(x + 4, 2, s) - _vague(x - 4, 2, s)) * amp / 8;
    final roulis = atan(pente).clamp(-mer.roulis * pi / 180 * 2.5, mer.roulis * pi / 180 * 2.5);
    canvas.save();
    canvas.translate(x, y);
    canvas.rotate(roulis);
    const l = 120.0;
    // La coque
    final coque = Path()
      ..moveTo(-l / 2, -14)
      ..lineTo(l / 2 + 10, -14)
      ..lineTo(l / 2, 6)
      ..lineTo(-l / 2 + 6, 6)
      ..close();
    canvas.drawPath(coque, Paint()..color = C.coque);
    canvas.drawRect(const Rect.fromLTWH(-l / 2, -14, l + 9, 3), Paint()..color = Colors.white.withValues(alpha: .8));
    // Les conteneurs
    const couleurs = [C.lagonFonce, C.soleil, C.corail, C.info, Color(0xFFA8186A), C.lagon];
    for (var i = 0; i < 7; i++) {
      for (var j = 0; j < (i.isEven ? 3 : 2); j++) {
        canvas.drawRRect(
          RRect.fromRectAndRadius(Rect.fromLTWH(-l / 2 + 22 + i * 12.5, -24 - j * 9.5, 11.5, 8.5), const Radius.circular(1.5)),
          Paint()..color = couleurs[(i * 2 + j) % couleurs.length],
        );
      }
    }
    // La passerelle
    canvas.drawRect(const Rect.fromLTWH(-l / 2 + 2, -38, 16, 24), Paint()..color = Colors.white);
    canvas.drawRect(const Rect.fromLTWH(-l / 2 + 4, -35, 12, 4), Paint()..color = C.fond);
    canvas.restore();
  }

  @override
  bool shouldRepaint(covariant _Peintre old) => old.mer != mer;
}
