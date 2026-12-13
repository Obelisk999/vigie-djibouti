// La connexion : sur fond de mer, une carte d'embarquement. Chaque rôle voit ensuite les boutons qui lui reviennent.
import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';
import '../widgets/commun.dart';
import '../widgets/mer.dart';
import 'reglages.dart';

/// Ouvre l'écran de connexion ; renvoie true si l'on s'est connecté.
Future<bool> seConnecter(BuildContext context) async =>
    await Navigator.push<bool>(context, MaterialPageRoute(fullscreenDialog: true, builder: (_) => const EcranConnexion())) ?? false;

/// Le compte connecté (ou l'invitation à se connecter), à ouvrir depuis l'accueil.
Future<void> montrerCompte(BuildContext context) async {
  if (Session.compte.value == null) {
    await seConnecter(context);
    return;
  }
  final c = Session.compte.value!;
  await showModalBottomSheet(
    context: context,
    showDragHandle: true,
    backgroundColor: Colors.white,
    builder: (context) => Padding(
      padding: const EdgeInsets.fromLTRB(24, 0, 24, 30),
      child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        Row(children: [
          CircleAvatar(radius: 26, backgroundColor: C.fond, child: Icon(iconeRole(c.t('role')), color: C.soleil)),
          const SizedBox(width: 14),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(c.t('nom'), style: titre(28)),
              Text('${c.t('role_label')} · ${c.t('fonction')}', style: const TextStyle(color: C.encre2)),
            ]),
          ),
        ]),
        const SizedBox(height: 16),
        Text('Ce que vous pouvez faire', style: titre(20)),
        const SizedBox(height: 6),
        for (final (droit, texte) in const [
          ('lancer', 'Lancer et arrêter une analyse'),
          ('decider', 'Accepter ou écarter les faits'),
          ('signer_vert', 'Valider un niveau vert'),
          ('signer_orange', 'Valider un niveau orange'),
          ('signer_rouge', 'Valider un niveau rouge (avec un second validateur)'),
        ])
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 3),
            child: Row(children: [
              Icon(Session.peut(droit) ? Icons.check_circle_rounded : Icons.remove_circle_outline_rounded, size: 20, color: Session.peut(droit) ? C.good : C.neutre),
              const SizedBox(width: 8),
              Text(texte, style: TextStyle(color: Session.peut(droit) ? C.encre : C.neutre)),
            ]),
          ),
        const SizedBox(height: 18),
        OutlinedButton.icon(
          onPressed: () {
            Navigator.pop(context);
            Session.oublier(); // l'application revient à la page de connexion
          },
          icon: const Icon(Icons.logout_rounded),
          label: const Text('Se déconnecter'),
        ),
      ]),
    ),
  );
}

IconData iconeRole(String role) => switch (role) {
      'officier' => Icons.support_agent_rounded,
      'validateur' => Icons.verified_user_rounded,
      'admin' => Icons.admin_panel_settings_rounded,
      _ => Icons.visibility_rounded,
    };

class EcranConnexion extends StatefulWidget {
  /// Obligatoire : la porte d'entrée de l'application, sans « continuer sans compte ».
  final bool obligatoire;
  const EcranConnexion({super.key, this.obligatoire = false});
  @override
  State<EcranConnexion> createState() => _EcranConnexionState();
}

class _EcranConnexionState extends State<EcranConnexion> {
  final _id = TextEditingController(), _mdp = TextEditingController();
  bool _envoi = false, _voir = false;
  String? _erreur;

  @override
  void initState() {
    super.initState();
    // Un site sans aucun compte (le PC du projet seul) laisse entrer : Api.moi met alors Session.entree à vrai.
    if (widget.obligatoire) Api.moi().catchError((_) {});
  }

  @override
  void dispose() {
    _id.dispose();
    _mdp.dispose();
    super.dispose();
  }

  Future<void> _entrer() async {
    if (_id.text.trim().isEmpty || _mdp.text.isEmpty) return;
    setState(() {
      _envoi = true;
      _erreur = null;
    });
    try {
      await Api.connexion(_id.text.trim(), _mdp.text);
      if (!mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('Bienvenue à bord, ${Session.compte.value?.t('nom')}.')));
      if (!widget.obligatoire) Navigator.pop(context, true);
    } on ErreurApi catch (e) {
      setState(() {
        _erreur = e.message;
        _envoi = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Mer.brume.eaux[3],
      body: Stack(children: [
        const Positioned.fill(child: SceneMer(mer: Mer.brume, hauteur: double.infinity)),
        SafeArea(
          child: Align(
            alignment: Alignment.topLeft,
            child: widget.obligatoire
                ? IconButton(
                    tooltip: 'Adresse du site',
                    icon: const Icon(Icons.tune_rounded, color: C.encre),
                    onPressed: () => Navigator.push(context, MaterialPageRoute(builder: (_) => const EcranReglages())),
                  )
                : CloseButton(color: C.encre, onPressed: () => Navigator.pop(context, false)),
          ),
        ),
        Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(20),
            child: Apparition(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 420),
                child: Card(
                  elevation: 12,
                  shadowColor: C.fond.withValues(alpha: .3),
                  child: Padding(
                    padding: const EdgeInsets.all(24),
                    child: AutofillGroup(
                      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                        Row(children: [
                          Image.asset('assets/logo.png', width: 46, semanticLabel: 'Vigie Djibouti'),
                          const SizedBox(width: 12),
                          Expanded(child: Text('SALLE DE VEILLE DU PORT', style: mono(11.5, couleur: C.lagonFonce))),
                        ]),
                        const SizedBox(height: 6),
                        Text('Montez à bord', style: titre(44)),
                        const SizedBox(height: 8),
                        const Text('Officier de permanence, commandant de port, agent de sûreté ou lecteur : chacun voit les boutons de son rôle.',
                            style: TextStyle(color: C.encre2)),
                        const SizedBox(height: 18),
                        TextField(
                          controller: _id,
                          autofillHints: const [AutofillHints.username],
                          textInputAction: TextInputAction.next,
                          decoration: const InputDecoration(labelText: 'Identifiant', border: OutlineInputBorder(), prefixIcon: Icon(Icons.badge_rounded)),
                        ),
                        const SizedBox(height: 12),
                        TextField(
                          controller: _mdp,
                          obscureText: !_voir,
                          autofillHints: const [AutofillHints.password],
                          onSubmitted: (_) => _entrer(),
                          decoration: InputDecoration(
                            labelText: 'Mot de passe',
                            border: const OutlineInputBorder(),
                            prefixIcon: const Icon(Icons.key_rounded),
                            suffixIcon: IconButton(
                              tooltip: _voir ? 'Cacher' : 'Afficher',
                              icon: Icon(_voir ? Icons.visibility_off_rounded : Icons.visibility_rounded),
                              onPressed: () => setState(() => _voir = !_voir),
                            ),
                          ),
                        ),
                        AnimatedSize(
                          duration: const Duration(milliseconds: 250),
                          child: _erreur == null
                              ? const SizedBox(width: double.infinity)
                              : Padding(
                                  padding: const EdgeInsets.only(top: 12),
                                  child: Text(_erreur!, style: const TextStyle(color: C.critical, fontWeight: FontWeight.w600)),
                                ),
                        ),
                        const SizedBox(height: 18),
                        FilledButton.icon(
                          style: FilledButton.styleFrom(backgroundColor: C.corail, padding: const EdgeInsets.all(16)),
                          onPressed: _envoi ? null : _entrer,
                          icon: _envoi
                              ? const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                              : const Icon(Icons.login_rounded),
                          label: Text(_envoi ? 'Vérification…' : 'Se connecter'),
                        ),
                        if (widget.obligatoire)
                          const Padding(
                            padding: EdgeInsets.only(top: 12),
                            child: Text('Accès réservé à l\'équipage du port. Pas de compte ? Demandez-le à l\'administrateur.',
                                textAlign: TextAlign.center, style: TextStyle(color: C.encre2, fontSize: 13)),
                          )
                        else
                          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Plus tard')),
                      ]),
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ]),
    );
  }
}
