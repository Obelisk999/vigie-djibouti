import 'package:flutter_test/flutter_test.dart';
import 'package:vigie_djibouti/api.dart';
import 'package:vigie_djibouti/theme.dart';

void main() {
  test('les nombres à la française', () {
    expect(nb(12.54), '12,5');
    expect(nb(null), '–');
    expect(nb(3, decimales: 0), '3');
  });

  test('lecture du JSON du site', () {
    final d = <String, dynamic>{'meteo': {'mer': 'rouge'}, 'faits': [{'titre': 'x'}], 'score': 71.8, 'liste': ['a', 1]};
    expect(d.m('meteo')!.t('mer'), 'rouge');
    expect(d.l('faits').single.t('titre'), 'x');
    expect(d.n('score'), 71.8);
    expect(d.textes('liste'), ['a', '1']);
    expect(d.t('absent', 'rien'), 'rien');
  });

  test('chaque niveau a sa mer', () {
    expect(Mer.de('rouge'), Mer.rouge);
    expect(Mer.de(null), Mer.brume);
    expect(C.niveau('vert'), C.good);
  });
}
