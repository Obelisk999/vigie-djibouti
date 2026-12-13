// Couleurs, polices et états de la mer : les mêmes que le site (static/suivi/css/base.css).
import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

class C {
  static const sel = Color(0xFFF4F9F7);
  static const ecume = Color(0xFFE0F1EE);
  static const encre = Color(0xFF06262E);
  static const encre2 = Color(0xFF44636A);
  static const lagon = Color(0xFF0AA6A0);
  static const lagonFonce = Color(0xFF056A70);
  static const fond = Color(0xFF053C48);
  static const basalte = Color(0xFF0A1B21);
  static const coque = Color(0xFFC8351B);
  static const corail = Color(0xFFF4562F);
  static const soleil = Color(0xFFFFC22E);
  static const sable = Color(0xFFF3E0AC);
  static const eau = Color(0xFFD5ECF1);
  static const good = Color(0xFF0AAC23);
  static const warning = Color(0xFFFBB315);
  static const serious = Color(0xFFF18A59);
  static const critical = Color(0xFFDC3C3D);
  static const neutre = Color(0xFF8AA1A7);
  static const info = Color(0xFF257DE0);

  /// La couleur d'un niveau de risque (vert, orange, rouge).
  static Color niveau(String? code) => switch (code) {
    'vert' => good,
    'orange' => serious,
    'rouge' => critical,
    _ => neutre,
  };

  /// La couleur d'un statut de vérification.
  static Color statut(String? code) => switch (code) {
    'confirme' => good,
    'partiel' => warning,
    'contradictoire' => critical,
    _ => neutre,
  };
}

/// Le niveau de risque devient un état de la mer : ciel, montagnes, houle.
class Mer {
  final List<Color> ciel;
  final Color astre;
  final List<Color> monts;
  final List<Color> eaux;
  final Color texte;
  final double houle; // hauteur des vagues
  final double cadence; // secondes par cycle
  final double roulis; // degrés de roulis du bateau

  const Mer(this.ciel, this.astre, this.monts, this.eaux, this.texte, this.houle, this.cadence, this.roulis);

  static const brume = Mer(
    [Color(0xFFB3D3DB), Color(0xFFD8E8E8), Color(0xFFF5EFE0)],
    Color(0xFFFFFAF0),
    [Color(0xFFA6C3C9), Color(0xFF86A9B1)],
    [Color(0xFF97C5C9), Color(0xFF69ACB3), Color(0xFF43898F), Color(0xFF246A74)],
    C.encre,
    14,
    15,
    1.2,
  );
  static const vert = Mer(
    [Color(0xFF5FD6E2), Color(0xFFBDF0EA), Color(0xFFFFF0BD)],
    Color(0xFFFFC22E),
    [Color(0xFF7FCBC5), Color(0xFF45A3A3)],
    [Color(0xFF3CCBC3), Color(0xFF16B0AE), Color(0xFF0A8F97), Color(0xFF056A78)],
    C.encre,
    14,
    14,
    1.2,
  );
  static const orange = Mer(
    [Color(0xFF43267A), Color(0xFFE2524A), Color(0xFFFFC163)],
    Color(0xFFFFE39A),
    [Color(0xFFA53A58), Color(0xFF5F2A55)],
    [Color(0xFF2F8F99), Color(0xFF1A6F7E), Color(0xFF0F5365), Color(0xFF083B4B)],
    Colors.white,
    24,
    9,
    3,
  );
  static const rouge = Mer(
    [Color(0xFF14080F), Color(0xFF5C0F1F), Color(0xFFE0381F)],
    Color(0xFFFF7A50),
    [Color(0xFF4A1022), Color(0xFF260A16)],
    [Color(0xFF45606B), Color(0xFF2B4653), Color(0xFF1A323E), Color(0xFF0C2029)],
    Colors.white,
    34,
    5.5,
    6,
  );

  static Mer de(String? code) => switch (code) {
    'vert' => vert,
    'orange' => orange,
    'rouge' => rouge,
    _ => brume,
  };
}

TextStyle titre(double taille, {Color? couleur, FontWeight poids = FontWeight.w800}) =>
    GoogleFonts.bigShouldersDisplay(fontSize: taille, fontWeight: poids, color: couleur, height: 1.0, letterSpacing: .3);

TextStyle mono(double taille, {Color? couleur}) => GoogleFonts.b612Mono(fontSize: taille, color: couleur);

ThemeData theme() {
  final base = ThemeData(
    useMaterial3: true,
    colorScheme: ColorScheme.fromSeed(seedColor: C.lagon, primary: C.lagonFonce, secondary: C.corail, surface: C.sel),
    scaffoldBackgroundColor: C.sel,
  );
  return base.copyWith(
    textTheme: GoogleFonts.bricolageGrotesqueTextTheme(base.textTheme).apply(bodyColor: C.encre, displayColor: C.encre),
    appBarTheme: AppBarTheme(
      backgroundColor: C.sel,
      foregroundColor: C.encre,
      elevation: 0,
      titleTextStyle: titre(26, couleur: C.encre),
    ),
    cardTheme: CardThemeData(
      color: Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(22),
        side: const BorderSide(color: Color(0x2406262E)),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: Colors.white,
      indicatorColor: C.ecume,
      labelTextStyle: WidgetStatePropertyAll(GoogleFonts.bricolageGrotesque(fontSize: 12, fontWeight: FontWeight.w600, color: C.encre)),
    ),
    pageTransitionsTheme: const PageTransitionsTheme(
      builders: {TargetPlatform.android: ZoomPageTransitionsBuilder(), TargetPlatform.windows: ZoomPageTransitionsBuilder()},
    ),
  );
}
