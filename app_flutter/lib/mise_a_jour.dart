// Les mises à jour : le site publie la dernière version (/api/version/) ; si elle est plus récente, on propose de l'installer.
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import 'api.dart';
import 'theme.dart';
import 'version.dart';

/// Vérifie s'il existe une version plus récente. [discret] : ne dit rien quand l'application est à jour ou que le site ne répond pas.
Future<void> verifierMiseAJour(BuildContext context, {bool discret = true}) async {
  if (kIsWeb) return; // la version navigateur est toujours la dernière
  Map<String, dynamic> v;
  try {
    v = await Api.version();
  } on ErreurApi catch (e) {
    if (!discret && context.mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(e.message)));
    return;
  }
  if (!context.mounted) return;
  final numero = (v.n('numero') ?? 0).toInt();
  if (numero <= numeroApp) {
    if (!discret) ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('L\'application est à jour.')));
    return;
  }
  await showDialog(
    context: context,
    builder: (c) => AlertDialog(
      icon: const Icon(Icons.system_update_rounded, color: C.corail, size: 40),
      title: Text('Nouvelle version ${v.t('version')}', style: titre(28)),
      content: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('Vous avez la version $versionApp.', style: const TextStyle(color: C.encre2)),
        if (v.t('notes').isNotEmpty) ...[const SizedBox(height: 10), Text(v.t('notes'))],
        const SizedBox(height: 10),
        Text('Le téléchargement (${v.t('taille')}) s\'ouvre dans le navigateur : touchez le fichier pour installer par-dessus. '
            'Vos réglages et votre connexion sont gardés.', style: const TextStyle(fontSize: 13, color: C.encre2)),
      ]),
      actions: [
        TextButton(onPressed: () => Navigator.pop(c), child: const Text('Plus tard')),
        FilledButton.icon(
          style: FilledButton.styleFrom(backgroundColor: C.corail),
          onPressed: () {
            Navigator.pop(c);
            launchUrl(Uri.parse(v.t('apk')), mode: LaunchMode.externalApplication);
          },
          icon: const Icon(Icons.download_rounded),
          label: const Text('Mettre à jour'),
        ),
      ],
    ),
  );
}
