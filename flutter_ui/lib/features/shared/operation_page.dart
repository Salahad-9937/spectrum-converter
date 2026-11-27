import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';

import '../../app/theme.dart';
import '../../engine/engine_service.dart';

enum OperationKind { spectra, origin2d, origin3d }

class OperationPage extends StatefulWidget {
  const OperationPage({super.key, required this.engine, required this.kind});
  final EngineService engine;
  final OperationKind kind;

  @override
  State<OperationPage> createState() => _OperationPageState();
}

class _OperationPageState extends State<OperationPage> {
  final List<String> _inputs = [];
  final _outputController = TextEditingController();
  final _startYController = TextEditingController(text: '300');
  final _stepYController = TextEditingController(text: '10');
  Map<String, dynamic>? _report;
  bool _recursive = false;
  bool _busy = false;
  bool _analyzed = false;
  String _onExists = 'overwrite';
  String? _error;

  String get _title => switch (widget.kind) {
        OperationKind.spectra => 'Обработка спектров',
        OperationKind.origin2d => 'OriginLab: 2D',
        OperationKind.origin3d => 'OriginLab: 3D',
      };

  String get _description => switch (widget.kind) {
        OperationKind.spectra => 'Подготовка бинарных файлов .sp для BL Calculator',
        OperationKind.origin2d => 'Формирование статистических таблиц серий измерений',
        OperationKind.origin3d => 'Сборка таблиц X / Y / Z из нумерованных срезов .sp',
      };

  List<String> get _extensions => switch (widget.kind) {
        OperationKind.spectra => ['sp'],
        OperationKind.origin2d || OperationKind.origin3d => ['txt'],
      };

  @override
  void dispose() {
    _outputController.dispose();
    _startYController.dispose();
    _stepYController.dispose();
    super.dispose();
  }

  Future<void> _pickFiles() async {
    final result = await FilePicker.platform.pickFiles(
      allowMultiple: true,
      type: FileType.custom,
      allowedExtensions: _extensions,
    );
    if (result == null) return;
    setState(() {
      _inputs.addAll(result.paths.whereType<String>().where((path) => !_inputs.contains(path)));
      _resetResult();
    });
  }

  Future<void> _pickDirectory() async {
    final directory = await FilePicker.platform.getDirectoryPath();
    if (directory == null) return;
    setState(() {
      if (!_inputs.contains(directory)) _inputs.add(directory);
      _resetResult();
    });
  }

  Future<void> _pickOutput() async {
    final directory = await FilePicker.platform.getDirectoryPath(dialogTitle: 'Выберите папку результатов');
    if (directory != null) setState(() => _outputController.text = directory);
  }

  void _resetResult() {
    _report = null;
    _analyzed = false;
    _error = null;
  }

  List<String> _baseArguments() {
    final args = <String>[];
    if (_outputController.text.trim().isNotEmpty) {
      args.addAll(['--output', _outputController.text.trim()]);
    }
    if (_recursive) args.add('--recursive');
    args.addAll(['--on-exists', _onExists]);
    return args;
  }

  Future<void> _execute({required bool preview}) async {
    if (_inputs.isEmpty || _busy) return;
    if (widget.kind == OperationKind.origin3d) {
      final start = double.tryParse(_startYController.text);
      final step = double.tryParse(_stepYController.text);
      if (start == null || step == null || !start.isFinite || !step.isFinite) {
        setState(() => _error = 'Координата Y и шаг должны быть конечными числами.');
        return;
      }
    }

    setState(() {
      _busy = true;
      _error = null;
      _report = null;
      _analyzed = false;
    });

    try {
      final args = <String>[];
      if (widget.kind == OperationKind.spectra) {
        args.addAll(['convert', ..._inputs, ..._baseArguments(), '--mode', 'sp2d', '--events']);
      } else if (widget.kind == OperationKind.origin2d) {
        args.addAll(['convert', ..._inputs, ..._baseArguments(), '--mode', 'origin', '--json']);
        if (preview) args.add('--dry-run');
      } else {
        args.addAll([
          'assemble-3d', ..._inputs, ..._baseArguments(),
          '--start-y', _startYController.text.trim(),
          '--step-y', _stepYController.text.trim(), '--json',
        ]);
        if (preview) args.add('--dry-run');
      }

      widget.engine.addLog('Запуск операции: $_title. Источников: ${_inputs.length}.');
      if (widget.kind == OperationKind.spectra) {
        final result = await widget.engine.run(args, onEvent: (event) {
          if (!mounted) return;
          setState(() {
            if (event.type == 'progress') {
              widget.engine.addLog('${event.data['status'] ?? ''}  ${event.data['source'] ?? ''}  ${event.data['message'] ?? ''}');
            } else if (event.type == 'started') {
              widget.engine.addLog('Запущено. Операций: ${event.data['total'] ?? '—'}');
            }
          });
        }, onStderr: (line) {
          if (mounted) widget.engine.addLog('STDERR: $line');
        });
        _report = result.report;
        if (result.exitCode != 0) _error = 'Engine завершился с кодом ${result.exitCode}.';
      } else {
        final result = await widget.engine.runJson(args);
        if ((result.report['stderr']?.toString() ?? '').trim().isNotEmpty) {
          widget.engine.addLog(result.report['stderr'].toString().trim());
        }
        _report = result.report;
        if (result.exitCode != 0) _error = 'Engine завершился с кодом ${result.exitCode}.';
        if (widget.kind == OperationKind.origin2d && !preview) {
          _verifyOrigin2dOutputs();
        }
      }
      final summary = _report?['summary'];
      if (summary is Map) {
        widget.engine.addLog('Завершено: успешно ${summary['ok'] ?? 0}, пропущено ${summary['skipped'] ?? 0}, ошибок ${summary['error'] ?? 0}.');
      } else {
        widget.engine.addLog(_error == null ? 'Операция завершена.' : 'Ошибка: $_error');
      }
      if (mounted) {
        setState(() {
          _analyzed = preview;
          if (_report?['error'] != null) _error = _report!['error'].toString();
        });
      }
    } catch (error) {
      widget.engine.addLog('Ошибка: $error');
      if (mounted) setState(() => _error = error.toString());
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _verifyOrigin2dOutputs() {
    final rawResults = _report?['results'];
    if (rawResults is! List) return;

    var ok = 0;
    var skipped = 0;
    var errors = 0;
    for (final raw in rawResults) {
      if (raw is! Map) continue;
      final status = raw['status']?.toString();
      if (status == 'ok') {
        final outputs = (raw['outputs'] as List?)?.whereType<String>().toList() ?? [];
        final missing = outputs.where((path) {
          final file = File(path);
          return !file.existsSync() || file.lengthSync() == 0;
        }).toList();
        if (outputs.isEmpty || missing.isNotEmpty) {
          raw['status'] = 'error';
          raw['message'] = outputs.isEmpty
              ? 'Engine сообщил об успехе, но не вернул путь к выходному файлу.'
              : 'Выходной файл отсутствует или пуст: ${missing.join(', ')}';
          errors++;
          continue;
        }
        ok++;
      } else if (status == 'skipped') {
        skipped++;
      } else if (status == 'error') {
        errors++;
      }
    }
    final summary = _report?['summary'];
    if (summary is Map) {
      summary['ok'] = ok;
      summary['skipped'] = skipped;
      summary['error'] = errors;
      summary['total'] = ok + skipped + errors;
    }
    if (errors > 0 && ok == 0) {
      _error = 'Постобработка завершилась с ошибкой. Проверьте сообщения в результатах.';
    }
  }

  @override
  Widget build(BuildContext context) => Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _PageHeader(title: _title, description: _description),
          Expanded(
            child: LayoutBuilder(
              builder: (context, constraints) {
                final wide = constraints.maxWidth >= 900;
                return SingleChildScrollView(
                  padding: const EdgeInsets.fromLTRB(22, 18, 22, 24),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (wide)
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Expanded(flex: 6, child: _section('ИСТОЧНИКИ ДАННЫХ', child: _inputPanel())),
                            const SizedBox(width: 16),
                            Expanded(flex: 5, child: _section('ПАРАМЕТРЫ ОБРАБОТКИ', child: _parameters())),
                          ],
                        )
                      else ...[
                        _section('ИСТОЧНИКИ ДАННЫХ', child: _inputPanel()),
                        const SizedBox(height: 12),
                        _section('ПАРАМЕТРЫ ОБРАБОТКИ', child: _parameters()),
                      ],
                      const SizedBox(height: 14),
                      Align(
                        alignment: Alignment.centerRight,
                        child: SizedBox(
                          width: wide ? 260 : double.infinity,
                          height: 44,
                          child: FilledButton.icon(
                            onPressed: _busy || _inputs.isEmpty
                                ? null
                                : () => _execute(preview: widget.kind == OperationKind.origin3d),
                            icon: _busy
                                ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                                : const Icon(Icons.play_arrow),
                            label: Text(_busy
                                ? 'Выполняется…'
                                : widget.kind == OperationKind.spectra
                                    ? 'Начать обработку'
                                    : widget.kind == OperationKind.origin2d
                                        ? 'Выполнить постобработку'
                                        : 'Анализировать'),
                          ),
                        ),
                      ),
                      if (_error != null) ...[
                        const SizedBox(height: 12),
                        _MessageBox(text: _error!, isError: true),
                      ],
                      const SizedBox(height: 16),
                      _workspaceResults(),
                    ],
                  ),
                );
              },
            ),
          ),
        ],
      );

  Widget _workspaceResults() => _report != null
      ? _resultsPanel()
      : _section(
          'РЕЗУЛЬТАТ ОБРАБОТКИ',
          child: SizedBox(
            height: 190,
            child: Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Icon(Icons.table_view_outlined, size: 42, color: SpectrumTheme.secondary.withValues(alpha: 0.55)),
                  const SizedBox(height: 12),
                  const Text('Здесь появится результат', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600)),
                  const SizedBox(height: 5),
                  const Text('Выберите исходные данные и запустите обработку.', style: TextStyle(color: SpectrumTheme.secondary, fontSize: 12)),
                ],
              ),
            ),
          ),
        );

  Widget _inputPanel() => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(vertical: 16, horizontal: 12),
            decoration: BoxDecoration(
              color: const Color(0xFFFAFBFC),
              border: Border.all(color: SpectrumTheme.border, style: BorderStyle.solid),
              borderRadius: BorderRadius.circular(5),
            ),
            child: Column(children: [
              const Icon(Icons.drive_folder_upload_outlined, size: 29, color: SpectrumTheme.secondary),
              const SizedBox(height: 8),
              const Text('Добавьте файлы или папку с данными', style: TextStyle(fontWeight: FontWeight.w600)),
              const SizedBox(height: 4),
              Text('Поддерживаемые файлы: ${_extensions.map((e) => '.$e').join(', ')}', style: const TextStyle(color: SpectrumTheme.secondary, fontSize: 12)),
              const SizedBox(height: 12),
              Wrap(spacing: 8, runSpacing: 8, alignment: WrapAlignment.center, children: [
                OutlinedButton.icon(onPressed: _busy ? null : _pickFiles, icon: const Icon(Icons.insert_drive_file_outlined, size: 17), label: const Text('Выбрать файлы')),
                OutlinedButton.icon(onPressed: _busy ? null : _pickDirectory, icon: const Icon(Icons.folder_open, size: 17), label: const Text('Выбрать папку')),
              ]),
            ]),
          ),
          if (_inputs.isNotEmpty) ...[
            const SizedBox(height: 12),
            Row(children: [
              Text('Источники: ${_inputs.length}', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 12)),
              const Spacer(),
              TextButton.icon(onPressed: _busy ? null : () => setState(() { _inputs.clear(); _resetResult(); }), icon: const Icon(Icons.clear, size: 15), label: const Text('Очистить')),
            ]),
            ..._inputs.map((path) => Padding(
                  padding: const EdgeInsets.only(bottom: 4),
                  child: Row(children: [
                    const Icon(Icons.insert_drive_file_outlined, size: 15, color: SpectrumTheme.secondary),
                    const SizedBox(width: 8),
                    Expanded(child: Text(path, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 12))),
                    IconButton(visualDensity: VisualDensity.compact, tooltip: 'Удалить', onPressed: _busy ? null : () => setState(() { _inputs.remove(path); _resetResult(); }), icon: const Icon(Icons.close, size: 16)),
                  ]),
                )),
          ],
        ],
      );

  Widget _parameters() => Column(
        children: [
          _directoryField('Папка результатов', _outputController),
          const SizedBox(height: 12),
          if (widget.kind == OperationKind.origin3d) ...[
            Row(children: [
              Expanded(child: _numberField('Начальная координата Y', _startYController)),
              const SizedBox(width: 12),
              Expanded(child: _numberField('Шаг координаты Y', _stepYController)),
            ]),
            const SizedBox(height: 10),
          ],
          CheckboxListTile(
            contentPadding: EdgeInsets.zero,
            dense: true,
            value: _recursive,
            onChanged: _busy ? null : (value) => setState(() => _recursive = value ?? false),
            title: const Text('Рекурсивный поиск во вложенных папках', style: TextStyle(fontSize: 13)),
            controlAffinity: ListTileControlAffinity.leading,
          ),
          const SizedBox(height: 8),
          DropdownButtonFormField<String>(
            initialValue: _onExists,
            isExpanded: true,
            decoration: const InputDecoration(
              labelText: 'Если выходной файл уже существует',
            ),
            items: const [
              DropdownMenuItem(value: 'overwrite', child: Text('Перезаписать')),
              DropdownMenuItem(value: 'skip', child: Text('Пропустить')),
              DropdownMenuItem(value: 'rename', child: Text('Создать с новым именем')),
            ],
            onChanged: _busy ? null : (value) => setState(() => _onExists = value ?? 'overwrite'),
          ),
        ],
      );

  Widget _directoryField(String label, TextEditingController controller) => Row(children: [
        Expanded(child: TextField(controller: controller, decoration: InputDecoration(labelText: label, hintText: 'По умолчанию рядом с исходными файлами'))),
        const SizedBox(width: 8),
        OutlinedButton(onPressed: _busy ? null : _pickOutput, child: const Text('Обзор…')),
      ]);

  Widget _numberField(String label, TextEditingController controller) => TextField(
        controller: controller,
        keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true),
        decoration: InputDecoration(labelText: label),
        onChanged: (_) => _analyzed = false,
      );

  Widget _resultsPanel() {
    final report = _report!;
    if (widget.kind == OperationKind.origin3d) return _origin3dResults(report);
    if (widget.kind == OperationKind.origin2d) return _origin2dResults(report);
    return _spectraResults(report);
  }

  Widget _spectraResults(Map<String, dynamic> report) {
    final results = (report['results'] as List?)?.whereType<Map>().toList() ?? [];
    final summary = report['summary'] as Map? ?? {};
    return _section('РЕЗУЛЬТАТЫ', child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      _summaryLine('Успешно: ${summary['ok'] ?? 0}    Пропущено: ${summary['skipped'] ?? 0}    Ошибок: ${summary['error'] ?? 0}'),
      const SizedBox(height: 8),
      _resultTable(['Источник', 'Статус', 'Точек', 'Результат'], results.map<List<String>>((item) => <String>[
        item['source']?.toString() ?? '',
        _statusLabel(item['status']),
        item['points_count']?.toString() ?? '—',
        ((item['outputs'] as List?)?.join(', ') ?? item['message']?.toString() ?? ''),
      ]).toList()),
    ]));
  }

  Widget _origin2dResults(Map<String, dynamic> report) {
    final results = (report['results'] as List?)?.whereType<Map>().toList() ?? [];
    final groups = results.where((item) => item['file_type'] == 'origin_group').toList();
    final groupRows = groups.map((item) => [
      item['group_prefix']?.toString() ?? item['source']?.toString() ?? '',
      _statusLabel(item['status']),
      item['points_count']?.toString() ?? '—',
      (item['outputs'] as List?)?.join(', ') ?? item['message']?.toString() ?? '',
    ]).toList();
    final diagnostics = <List<String>>[];
    for (final group in groups) {
      final details = group['details'] as Map? ?? {};
      final fileItems = (details['file_diagnostics'] as List?)?.whereType<Map>() ?? const [];
      for (final item in fileItems) {
        diagnostics.add([
          item['file']?.toString() ?? '',
          item['status'] == 'included' ? 'Включён' : 'Исключён',
          item['point_count']?.toString() ?? '—',
          item['threshold']?.toString() ?? '—',
          item['reason']?.toString() ?? '',
        ]);
      }
    }
    return _section('РЕЗУЛЬТАТЫ ORIGIN 2D', child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      _summaryLine('Групп обработано: ${groups.length}    Файлов проанализировано: ${diagnostics.length}'),
      const SizedBox(height: 8),
      _resultTable(['Группа', 'Статус', 'Строк', 'Выходной файл / сообщение'], groupRows),
      const SizedBox(height: 16),
      const Text('РЕШЕНИЯ ПО ФАЙЛАМ', style: TextStyle(color: SpectrumTheme.secondary, fontSize: 10, fontWeight: FontWeight.w700, letterSpacing: 1.1)),
      const SizedBox(height: 8),
      _resultTable(['Исходный файл', 'Решение', 'Точек', 'Порог', 'Причина'], diagnostics),
      const SizedBox(height: 8),
      const Text('Правило: файл включается, если количество точек не меньше наиболее часто встречающейся длины спектра в его группе. Ось X берётся из файла с наибольшим количеством точек.', style: TextStyle(color: SpectrumTheme.secondary, fontSize: 11)),
    ]));
  }

  Widget _origin3dResults(Map<String, dynamic> report) {
    final results = (report['results'] as List?)?.whereType<Map>().toList() ?? [];
    final rows = <List<String>>[];
    for (final group in results) {
      final all = (group['source_files'] as List?)?.map((e) => e.toString()).toList() ?? [];
      final included = (group['included_files'] as List?)?.map((e) => e.toString()).toSet() ?? <String>{};
      final excludedItems = (group['excluded_files'] as List?)?.whereType<Map>().toList() ?? [];
      final excludedByPath = {for (final item in excludedItems) item['file']?.toString(): item};
      for (final file in all) {
        final rejected = excludedByPath[file];
        rows.add([
          file,
          included.contains(file) ? 'Включён' : rejected != null ? 'Исключён' : group['status'] == 'skipped' ? 'Группа пропущена' : 'Не обработан',
          included.contains(file)
              ? (group['target_length']?.toString() ?? '—')
              : (rejected?['point_count']?.toString() ?? '—'),
          rejected?['reason']?.toString() ?? (included.contains(file) ? 'Длина совпадает с выбранной длиной группы.' : group['message']?.toString() ?? ''),
        ]);
      }
    }
    return _section('РЕЗУЛЬТАТЫ ORIGIN 3D', child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      _summaryLine('Групп: ${results.length}'),
      const SizedBox(height: 8),
      _resultTable(['Исходный файл', 'Решение', 'Точек', 'Причина / пояснение'], rows),
      const SizedBox(height: 8),
      const Text('Правило: в группу включаются срезы с наиболее часто встречающимся количеством точек. Координата Y назначается последовательно по порядку включённых срезов.', style: TextStyle(color: SpectrumTheme.secondary, fontSize: 11)),
      if (_analyzed) const Padding(padding: EdgeInsets.only(top: 12), child: Text('Предварительный анализ: запись не выполнялась.', style: TextStyle(color: SpectrumTheme.secondary, fontSize: 12))),
      if (_analyzed) Align(alignment: Alignment.centerRight, child: FilledButton.icon(onPressed: _busy ? null : () => _execute(preview: false), icon: const Icon(Icons.save_alt), label: const Text('Создать 3D-таблицы'))),
    ]));
  }

  Widget _resultTable(List<String> headers, List<List<String>> rows) => SingleChildScrollView(
        scrollDirection: Axis.horizontal,
        child: DataTable(
          columns: headers.map((header) => DataColumn(label: Text(header))).toList(),
          rows: rows.map((row) => DataRow(
            cells: row.map((value) => DataCell(ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: SelectableText(value, maxLines: 3),
            ))).toList(),
          )).toList(),
        ),
      );

  Widget _summaryLine(String text) => Text(text, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600));

  String _statusLabel(dynamic value) => switch (value?.toString()) {
        'ok' => 'Успешно',
        'error' => 'Ошибка',
        'skipped' => 'Пропущен',
        'excluded' => 'Исключён',
        _ => value?.toString() ?? '—',
      };

  Widget _section(String title, {required Widget child}) => Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(title, style: const TextStyle(color: SpectrumTheme.secondary, fontSize: 10, fontWeight: FontWeight.w700, letterSpacing: 1.1)),
            const SizedBox(height: 14),
            child,
          ]),
        ),
      );
}

class _PageHeader extends StatelessWidget {
  const _PageHeader({required this.title, required this.description});
  final String title;
  final String description;
  @override
  Widget build(BuildContext context) => Container(
        color: Colors.white,
        padding: const EdgeInsets.fromLTRB(28, 23, 28, 20),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(title, style: const TextStyle(fontSize: 21, fontWeight: FontWeight.w700, color: SpectrumTheme.text)),
          const SizedBox(height: 4),
          Text(description, style: const TextStyle(color: SpectrumTheme.secondary, fontSize: 13)),
        ]),
      );
}

class _MessageBox extends StatelessWidget {
  const _MessageBox({required this.text, required this.isError});
  final String text;
  final bool isError;
  @override
  Widget build(BuildContext context) => Container(
        width: double.infinity,
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(
          color: isError ? const Color(0xFFFFF3F2) : const Color(0xFFF3F7FA),
          border: Border.all(color: isError ? const Color(0xFFF0C8C5) : SpectrumTheme.border),
          borderRadius: BorderRadius.circular(5),
        ),
        child: Text(text, style: TextStyle(fontSize: 12, color: isError ? SpectrumTheme.error : SpectrumTheme.secondary)),
      );
}
