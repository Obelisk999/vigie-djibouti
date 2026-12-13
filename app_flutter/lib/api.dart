// La liaison avec le site Vigie Djibouti (interface_web/suivi/api.py), et le compte connecté.
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

class ErreurApi implements Exception {
  final String message;
  final int statut;
  ErreurApi(this.message, [this.statut = 0]);
  @override
  String toString() => message;
}

/// Le compte connecté et ses droits. Les écrans écoutent [compte] pour montrer les bons boutons.
class Session {
  static final compte = ValueNotifier<Map<String, dynamic>?>(null);

  /// Ouvre les onglets : vrai une fois connecté (ou sur un site sans aucun compte, le poste unique du PC).
  static final entree = ValueNotifier<bool>(false);
  static void _porte() => entree.value = jeton != null || !comptesActifs;
  static Map<String, dynamic> droits = const {};
  static bool comptesActifs = true;
  static String? jeton;

  static bool peut(String droit) => droits[droit] == true;

  static String get roleLabel => compte.value?['role_label'] as String? ?? 'Visiteur';

  /// Les réponses du site (accueil, analyses…) disent aussi qui l'on est : on se met à jour au passage.
  static void depuis(Map<String, dynamic>? moi) {
    if (moi == null) return;
    droits = (moi['droits'] as Map?)?.cast<String, dynamic>() ?? const {};
    comptesActifs = moi['comptes_actifs'] != false;
    final c = (moi['compte'] as Map?)?.cast<String, dynamic>();
    if (c == null && jeton != null && comptesActifs) {
      // Jeton refusé (mot de passe changé, compte supprimé) : on l'oublie
      oublier();
    }
    compte.value = c;
    _porte();
  }

  static Future<void> oublier() async {
    jeton = null;
    compte.value = null;
    droits = const {};
    comptesActifs = true;
    _porte();
    final p = await SharedPreferences.getInstance();
    await p.remove('jeton');
  }
}

class Api {
  static const enLigne = 'https://vigie-djibouti.onrender.com';
  static String adresse = enLigne;

  /// L'adresse du site et le jeton de connexion, gardés sur le téléphone.
  static Future<void> charger() async {
    final p = await SharedPreferences.getInstance();
    adresse = p.getString('adresse') ?? enLigne;
    Session.jeton = p.getString('jeton');
    Session._porte();
    // Qui suis-je ? Sans attendre : le site peut dormir une minute
    if (Session.jeton != null) moi().ignore();
  }

  static Future<void> changer(String nouvelle) async {
    adresse = nouvelle.trim().replaceAll(RegExp(r'/+$'), '');
    if (adresse.isEmpty) adresse = enLigne;
    final p = await SharedPreferences.getInstance();
    await p.setString('adresse', adresse);
    await Session.oublier(); // un jeton ne vaut que pour le site qui l'a donné
    moi().ignore(); // un site sans aucun compte laisse entrer
  }

  static Uri _uri(String chemin, [Map<String, String>? params]) => Uri.parse('$adresse$chemin').replace(queryParameters: params);

  static Map<String, String> get _entetes => {
        'Content-Type': 'application/json',
        if (Session.jeton != null) 'Authorization': 'Bearer ${Session.jeton}',
      };

  // Le site gratuit s'endort après 15 minutes sans visite : le premier appel peut prendre une minute.
  static Future<dynamic> _lire(Future<http.Response> Function() appel, {Duration delai = const Duration(seconds: 100)}) async {
    final http.Response r;
    try {
      r = await appel().timeout(delai);
    } on Exception {
      throw ErreurApi('Le site ne répond pas. Vérifiez la connexion, puis réessayez.');
    }
    // Jeton refusé (mot de passe changé, compte supprimé) : retour à la page de connexion
    if (r.statusCode == 401 && Session.jeton != null) await Session.oublier();
    dynamic d;
    try {
      d = jsonDecode(utf8.decode(r.bodyBytes));
    } on FormatException {
      throw ErreurApi('Réponse inattendue du site (${r.statusCode}).', r.statusCode);
    }
    if (d is Map && d['erreur'] != null && r.statusCode >= 400) throw ErreurApi(d['erreur'] as String, r.statusCode);
    if (r.statusCode >= 400) throw ErreurApi('Erreur ${r.statusCode} du site.', r.statusCode);
    if (d is Map && d['moi'] is Map) Session.depuis((d['moi'] as Map).cast<String, dynamic>());
    return d;
  }

  static Future<Map<String, dynamic>> get(String chemin, [Map<String, String>? params]) async =>
      (await _lire(() => http.get(_uri(chemin, params), headers: _entetes))) as Map<String, dynamic>;

  static Future<Map<String, dynamic>> post(String chemin, [Map<String, dynamic> corps = const {}]) async =>
      (await _lire(() => http.post(_uri(chemin), headers: _entetes, body: jsonEncode(corps)))) as Map<String, dynamic>;

  static Future<Map<String, dynamic>> accueil() => get('/api/accueil/');
  static Future<Map<String, dynamic>> capteurs() => get('/api/capteurs/');
  static Future<Map<String, dynamic>> navires() => get('/api/navires/');
  static Future<Map<String, dynamic>> analyses() => get('/api/analyses/');
  static Future<Map<String, dynamic>> analyse(String id) => get('/api/analyses/$id/');
  static Future<Map<String, dynamic>> statut(String id) => get('/api/analyses/$id/statut/');
  static Future<Map<String, dynamic>> epreuve() => get('/api/epreuve/');
  static Future<Map<String, dynamic>> version() => get('/api/version/');
  static Future<Map<String, dynamic>> question(String q) => get('/api/question/', {'q': q});
  static Future<Map<String, dynamic>> lancer(Map<String, dynamic> options) => post('/api/lancer/', options);

  // --- Compte ------------------------------------------------------------------------------
  static Future<void> connexion(String identifiant, String motDePasse) async {
    final r = await post('/api/connexion/', {'identifiant': identifiant, 'mot_de_passe': motDePasse});
    Session.jeton = r['jeton'] as String;
    final p = await SharedPreferences.getInstance();
    await p.setString('jeton', Session.jeton!);
    Session.depuis({'compte': r['compte'], 'droits': r['droits'], 'comptes_actifs': true});
  }

  static Future<void> moi() async => Session.depuis(await get('/api/moi/'));

  // --- Salle de validation -------------------------------------------------------------------
  static Future<Map<String, dynamic>> decider(String id, int numero, String decision) => post('/api/analyses/$id/decider/', {'numero': numero, 'decision': decision});
  static Future<Map<String, dynamic>> signer(String id, List<String> coches, String remarque) => post('/api/analyses/$id/signer/', {'coches': coches, 'remarque': remarque});
  static Future<Map<String, dynamic>> rouvrir(String id) => post('/api/analyses/$id/rouvrir/');
  static Future<Map<String, dynamic>> arreter(String id) => post('/api/analyses/$id/arreter/');
}

// Petits outils pour lire le JSON sans fâcher le typage.
extension Lecture on Map<String, dynamic> {
  Map<String, dynamic>? m(String cle) => this[cle] is Map ? (this[cle] as Map).cast<String, dynamic>() : null;
  List<Map<String, dynamic>> l(String cle) =>
      this[cle] is List ? (this[cle] as List).whereType<Map>().map((e) => e.cast<String, dynamic>()).toList() : const [];
  List<String> textes(String cle) => this[cle] is List ? (this[cle] as List).map((e) => '$e').toList() : const [];
  String t(String cle, [String defaut = '']) => this[cle] == null ? defaut : '${this[cle]}';
  double? n(String cle) => this[cle] is num ? (this[cle] as num).toDouble() : null;
}

/// 12.5 → « 12,5 » : les nombres à la française.
String nb(num? v, {int decimales = 1}) => v == null ? '–' : v.toStringAsFixed(decimales).replaceAll('.', ',');
