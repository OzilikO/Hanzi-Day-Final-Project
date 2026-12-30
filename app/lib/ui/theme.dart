import 'package:material_ui/material_ui.dart';

/// The colors of the Figma design: warm paper, ink, and a vermilion seal.
abstract final class HanziColors {
  static const paper = Color(0xFFFAF7F0);
  static const card = Color(0xFFFFFDF8);
  static const ink = Color(0xFF1C1C1C);
  static const muted = Color(0xFF665C52);
  static const line = Color(0xFFE8DED1);
  static const seal = Color(0xFFD9442B);
  static const action = Color(0xFFA73122);
  static const jade = Color(0xFF216850);
  static const amber = Color(0xFF78500D);
  static const jadeSoft = Color(0xFFE8F0E7);
  static const amberSoft = Color(0xFFF8EAD1);
  static const redSoft = Color(0xFFF9E3DB);
}

ThemeData buildTheme() {
  const shape = RoundedRectangleBorder(
    borderRadius: BorderRadius.all(Radius.circular(12)),
  );
  const buttonText = TextStyle(fontSize: 15, fontWeight: FontWeight.w700);
  OutlineInputBorder border(Color color) => OutlineInputBorder(
    borderRadius: BorderRadius.circular(12),
    borderSide: BorderSide(color: color),
  );
  return ThemeData(
    useMaterial3: true,
    scaffoldBackgroundColor: HanziColors.paper,
    colorScheme: ColorScheme.fromSeed(
      seedColor: HanziColors.action,
      primary: HanziColors.action,
      surface: HanziColors.paper,
      onSurface: HanziColors.ink,
      error: HanziColors.action,
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: HanziColors.paper,
      scrolledUnderElevation: 0,
      titleTextStyle: TextStyle(
        fontSize: 18,
        fontWeight: FontWeight.w700,
        color: HanziColors.ink,
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        minimumSize: const Size(64, 50),
        shape: shape,
        textStyle: buttonText,
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        minimumSize: const Size(64, 50),
        shape: shape,
        textStyle: buttonText,
        foregroundColor: HanziColors.ink,
        backgroundColor: HanziColors.card,
        side: const BorderSide(color: HanziColors.line),
      ),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: HanziColors.card,
      border: border(HanziColors.line),
      enabledBorder: border(HanziColors.line),
      focusedBorder: border(HanziColors.action),
    ),
    navigationBarTheme: const NavigationBarThemeData(
      backgroundColor: Color(0xFFFBF7EF),
      indicatorColor: Color(0xFFF3DFD6),
    ),
  );
}
