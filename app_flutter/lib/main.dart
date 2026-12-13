// Vigie Djibouti, l'application : l'état du port de Djibouti à partir de l'actualité.
// Elle lit le site Vigie Djibouti (interface_web) par son API : /api/accueil/, /api/capteurs/, /api/navires/…
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'api.dart';
import 'ecrans/analyses.dart';
import 'ecrans/connexion.dart';
import 'ecrans/epreuve.dart';
import 'ecrans/meteo.dart';
import 'ecrans/navires.dart';
import 'ecrans/port.dart';
import 'mise_a_jour.dart';
import 'theme.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await Api.charger();
  SystemChrome.setSystemUIOverlayStyle(const SystemUiOverlayStyle(statusBarColor: Colors.transparent));
  runApp(const Vigie());
}

final _navigateur = GlobalKey<NavigatorState>();

class Vigie extends StatefulWidget {
  const Vigie({super.key});
  @override
  State<Vigie> createState() => _VigieState();
}

/// La connexion d'abord : tant qu'on n'est pas à bord, l'application ne montre que la page de connexion.
class _VigieState extends State<Vigie> {
  @override
  void initState() {
    super.initState();
    Session.entree.addListener(_porte);
    // Une nouvelle version ? On regarde une fois, au lancement (le site peut mettre une minute à se réveiller).
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final c = _navigateur.currentContext;
      if (c != null) verifierMiseAJour(c);
    });
  }

  @override
  void dispose() {
    Session.entree.removeListener(_porte);
    super.dispose();
  }

  // Déconnecté (ou jeton refusé) : on referme tous les écrans ouverts par-dessus.
  void _porte() {
    if (!Session.entree.value) _navigateur.currentState?.popUntil((r) => r.isFirst);
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Vigie Djibouti',
      debugShowCheckedModeBanner: false,
      theme: theme(),
      navigatorKey: _navigateur,
      home: ValueListenableBuilder(
        valueListenable: Session.entree,
        builder: (context, dedans, _) => AnimatedSwitcher(
          duration: const Duration(milliseconds: 500),
          child: dedans ? const Navigation(key: ValueKey('bord')) : const EcranConnexion(key: ValueKey('porte'), obligatoire: true),
        ),
      ),
    );
  }
}

class Navigation extends StatefulWidget {
  const Navigation({super.key});
  @override
  State<Navigation> createState() => _NavigationState();
}

class _NavigationState extends State<Navigation> {
  // Sur la version web, ?onglet=2 ouvre directement un onglet (pratique pour une démonstration)
  int _onglet = (int.tryParse(Uri.base.queryParameters['onglet'] ?? '') ?? 0).clamp(0, 4);
  // Chaque onglet est construit à sa première visite, puis gardé.
  late final _vus = <int>{_onglet};

  static const _ecrans = [EcranPort(), EcranMeteo(), EcranNavires(), EcranAnalyses(), EcranEpreuve()];

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: Stack(
        children: [
          for (var i = 0; i < _ecrans.length; i++)
            if (_vus.contains(i))
              AnimatedOpacity(
                opacity: _onglet == i ? 1 : 0,
                duration: const Duration(milliseconds: 280),
                child: IgnorePointer(
                  ignoring: _onglet != i,
                  child: TickerMode(enabled: _onglet == i, child: _ecrans[i]),
                ),
              ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _onglet,
        onDestinationSelected: (i) => setState(() {
          _onglet = i;
          _vus.add(i);
        }),
        destinations: const [
          NavigationDestination(icon: Icon(Icons.anchor_outlined), selectedIcon: Icon(Icons.anchor), label: 'Le port'),
          NavigationDestination(icon: Icon(Icons.wb_sunny_outlined), selectedIcon: Icon(Icons.wb_sunny), label: 'Météo'),
          NavigationDestination(icon: Icon(Icons.directions_boat_outlined), selectedIcon: Icon(Icons.directions_boat), label: 'Navires'),
          NavigationDestination(icon: Icon(Icons.fact_check_outlined), selectedIcon: Icon(Icons.fact_check), label: 'Analyses'),
          NavigationDestination(icon: Icon(Icons.history_outlined), selectedIcon: Icon(Icons.history), label: 'Épreuve'),
        ],
      ),
    );
  }
}
