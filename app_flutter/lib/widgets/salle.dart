// La salle de validation, dans l'application : trier les faits, contrôler, signer. Les boutons suivent le rôle du compte.
import 'package:flutter/material.dart';

import '../api.dart';
import '../ecrans/connexion.dart';
import '../theme.dart';
import 'commun.dart';

class SalleValidation extends StatefulWidget {
  final String id;
  final Map<String, dynamic> validation;
  final List<Map<String, dynamic>> faits;
  final Future<void> Function() recharger;
  final int rang;
  const SalleValidation({super.key, required this.id, required this.validation, required this.faits, required this.recharger, this.rang = 0});

  @override
  State<SalleValidation> createState() => _SalleValidationState();
}

class _SalleValidationState extends State<SalleValidation> {
  late Map<String, dynamic> v = widget.validation;
  final _coches = <String>{};
  final _remarque = TextEditingController();
  bool _envoi = false;

  @override
  void dispose() {
    _remarque.dispose();
    super.dispose();
  }

  Future<void> _agir(Future<Map<String, dynamic>> Function() action, {bool toutRecharger = false}) async {
    setState(() => _envoi = true);
    try {
      final r = await action();
      if (!mounted) return;
      setState(() => v = r);
      if (toutRecharger) await widget.recharger();
    } on ErreurApi catch (e) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    } finally {
      if (mounted) setState(() => _envoi = false);
    }
  }

  String _qui(Map<String, dynamic> s) => '${s.t('nom')}${s.t('fonction').isEmpty ? '' : ', ${s.t('fonction')}'}';

  @override
  Widget build(BuildContext context) {
    final signature = v.m('signature'), visa = v.m('visa');
    final niveau = v.m('niveau');
    final exige = v.t('niveau_exige', 'vert');
    final decisions = v.m('decisions') ?? {};
    final controle = v.l('controle');
    final toutCoche = _coches.length == controle.length;
    return Bloc(
      intitule: 'Qui valide ? Vous.',
      sous: 'L\'agent propose, un responsable décide. Écartez un fait douteux : le niveau se recalcule aussitôt.',
      icone: Icons.approval_rounded,
      rang: widget.rang,
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        // Le cadran : le score recalculé après le tri
        Row(children: [
          AnimatedSwitcher(
            duration: const Duration(milliseconds: 400),
            transitionBuilder: (c, a) => ScaleTransition(scale: a, child: c),
            child: Container(
              key: ValueKey('${v['score']}'),
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
              decoration: BoxDecoration(color: C.niveau(niveau?.t('code')).withValues(alpha: .15), borderRadius: BorderRadius.circular(16)),
              child: Text(nb(v.n('score')), style: titre(34, couleur: C.niveau(niveau?.t('code')))),
            ),
          ),
          const SizedBox(width: 12),
          Expanded(
            child: Text('Niveau ${niveau?.t('label').toLowerCase() ?? '–'} après le tri.\nSignature exigée : niveau $exige.', style: const TextStyle(color: C.encre2)),
          ),
          if (signature != null) Transform.rotate(angle: -.12, child: const Pastille('VALIDÉ', C.good, plein: true)),
        ]),
        const SizedBox(height: 12),
        if (signature != null)
          _Note(
            Icons.verified_rounded,
            C.good,
            signature.m('visa') != null
                ? '${_qui(signature.m('visa')!)}, puis ${_qui(signature)}, ont validé cette analyse (${signature.t('le')}).'
                : '${_qui(signature)} a validé cette analyse le ${signature.t('le')}.',
          )
        else if (visa != null)
          _Note(Icons.hourglass_top_rounded, C.warning, 'Niveau rouge : ${_qui(visa)} a posé un premier visa le ${visa.t('le')}. Il faut la signature d\'un second validateur.'),
        // Les faits, à accepter ou écarter
        const SizedBox(height: 8),
        for (final f in widget.faits)
          _LigneFait(
            f,
            decisions.t('${f['numero']}'),
            actif: v['peut_decider'] == true && !_envoi,
            choisir: (choix) => _agir(() => Api.decider(widget.id, (f.n('numero') ?? 0).toInt(), decisions.t('${f['numero']}') == choix ? '' : choix)),
          ),
        const SizedBox(height: 10),
        if (v['peut_signer'] == true) ...[
          Text('Contrôle avant signature', style: titre(20)),
          for (final c in controle)
            CheckboxListTile(
              contentPadding: EdgeInsets.zero,
              dense: true,
              value: _coches.contains(c.t('cle')),
              onChanged: (oui) => setState(() => oui == true ? _coches.add(c.t('cle')) : _coches.remove(c.t('cle'))),
              title: Text(c.t('texte')),
            ),
          TextField(controller: _remarque, maxLength: 400, decoration: const InputDecoration(labelText: 'Remarque (facultatif)', border: OutlineInputBorder())),
          Text('Vous signez en tant que ${Session.compte.value?.t('nom') ?? 'poste du projet'}.', style: const TextStyle(color: C.encre2)),
          const SizedBox(height: 10),
          SizedBox(
            width: double.infinity,
            child: FilledButton.icon(
              style: FilledButton.styleFrom(backgroundColor: C.corail, padding: const EdgeInsets.all(16)),
              onPressed: toutCoche && !_envoi
                  ? () => _agir(() => Api.signer(widget.id, _coches.toList(), _remarque.text), toutRecharger: true)
                  : null,
              icon: const Icon(Icons.approval_rounded),
              label: Text(!toutCoche
                  ? 'Encore ${controle.length - _coches.length} point(s) à contrôler'
                  : exige == 'rouge' && visa == null
                      ? 'Poser le premier visa'
                      : 'Tamponner et valider'),
            ),
          ),
        ] else if (signature == null) ...[
          _Note(Icons.lock_outline_rounded, C.neutre, v.t('raison')),
          if (Session.compte.value == null && Session.comptesActifs)
            TextButton.icon(
              onPressed: () async {
                if (await seConnecter(context)) await widget.recharger();
              },
              icon: const Icon(Icons.login_rounded),
              label: const Text('Se connecter'),
            ),
        ],
        if (v['peut_rouvrir'] == true)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: OutlinedButton.icon(
              onPressed: _envoi ? null : () => _agir(() => Api.rouvrir(widget.id), toutRecharger: true),
              icon: const Icon(Icons.lock_open_rounded),
              label: Text(signature != null ? 'Rouvrir l\'analyse' : 'Retirer le visa'),
            ),
          ),
      ]),
    );
  }
}

class _Note extends StatelessWidget {
  final IconData icone;
  final Color couleur;
  final String texte;
  const _Note(this.icone, this.couleur, this.texte);

  @override
  Widget build(BuildContext context) => Container(
        width: double.infinity,
        margin: const EdgeInsets.only(bottom: 8),
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(color: couleur.withValues(alpha: .12), borderRadius: BorderRadius.circular(12)),
        child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Icon(icone, color: couleur, size: 20),
          const SizedBox(width: 8),
          Expanded(child: Text(texte)),
        ]),
      );
}

class _LigneFait extends StatelessWidget {
  final Map<String, dynamic> f;
  final String decision;
  final bool actif;
  final void Function(String) choisir;
  const _LigneFait(this.f, this.decision, {required this.actif, required this.choisir});

  @override
  Widget build(BuildContext context) {
    Widget bouton(String choix, IconData icone, Color couleur, String aide) {
      final pris = decision == choix;
      return Tooltip(
        message: aide,
        child: AnimatedContainer(
          duration: const Duration(milliseconds: 250),
          margin: const EdgeInsets.only(left: 6),
          decoration: BoxDecoration(color: pris ? couleur : couleur.withValues(alpha: .1), shape: BoxShape.circle),
          child: IconButton(
            visualDensity: VisualDensity.compact,
            onPressed: actif ? () => choisir(choix) : null,
            icon: Icon(icone, color: pris ? Colors.white : couleur, size: 20),
          ),
        ),
      );
    }

    return AnimatedOpacity(
      duration: const Duration(milliseconds: 250),
      opacity: decision == 'refuse' ? .5 : 1,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(children: [
          SizedBox(width: 28, child: Text('${f['numero']}'.padLeft(2, '0'), style: mono(12, couleur: C.encre2))),
          Expanded(
            child: Text(
              f.t('titre'),
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(decoration: decision == 'refuse' ? TextDecoration.lineThrough : null, fontWeight: FontWeight.w600),
            ),
          ),
          bouton('accepte', Icons.check_rounded, C.good, 'Accepter ce fait'),
          bouton('refuse', Icons.close_rounded, C.critical, 'Écarter ce fait'),
        ]),
      ),
    );
  }
}
