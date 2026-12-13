// Réglages : l'adresse du site lu par l'application (en ligne, ou le PC du projet sur le même réseau).
import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';

class EcranReglages extends StatefulWidget {
  const EcranReglages({super.key});
  @override
  State<EcranReglages> createState() => _EcranReglagesState();
}

class _EcranReglagesState extends State<EcranReglages> {
  late final _adresse = TextEditingController(text: Api.adresse);

  @override
  void dispose() {
    _adresse.dispose();
    super.dispose();
  }

  Future<void> _garder(String a) async {
    await Api.changer(a);
    _adresse.text = Api.adresse;
    if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('L\'application lit maintenant ${Api.adresse}')));
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Réglages')),
      body: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          Text('Le site lu par l\'application', style: titre(24)),
          const SizedBox(height: 8),
          const Text(
            'Par défaut, le site en ligne. Pour lire le site lancé sur le PC du projet, donnez son adresse sur le réseau local, '
            'par exemple http://192.168.1.20:8000 (le site doit alors être lancé avec runserver 0.0.0.0:8000).',
            style: TextStyle(color: C.encre2),
          ),
          const SizedBox(height: 14),
          TextField(
            controller: _adresse,
            keyboardType: TextInputType.url,
            decoration: const InputDecoration(border: OutlineInputBorder(), labelText: 'Adresse'),
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 10,
            runSpacing: 10,
            children: [
              FilledButton(onPressed: () => _garder(_adresse.text), child: const Text('Enregistrer')),
              OutlinedButton(onPressed: () => _garder(Api.enLigne), child: const Text('Revenir au site en ligne')),
            ],
          ),
          const SizedBox(height: 30),
          Text('À propos', style: titre(24)),
          const SizedBox(height: 8),
          const Text(
            'Vigie Djibouti suit l\'état du port de Djibouti à partir de l\'actualité : un agent IA lit la presse en quatre langues, '
            'vérifie chaque fait auprès de plusieurs médias indépendants, compte les navires et calcule un niveau de risque.\n\n'
            'Projet de Master 2 IA et modélisation des données, Université de Djibouti : Abdourazak Houssein et Kenedid Yacin Boulaleh.',
          ),
        ],
      ),
    );
  }
}
