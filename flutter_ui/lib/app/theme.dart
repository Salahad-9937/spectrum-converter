import 'package:flutter/material.dart';

abstract final class SpectrumTheme {
  static const accent = Color(0xFF2878B8);
  static const canvas = Color(0xFFF1F4F7);
  static const border = Color(0xFFCAD4DE);
  static const text = Color(0xFF202830);
  static const secondary = Color(0xFF596775);
  static const success = Color(0xFF27845B);
  static const warning = Color(0xFFB7791F);
  static const error = Color(0xFFC34444);

  static ThemeData get light => ThemeData(
        useMaterial3: true,
        brightness: Brightness.light,
        scaffoldBackgroundColor: canvas,
        colorScheme: ColorScheme.fromSeed(seedColor: accent, brightness: Brightness.light, surface: Colors.white),
        fontFamily: 'Roboto',
        textTheme: const TextTheme(
          bodyLarge: TextStyle(fontSize: 16, color: text),
          bodyMedium: TextStyle(fontSize: 15, color: text),
          bodySmall: TextStyle(fontSize: 14, color: secondary),
          titleMedium: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: text),
          titleLarge: TextStyle(fontSize: 22, fontWeight: FontWeight.w700, color: text),
          labelLarge: TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
        ),
        appBarTheme: const AppBarTheme(backgroundColor: Colors.white, foregroundColor: text, elevation: 0, surfaceTintColor: Colors.transparent),
        cardTheme: CardThemeData(
          color: Colors.white,
          elevation: 0,
          shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(7), side: const BorderSide(color: border)),
          margin: EdgeInsets.zero,
        ),
        dividerColor: border,
        inputDecorationTheme: InputDecorationTheme(
          filled: true,
          fillColor: Colors.white,
          isDense: false,
          contentPadding: const EdgeInsets.symmetric(horizontal: 13, vertical: 12),
          labelStyle: const TextStyle(fontSize: 14, color: secondary),
          hintStyle: const TextStyle(fontSize: 14, color: secondary),
          border: OutlineInputBorder(borderRadius: BorderRadius.circular(5), borderSide: const BorderSide(color: border)),
          enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(5), borderSide: const BorderSide(color: border)),
          focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(5), borderSide: const BorderSide(color: accent, width: 1.5)),
        ),
        dataTableTheme: const DataTableThemeData(
          headingRowColor: WidgetStatePropertyAll(Color(0xFFEAF0F5)),
          dividerThickness: 0.8,
          headingTextStyle: TextStyle(color: text, fontSize: 14, fontWeight: FontWeight.w700),
          dataTextStyle: TextStyle(color: text, fontSize: 15),
        ),
        elevatedButtonTheme: ElevatedButtonThemeData(style: ElevatedButton.styleFrom(textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600), padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13))),
        filledButtonTheme: FilledButtonThemeData(style: FilledButton.styleFrom(textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600), padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 13))),
        outlinedButtonTheme: OutlinedButtonThemeData(style: OutlinedButton.styleFrom(textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600), padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12))),
      );
}
