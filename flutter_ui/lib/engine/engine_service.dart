import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:path/path.dart' as p;

class EngineEvent {
  const EngineEvent({required this.type, this.data = const {}});
  final String type;
  final Map<String, dynamic> data;
}

class EngineRunResult {
  const EngineRunResult({required this.exitCode, required this.report});
  final int exitCode;
  final Map<String, dynamic> report;
}

/// Runs the standalone Engine. Technical command lines and raw process output
/// are deliberately kept out of the user-facing activity journal.
class EngineService extends ChangeNotifier {
  String? _configuredPath;
  Process? _activeProcess;
  final List<String> _logLines = [];

  bool get isRunning => _activeProcess != null;
  List<String> get logLines => List.unmodifiable(_logLines);
  String get configuredPath => _configuredPath ?? '';

  void addLog(String message, {String level = 'info'}) {
    final now = DateTime.now().toLocal();
    final timestamp = '${now.hour.toString().padLeft(2, '0')}:${now.minute.toString().padLeft(2, '0')}:${now.second.toString().padLeft(2, '0')}';
    final prefix = level == 'error' ? 'Ошибка: ' : '';
    _logLines.add('$timestamp  $prefix$message');
    if (_logLines.length > 1000) _logLines.removeRange(0, _logLines.length - 1000);
    notifyListeners();
  }

  void clearLog() {
    _logLines.clear();
    notifyListeners();
  }

  void configure(String path) => _configuredPath = path.trim().isEmpty ? null : path.trim();

  Future<String> resolveExecutable() async {
    final candidates = <String>[];
    if (_configuredPath != null) candidates.add(_configuredPath!);
    final envPath = Platform.environment['SPECTRUM_TOOL_ENGINE'];
    if (envPath != null && envPath.isNotEmpty) candidates.add(envPath);

    final appDir = File(Platform.resolvedExecutable).parent.path;
    final executable = Platform.isWindows ? 'spectrum-tool.exe' : 'spectrum-tool';
    final platformDir = Platform.isWindows ? 'windows' : Platform.isMacOS ? 'macos' : 'linux';
    candidates.addAll([
      p.join(appDir, 'engine', platformDir, executable),
      p.join(appDir, 'engine', executable),
      p.join(appDir, '..', 'Resources', 'engine', platformDir, executable),
      p.join(appDir, '..', 'lib', 'spectrum_tool', 'engine', platformDir, executable),
    ]);

    for (final candidate in candidates) {
      final file = File(candidate);
      if (await file.exists()) {
        if (!Platform.isWindows) await Process.run('chmod', ['u+x', file.path]);
        return file.absolute.path;
      }
    }
    throw StateError('Не найден Spectrum Tool Engine. Укажите путь к исполняемому файлу в настройках.');
  }

  Future<EngineRunResult> run(
    List<String> arguments, {
    required void Function(EngineEvent event) onEvent,
    void Function(String line)? onStderr,
  }) async {
    if (_activeProcess != null) throw StateError('Другая операция ещё выполняется.');
    final executable = await resolveExecutable();
    final process = await Process.start(executable, arguments, runInShell: false);
    _activeProcess = process;
    notifyListeners();

    final reportCompleter = Completer<Map<String, dynamic>>();
    final stdoutDone = Completer<void>();
    final stderrDone = Completer<void>();
    final report = <String, dynamic>{};

    process.stdout.transform(utf8.decoder).transform(const LineSplitter()).listen((line) {
      if (line.trim().isEmpty) return;
      try {
        final decoded = jsonDecode(line);
        if (decoded is! Map<String, dynamic>) {
          onEvent(EngineEvent(type: 'output', data: {'line': line}));
          return;
        }
        final type = decoded['event']?.toString() ?? 'output';
        if (type == 'report' && decoded['report'] is Map<String, dynamic>) {
          report.addAll(decoded['report'] as Map<String, dynamic>);
          if (!reportCompleter.isCompleted) reportCompleter.complete(report);
        } else {
          onEvent(EngineEvent(type: type, data: decoded));
        }
      } catch (_) {
        onEvent(EngineEvent(type: 'output', data: {'line': line}));
      }
    }, onError: (Object error) {
      onEvent(EngineEvent(type: 'error', data: {'message': error.toString()}));
    }, onDone: () {
      if (!stdoutDone.isCompleted) stdoutDone.complete();
    });

    process.stderr.transform(utf8.decoder).transform(const LineSplitter()).listen((line) {
      if (line.trim().isNotEmpty) onStderr?.call(line);
    }, onDone: () {
      if (!stderrDone.isCompleted) stderrDone.complete();
    });

    final exitCode = await process.exitCode;
    await Future.wait([stdoutDone.future, stderrDone.future]);
    _activeProcess = null;
    notifyListeners();
    if (!reportCompleter.isCompleted && report.isNotEmpty) reportCompleter.complete(report);
    if (!reportCompleter.isCompleted) reportCompleter.complete({'error': 'Не получен итоговый отчёт обработки.'});
    return EngineRunResult(exitCode: exitCode, report: await reportCompleter.future);
  }

  Future<EngineRunResult> runJson(List<String> arguments) async {
    if (_activeProcess != null) throw StateError('Другая операция ещё выполняется.');
    final executable = await resolveExecutable();
    final process = await Process.start(executable, arguments, runInShell: false);
    _activeProcess = process;
    notifyListeners();
    final stdout = StringBuffer();
    final stderr = StringBuffer();
    final outDone = process.stdout.transform(utf8.decoder).listen(stdout.write).asFuture<void>();
    final errDone = process.stderr.transform(utf8.decoder).listen(stderr.write).asFuture<void>();
    final exitCode = await process.exitCode;
    await Future.wait([outDone, errDone]);
    _activeProcess = null;
    notifyListeners();
    try {
      final decoded = jsonDecode(stdout.toString());
      if (decoded is Map<String, dynamic>) {
        if (stderr.isNotEmpty) decoded['technical_error'] = stderr.toString();
        return EngineRunResult(exitCode: exitCode, report: decoded);
      }
      return EngineRunResult(exitCode: exitCode, report: {'error': 'Получен неожиданный ответ от Engine.'});
    } catch (_) {
      return EngineRunResult(exitCode: exitCode, report: {
        'error': 'Не удалось получить корректный результат обработки.',
        'technical_error': stderr.toString(),
      });
    }
  }

  @override
  void dispose() {
    _activeProcess?.kill();
    _activeProcess = null;
    super.dispose();
  }
}
