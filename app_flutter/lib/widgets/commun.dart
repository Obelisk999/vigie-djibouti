// Les pièces communes : chargement, erreur, apparitions animées, cartes, pastilles, barres, courbes.
import 'dart:math';

import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../api.dart';
import '../ecrans/connexion.dart';
import '../theme.dart';

/// Charge des données du site et les affiche ; tirer vers le bas recharge.
class Chargeur extends StatefulWidget {
  final Future<Map<String, dynamic>> Function() charger;
  final Widget Function(BuildContext, Map<String, dynamic>, Future<void> Function()) construire;
  const Chargeur({super.key, required this.charger, required this.construire});

  @override
  State<Chargeur> createState() => _ChargeurState();
}

class _ChargeurState extends State<Chargeur> {
  late Future<Map<String, dynamic>> _donnees = widget.charger();

  Future<void> _recharger() async {
    final f = widget.charger();
    setState(() => _donnees = f);
    await f.catchError((_) => <String, dynamic>{});
  }

  @override
  Widget build(BuildContext context) {
    return FutureBuilder<Map<String, dynamic>>(
      future: _donnees,
      builder: (context, snap) {
        Widget corps;
        if (snap.hasError) {
          corps = Erreur(message: '${snap.error}', reessayer: _recharger, connexion: snap.error is ErreurApi && (snap.error as ErreurApi).statut == 401);
        } else if (!snap.hasData) {
          corps = const Chargement();
        } else {
          corps = RefreshIndicator(color: C.lagonFonce, onRefresh: _recharger, child: widget.construire(context, snap.data!, _recharger));
        }
        return AnimatedSwitcher(
          duration: const Duration(milliseconds: 450),
          child: KeyedSubtree(key: ValueKey(snap.connectionState == ConnectionState.done ? snap.hasError : null), child: corps),
        );
      },
    );
  }
}

/// Un petit bateau qui tangue pendant le chargement. Après quelques secondes, on explique l'attente.
class Chargement extends StatefulWidget {
  const Chargement({super.key});
  @override
  State<Chargement> createState() => _ChargementState();
}

class _ChargementState extends State<Chargement> with SingleTickerProviderStateMixin {
  late final AnimationController _a = AnimationController(vsync: this, duration: const Duration(milliseconds: 1600))..repeat(reverse: true);
  bool _long = false;

  @override
  void initState() {
    super.initState();
    Future.delayed(const Duration(seconds: 4), () => mounted ? setState(() => _long = true) : null);
  }

  @override
  void dispose() {
    _a.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            AnimatedBuilder(
              animation: _a,
              builder: (_, _) => Transform.translate(
                offset: Offset(0, 6 * sin(_a.value * pi)),
                child: Transform.rotate(
                  angle: .12 * (_a.value - .5),
                  child: const Icon(Icons.directions_boat_filled, size: 64, color: C.lagonFonce),
                ),
              ),
            ),
            const SizedBox(height: 18),
            Text('La vigie scrute l\'horizon…', style: titre(24, couleur: C.encre)),
            AnimatedSize(
              duration: const Duration(milliseconds: 400),
              child: _long
                  ? const Padding(
                      padding: EdgeInsets.only(top: 10),
                      child: Text(
                        'Le site en ligne se réveille après une pause : la première visite peut prendre une minute.',
                        textAlign: TextAlign.center,
                        style: TextStyle(color: C.encre2),
                      ),
                    )
                  : const SizedBox(width: 260),
            ),
          ],
        ),
      ),
    );
  }
}

class Erreur extends StatelessWidget {
  final String message;
  final VoidCallback reessayer;
  final bool connexion;
  const Erreur({super.key, required this.message, required this.reessayer, this.connexion = false});

  @override
  Widget build(BuildContext context) {
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(32),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(connexion ? Icons.lock_rounded : Icons.cloud_off_rounded, size: 56, color: C.coque),
            const SizedBox(height: 12),
            Text(connexion ? 'Site réservé à l\'équipage' : 'Pas de liaison avec le port', style: titre(26)),
            const SizedBox(height: 8),
            Text(
              message,
              textAlign: TextAlign.center,
              style: const TextStyle(color: C.encre2),
            ),
            const SizedBox(height: 18),
            if (connexion)
              FilledButton.icon(
                onPressed: () async {
                  if (await seConnecter(context)) reessayer();
                },
                icon: const Icon(Icons.login_rounded),
                label: const Text('Se connecter'),
              )
            else
              FilledButton.icon(onPressed: reessayer, icon: const Icon(Icons.refresh), label: const Text('Réessayer')),
          ],
        ),
      ),
    );
  }
}

/// Apparition en fondu et glissé, décalée selon le rang : les cartes arrivent l'une après l'autre.
class Apparition extends StatelessWidget {
  final int rang;
  final Widget child;
  const Apparition({super.key, this.rang = 0, required this.child});

  @override
  Widget build(BuildContext context) {
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: Duration(milliseconds: 520 + 90 * min(rang, 8)),
      curve: Curves.easeOutCubic,
      builder: (_, v, enfant) {
        final retard = (min(rang, 8) * 90) / (520 + 90 * min(rang, 8));
        final p = ((v - retard) / (1 - retard)).clamp(0.0, 1.0);
        return Opacity(
          opacity: p,
          child: Transform.translate(offset: Offset(0, 28 * (1 - p)), child: enfant),
        );
      },
      child: child,
    );
  }
}

/// Une carte avec un titre en gros caractères.
class Bloc extends StatelessWidget {
  final String intitule;
  final String? sous;
  final IconData? icone;
  final Widget child;
  final int rang;
  const Bloc({super.key, required this.intitule, this.sous, this.icone, required this.child, this.rang = 0});

  @override
  Widget build(BuildContext context) {
    return Apparition(
      rang: rang,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
        child: Card(
          child: Padding(
            padding: const EdgeInsets.all(18),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    if (icone != null) ...[
                      Container(
                        padding: const EdgeInsets.all(8),
                        decoration: const BoxDecoration(color: C.ecume, shape: BoxShape.circle),
                        child: Icon(icone, size: 20, color: C.lagonFonce),
                      ),
                      const SizedBox(width: 10),
                    ],
                    Expanded(child: Text(intitule, style: titre(24))),
                  ],
                ),
                if (sous != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Text(sous!, style: const TextStyle(color: C.encre2)),
                  ),
                const SizedBox(height: 14),
                child,
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class Pastille extends StatelessWidget {
  final String texte;
  final Color couleur;
  final bool plein;
  const Pastille(this.texte, this.couleur, {super.key, this.plein = false});

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
      decoration: BoxDecoration(
        color: plein ? couleur : couleur.withValues(alpha: .14),
        borderRadius: BorderRadius.circular(99),
        border: Border.all(color: couleur.withValues(alpha: .5)),
      ),
      child: Text(
        texte,
        style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: plein ? Colors.white : Color.lerp(couleur, C.encre, .45)),
      ),
    );
  }
}

/// Une barre qui se remplit à l'arrivée.
class Barre extends StatelessWidget {
  final double valeur; // 0 à 1
  final Color couleur;
  final double epaisseur;
  const Barre(this.valeur, this.couleur, {super.key, this.epaisseur = 10});

  @override
  Widget build(BuildContext context) {
    return ClipRRect(
      borderRadius: BorderRadius.circular(99),
      child: Container(
        height: epaisseur,
        color: C.ecume,
        alignment: Alignment.centerLeft,
        child: TweenAnimationBuilder<double>(
          tween: Tween(begin: 0, end: valeur.clamp(0, 1)),
          duration: const Duration(milliseconds: 1100),
          curve: Curves.easeOutCubic,
          builder: (_, v, _) => FractionallySizedBox(
            widthFactor: max(v, .015),
            child: Container(color: couleur),
          ),
        ),
      ),
    );
  }
}

/// Un nombre qui défile jusqu'à sa valeur.
class Compteur extends StatelessWidget {
  final double valeur;
  final TextStyle style;
  final int decimales;
  final String suffixe;
  const Compteur(this.valeur, {super.key, required this.style, this.decimales = 0, this.suffixe = ''});

  @override
  Widget build(BuildContext context) {
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: valeur),
      duration: const Duration(milliseconds: 1400),
      curve: Curves.easeOutCubic,
      builder: (_, v, _) => Text('${nb(v, decimales: decimales)}$suffixe', style: style),
    );
  }
}

/// Une petite courbe : les dernières semaines de trafic, tracée de gauche à droite.
class Courbe extends StatelessWidget {
  final List<double> valeurs;
  final Color couleur;
  final double? reference;
  final double hauteur;
  const Courbe(this.valeurs, {super.key, this.couleur = C.lagonFonce, this.reference, this.hauteur = 56});

  @override
  Widget build(BuildContext context) {
    return TweenAnimationBuilder<double>(
      tween: Tween(begin: 0, end: 1),
      duration: const Duration(milliseconds: 1300),
      curve: Curves.easeInOutCubic,
      builder: (_, p, _) => SizedBox(
        height: hauteur,
        width: double.infinity,
        child: CustomPaint(painter: _Courbe(valeurs, couleur, reference, p)),
      ),
    );
  }
}

class _Courbe extends CustomPainter {
  final List<double> v;
  final Color couleur;
  final double? ref;
  final double progres;
  _Courbe(this.v, this.couleur, this.ref, this.progres);

  @override
  void paint(Canvas canvas, Size s) {
    if (v.length < 2) return;
    final tous = [...v, ?ref];
    var mini = tous.reduce(min), maxi = tous.reduce(max);
    if (maxi - mini < 1e-6) {
      maxi += 1;
      mini -= 1;
    }
    Offset pt(int i) => Offset(i * s.width / (v.length - 1), s.height - 4 - (v[i] - mini) / (maxi - mini) * (s.height - 8));
    if (ref != null) {
      final y = s.height - 4 - (ref! - mini) / (maxi - mini) * (s.height - 8);
      for (var x = 0.0; x < s.width; x += 8) {
        canvas.drawLine(
          Offset(x, y),
          Offset(x + 4, y),
          Paint()
            ..color = C.encre2.withValues(alpha: .5)
            ..strokeWidth = 1.2,
        );
      }
    }
    final n = max(2, (v.length * progres).ceil());
    final ligne = Path()..moveTo(pt(0).dx, pt(0).dy);
    for (var i = 1; i < n; i++) {
      ligne.lineTo(pt(i).dx, pt(i).dy);
    }
    final aire = Path.from(ligne)
      ..lineTo(pt(n - 1).dx, s.height)
      ..lineTo(0, s.height)
      ..close();
    canvas.drawPath(aire, Paint()..color = couleur.withValues(alpha: .12));
    canvas.drawPath(
      ligne,
      Paint()
        ..color = couleur
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.4
        ..strokeJoin = StrokeJoin.round,
    );
    canvas.drawCircle(pt(n - 1), 4, Paint()..color = couleur);
  }

  @override
  bool shouldRepaint(covariant _Courbe old) => old.progres != progres || old.v != v;
}

Future<void> ouvrir(BuildContext context, String url) async {
  final ok = await launchUrl(Uri.parse(url), mode: LaunchMode.externalApplication);
  if (!ok && context.mounted) {
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Impossible d\'ouvrir $url')));
  }
}

/// Le gros titre d'un écran, posé sur la mer.
class Entete extends StatelessWidget {
  final String surtitre;
  final String intitule;
  final Color couleur;
  const Entete(this.surtitre, this.intitule, {super.key, required this.couleur});

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(surtitre.toUpperCase(), style: mono(12, couleur: couleur.withValues(alpha: .85))),
        const SizedBox(height: 4),
        Text(intitule, style: titre(46, couleur: couleur)),
      ],
    );
  }
}
