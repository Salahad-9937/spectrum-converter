import 'package:flutter/material.dart';

import '../engine/engine_service.dart';
import '../features/workspace/workspace_page.dart';
import 'theme.dart';

class SpectrumApp extends StatefulWidget {
  const SpectrumApp({super.key});

  @override
  State<SpectrumApp> createState() => _SpectrumAppState();
}

class _SpectrumAppState extends State<SpectrumApp> {
  final _engine = EngineService();
  final _navigatorKey = GlobalKey<NavigatorState>();

  Future<void> _showEngineSettings() async {
    final controller = TextEditingController(text: _engine.configuredPath);
    final context = _navigatorKey.currentContext;
    if (context == null) return;
    final value = await showDialog<String>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Spectrum Tool Engine'),
        content: SizedBox(
          width: 560,
          child: TextField(
            controller: controller,
            decoration: const InputDecoration(
              labelText: 'Путь к исполняемому файлу',
              hintText: '/path/to/spectrum-tool',
            ),
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(dialogContext),
              child: const Text('Отмена')),
          TextButton(
              onPressed: () => Navigator.pop(dialogContext, ''),
              child: const Text('Автоопределение')),
          FilledButton(
              onPressed: () => Navigator.pop(dialogContext, controller.text),
              child: const Text('Сохранить')),
        ],
      ),
    );
    controller.dispose();
    if (value != null) {
      _engine.configure(value);
      _engine.addLog(value.trim().isEmpty
          ? 'Путь Engine: автоматическое определение.'
          : 'Путь Engine изменён.');
    }
  }

  @override
  void dispose() {
    _engine.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'Spectrum Tool',
        debugShowCheckedModeBanner: false,
        theme: SpectrumTheme.light,
        navigatorKey: _navigatorKey,
        home: Scaffold(
          body: SafeArea(
            child: Row(
              children: [
                _NavigationRail(onSettings: _showEngineSettings),
                const VerticalDivider(width: 1, thickness: 1),
                Expanded(
                  child: Column(
                    children: [
                      Expanded(child: WorkspacePage(engine: _engine)),
                      // _ActivityLogPanel(engine: _engine),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      );
}

class _NavigationRail extends StatelessWidget {
  const _NavigationRail({required this.onSettings});
  final VoidCallback onSettings;

  @override
  Widget build(BuildContext context) => Container(
        width: 224,
        color: Colors.white,
        padding: const EdgeInsets.fromLTRB(8, 22, 8, 16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Padding(
              padding: EdgeInsets.only(left: 8, bottom: 30),
              child: Row(children: [
                Icon(Icons.science_outlined,
                    color: SpectrumTheme.accent, size: 25),
                SizedBox(width: 10),
                Text('Spectrum Tool',
                    style:
                        TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
              ]),
            ),
            const Padding(
              padding: EdgeInsets.fromLTRB(8, 0, 0, 8),
              child: Text('РАБОТА',
                  style: TextStyle(
                      color: SpectrumTheme.secondary,
                      fontSize: 12,
                      fontWeight: FontWeight.w700,
                      letterSpacing: 1.0)),
            ),
            Container(
              height: 40,
              decoration: BoxDecoration(
                  color: const Color(0xFFEAF3FA),
                  borderRadius: BorderRadius.circular(5)),
              child: const Row(children: [
                SizedBox(width: 10),
                Icon(Icons.dashboard_outlined,
                    size: 18, color: SpectrumTheme.accent),
                SizedBox(width: 11),
                Expanded(
                    child: Text('Рабочее пространство',
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                            fontSize: 14,
                            fontWeight: FontWeight.w600,
                            color: SpectrumTheme.accent))),
              ]),
            ),
            const Spacer(),
            const Divider(),
            Material(
              color: Colors.transparent,
              child: ListTile(
                dense: true,
                contentPadding: const EdgeInsets.symmetric(horizontal: 8),
                leading: const Icon(Icons.settings_outlined,
                    size: 18, color: SpectrumTheme.secondary),
                title: const Text('Настройки Engine',
                    style: TextStyle(fontSize: 13)),
                onTap: onSettings,
              ),
            ),
            const Padding(
              padding: EdgeInsets.fromLTRB(8, 8, 8, 0),
              child: Text('Spectrum Tool · 0.1.0',
                  style:
                      TextStyle(color: SpectrumTheme.secondary, fontSize: 12)),
            ),
          ],
        ),
      );
}

// class _ActivityLogPanel extends StatelessWidget {
//   const _ActivityLogPanel({required this.engine});
//   final EngineService engine;

//   @override
//   Widget build(BuildContext context) => AnimatedBuilder(
//         animation: engine,
//         builder: (context, _) {
//           return Container();
//         },
//       );
// }
