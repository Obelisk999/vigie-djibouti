// « Demander à la Vigie » : les faits de la dernière analyse qui répondent à une question.
import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';
import '../widgets/commun.dart';

class EcranQuestion extends StatefulWidget {
  const EcranQuestion({super.key});
  @override
  State<EcranQuestion> createState() => _EcranQuestionState();
}

class _EcranQuestionState extends State<EcranQuestion> {
  final _q = TextEditingController();
  bool _cherche = false;
  String? _erreur;
  List<Map<String, dynamic>>? _faits;

  static const exemples = [
    'Que font les pirates ?',
    'Le corridor éthiopien est-il bloqué ?',
    'Y a-t-il des attaques en mer Rouge ?',
    'Les navires évitent-ils le détroit ?',
  ];

  Future<void> _demander([String? texte]) async {
    if (texte != null) _q.text = texte;
    if (_q.text.trim().length < 3) return;
    FocusScope.of(context).unfocus();
    setState(() {
      _cherche = true;
      _erreur = null;
    });
    try {
      final r = await Api.question(_q.text.trim());
      setState(() {
        _erreur = r['erreur'] as String?;
        _faits = r.l('faits');
      });
    } on ErreurApi catch (e) {
      setState(() => _erreur = e.message);
    } finally {
      if (mounted) setState(() => _cherche = false);
    }
  }

  @override
  void dispose() {
    _q.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('Demander à la Vigie')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text(
            'Posez une question en français : la Vigie cherche, parmi les faits de la dernière analyse, ceux qui y répondent.',
            style: TextStyle(color: C.encre2),
          ),
          const SizedBox(height: 14),
          TextField(
            controller: _q,
            textInputAction: TextInputAction.search,
            onSubmitted: (_) => _demander(),
            decoration: InputDecoration(
              hintText: 'Votre question',
              filled: true,
              fillColor: Colors.white,
              border: OutlineInputBorder(borderRadius: BorderRadius.circular(18)),
              suffixIcon: IconButton(
                icon: const Icon(Icons.send_rounded, color: C.lagonFonce),
                onPressed: _demander,
              ),
            ),
          ),
          const SizedBox(height: 10),
          Wrap(
            spacing: 8,
            runSpacing: 6,
            children: [for (final e in exemples) ActionChip(label: Text(e), onPressed: () => _demander(e))],
          ),
          const SizedBox(height: 18),
          if (_cherche) const Chargement(),
          if (!_cherche && _erreur != null)
            Text(
              _erreur!,
              style: const TextStyle(color: C.coque, fontWeight: FontWeight.w600),
            ),
          if (!_cherche && _erreur == null && _faits != null && _faits!.isEmpty) const Text('Aucun fait de la dernière analyse ne répond à cette question.'),
          if (!_cherche && _erreur == null)
            for (final (i, f) in (_faits ?? const <Map<String, dynamic>>[]).indexed)
              Apparition(
                rang: i,
                child: Padding(
                  padding: const EdgeInsets.only(bottom: 10),
                  child: Card(
                    child: Padding(
                      padding: const EdgeInsets.all(14),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(f.t('titre'), style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 15.5)),
                          const SizedBox(height: 8),
                          Wrap(
                            spacing: 6,
                            runSpacing: 6,
                            children: [
                              Pastille(f.t('statut_label', 'Non vérifié'), C.statut(f.t('statut'))),
                              Pastille('${f.t('medias')} médias', C.info),
                              Pastille('proche à ${f.t('proche')} %', C.lagon),
                              Pastille(f.t('date'), C.neutre),
                            ],
                          ),
                          if (f.textes('sources').isNotEmpty)
                            Padding(
                              padding: const EdgeInsets.only(top: 8),
                              child: Text(f.textes('sources').join(' · '), style: mono(11, couleur: C.encre2)),
                            ),
                        ],
                      ),
                    ),
                  ),
                ),
              ),
        ],
      ),
    );
  }
}
