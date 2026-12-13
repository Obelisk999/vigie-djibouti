// La liaison avec le site Vigie Djibouti (interface_web/suivi/api.py).
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:shared_preferences/shared_preferences.dart';

class ErreurApi implements Exception {
  final String message;
  ErreurApi(this.message);
  @override
  String toString() => message;
}

class Api {
  static const enLigne = 'https://vigie-djibouti.onrender.com';
  static String adresse = enLigne;

  /// L'adresse du site, gardée sur le téléphone (réglable : le site en ligne ou le PC du projet).
  static Future<void> charger() async {
    final p = await SharedPreferences.getInstance();
    adresse = p.getString('adresse') ?? enLigne;
  }

  static Future<void> changer(String nouvelle) async {
    adresse = nouvelle.trim().replaceAll(RegExp(r'/+$'), '');
    if (adresse.isEmpty) adresse = enLigne;
    final p = await SharedPreferences.getInstance();
    await p.setString('adresse', adresse);
  }

  static Uri _uri(String chemin, [Map<String, String>? params]) => Uri.parse('$adresse$chemin').replace(queryParameters: params);

  // Le site gratuit s'endort après 15 minutes sans visite : le premier appel peut prendre une minute.
  static Future<dynamic> _lire(Future<http.Response> Function() appel, {Duration delai = const Duration(seconds: 100)}) async {
    final http.Response r;
    try {
      r = await appel().timeout(delai);
    } on Exception {
      throw ErreurApi('Le site ne répond pas. Vérifiez la connexion, puis réessayez.');
    }
    dynamic d;
    try {
      d = jsonDecode(utf8.decode(r.bodyBytes));
    } on FormatException {
      throw ErreurApi('Réponse inattendue du site (${r.statusCode}).');
    }
    if (d is Map && d['erreur'] != null && r.statusCode >= 400) throw ErreurApi(d['erreur'] as String);
    if (r.statusCode >= 400) throw ErreurApi('Erreur ${r.statusCode} du site.');
    return d;
  }

  static Future<Map<String, dynamic>> get(String chemin, [Map<String, String>? params]) async =>
      (await _lire(() => http.get(_uri(chemin, params)))) as Map<String, dynamic>;

  static Future<Map<String, dynamic>> accueil() => get('/api/accueil/');
  static Future<Map<String, dynamic>> capteurs() => get('/api/capteurs/');
  static Future<Map<String, dynamic>> navires() => get('/api/navires/');
  static Future<Map<String, dynamic>> analyses() => get('/api/analyses/');
  static Future<Map<String, dynamic>> analyse(String id) => get('/api/analyses/$id/');
  static Future<Map<String, dynamic>> statut(String id) => get('/api/analyses/$id/statut/');
  static Future<Map<String, dynamic>> epreuve() => get('/api/epreuve/');
  static Future<Map<String, dynamic>> question(String q) => get('/api/question/', {'q': q});

  static Future<Map<String, dynamic>> lancer(Map<String, dynamic> options) async => (await _lire(() => http.post(
        _uri('/api/lancer/'),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode(options),
      ))) as Map<String, dynamic>;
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
