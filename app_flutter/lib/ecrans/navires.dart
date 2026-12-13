// Les navires au port en ce moment, et ceux qu'on attend.
import 'package:flutter/material.dart';

import '../api.dart';
import '../theme.dart';
import '../widgets/commun.dart';

const familles = {
  'conteneurs': ('Porte-conteneurs', Icons.view_in_ar_rounded, C.lagonFonce),
  'vrac': ('Vraquiers', Icons.grain_rounded, Color(0xFFB8862E)),
  'petrole': ('Pétroliers', Icons.local_gas_station_rounded, C.coque),
  'roulier': ('Rouliers', Icons.directions_car_rounded, C.info),
  'divers': ('Cargos', Icons.inventory_2_rounded, Color(0xFFA8186A)),
  'autre': ('Autres navires', Icons.sailing_rounded, C.neutre),
};

class EcranNavires extends StatelessWidget {
  const EcranNavires({super.key});

  @override
  Widget build(BuildContext context) {
    return Chargeur(
      charger: Api.navires,
      construire: (context, n, _) {
        final presents = n.l('presents');
        final parFamille = <String, List<Map<String, dynamic>>>{};
        for (final p in presents) {
          parFamille.putIfAbsent(familles.containsKey(p.t('famille')) ? p.t('famille') : 'autre', () => []).add(p);
        }
        final attendus = [...n.l('annonces'), ...n.l('attendus')];
        return ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: EdgeInsets.only(top: MediaQuery.paddingOf(context).top + 12, bottom: 24),
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(20, 0, 20, 14),
              child: Entete('Port de Djibouti · relevé du ${n.t('releve')}', 'Les navires à quai', couleur: C.encre),
            ),
            Apparition(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
                child: Container(
                  padding: const EdgeInsets.all(20),
                  decoration: BoxDecoration(color: C.fond, borderRadius: BorderRadius.circular(26)),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        crossAxisAlignment: CrossAxisAlignment.end,
                        children: [
                          Compteur(n.n('total') ?? 0, style: titre(80, couleur: C.soleil)),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Padding(
                              padding: const EdgeInsets.only(bottom: 12),
                              child: Text(
                                'navires au port en ce moment',
                                style: titre(24, couleur: Colors.white, poids: FontWeight.w600),
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 10),
                      // Un petit bateau par navire, qui arrive à son tour
                      Wrap(
                        spacing: 4,
                        runSpacing: 4,
                        children: [
                          for (var i = 0; i < (n.n('total') ?? 0).toInt(); i++)
                            Apparition(
                              rang: i,
                              child: Icon(
                                i < presents.length ? (familles[presents[i].t('famille')]?.$2 ?? Icons.directions_boat_rounded) : Icons.directions_boat_rounded,
                                color: i < presents.length ? Colors.white : Colors.white38,
                                size: 24,
                              ),
                            ),
                        ],
                      ),
                      if ((n.n('sans_nom') ?? 0) > 0)
                        Padding(
                          padding: const EdgeInsets.only(top: 10),
                          child: Text('Dont ${n.t('sans_nom')} sans nom publié (en gris).', style: const TextStyle(color: Colors.white70)),
                        ),
                      if (n['ancien'] == true)
                        const Padding(
                          padding: EdgeInsets.only(top: 8),
                          child: Text('Relevé ancien : la source ne répond pas, voici le dernier relevé connu.', style: TextStyle(color: C.sable)),
                        ),
                    ],
                  ),
                ),
              ),
            ),
            for (final (i, e) in parFamille.entries.indexed)
              Bloc(
                intitule: '${familles[e.key]!.$1} (${e.value.length})',
                icone: familles[e.key]!.$2,
                rang: i + 1,
                child: Column(
                  children: [
                    for (final p in e.value)
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: CircleAvatar(
                          backgroundColor: familles[e.key]!.$3.withValues(alpha: .14),
                          child: Icon(familles[e.key]!.$2, color: familles[e.key]!.$3),
                        ),
                        title: Text(p.t('nom'), style: const TextStyle(fontWeight: FontWeight.w700)),
                        subtitle: Text([p.t('type'), p.t('depuis'), if (p.t('compagnie').isNotEmpty) p.t('compagnie')].join(' · ')),
                        trailing: p['sgtd'] == true ? const Tooltip(message: 'Terminal à conteneurs de Doraleh', child: Pastille('Doraleh', C.lagon)) : null,
                      ),
                  ],
                ),
              ),
            if (attendus.isNotEmpty)
              Bloc(
                intitule: 'Attendus à Doraleh',
                icone: Icons.schedule_rounded,
                rang: parFamille.length + 1,
                child: Column(
                  children: [
                    for (final a in attendus)
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        leading: const Icon(Icons.east_rounded, color: C.lagonFonce),
                        title: Text(a.t('nom'), style: const TextStyle(fontWeight: FontWeight.w700)),
                        subtitle: Text([a.t('quand'), if (a.t('compagnie').isNotEmpty) a.t('compagnie')].join(' · ')),
                      ),
                  ],
                ),
              ),
          ],
        );
      },
    );
  }
}
