import 'dart:io';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:path/path.dart' as p;

import '../../app/theme.dart';
import '../../engine/engine_service.dart';

class _OriginGroup {
  _OriginGroup({required this.name, required this.files})
      : is3d = files.isNotEmpty && files.every((file) => RegExp(r'#\d+(?:_metadata)?\.txt$', caseSensitive: false).hasMatch(file));
  final String name;
  final List<String> files;
  final bool is3d;
}

class _ResultEntry {
  const _ResultEntry({required this.source, required this.operation, required this.status, required this.message});
  final String source;
  final String operation;
  final String status;
  final String message;
}

class WorkspacePage extends StatefulWidget {
  const WorkspacePage({super.key, required this.engine});
  final EngineService engine;

  @override
  State<WorkspacePage> createState() => _WorkspacePageState();
}

class _WorkspacePageState extends State<WorkspacePage> {
  final List<String> _sources = [];
  final _outputController = TextEditingController();
  final _startYController = TextEditingController(text: '300');
  final _stepYController = TextEditingController(text: '10');
  final List<_ResultEntry> _results = [];
  final Map<String, bool> _selected2d = {};
  final Map<String, bool> _selected3d = {};
  Map<String, dynamic> _scan = {};
  List<_OriginGroup> _groups = [];
  final bool _recursive = false;
  bool _busy = false;
  bool _scanning = false;
  final String _onExists = 'overwrite';
  String _activeStage = 'convert';
  String? _error;
  late final ScrollController _sourceScroll = _scrollControllerWithAttachRefresh();
  late final ScrollController _groupScroll = _scrollControllerWithAttachRefresh();
  late final ScrollController _resultScroll = _scrollControllerWithAttachRefresh();

  ScrollController _scrollControllerWithAttachRefresh() => ScrollController(
        onAttach: (_) => WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) setState(() {});
        }),
      );

  @override
  void dispose() {
    _outputController.dispose();
    _startYController.dispose();
    _stepYController.dispose();
    _sourceScroll.dispose();
    _groupScroll.dispose();
    _resultScroll.dispose();
    super.dispose();
  }

  Future<void> _pickFiles() async {
    final result = await FilePicker.platform.pickFiles(allowMultiple: true, type: FileType.custom, allowedExtensions: const ['sp', 'txt']);
    if (result != null) _addSources(result.paths.whereType<String>());
  }

  Future<void> _pickDirectory() async {
    final directory = await FilePicker.platform.getDirectoryPath();
    if (directory != null) _addSources([directory]);
  }



  void _addSources(Iterable<String> paths) {
    var changed = false;
    setState(() {
      for (final path in paths) {
        if (!_sources.contains(path)) {
          _sources.add(path);
          changed = true;
        }
      }
      if (changed) _results.clear();
      _error = null;
    });
    if (changed) _refreshScan();
  }

  void _removeSource(String path) {
    setState(() {
      _sources.remove(path);
      _results.clear();
    });
    _refreshScan();
  }

  List<String> _commonArguments() {
    final args = <String>[];
    if (_outputController.text.trim().isNotEmpty) args.addAll(['--output', _outputController.text.trim()]);
    if (_recursive) args.add('--recursive');
    args.addAll(['--on-exists', _onExists]);
    return args;
  }

  List<String> _scanInputs({bool includeConvertedFiles = false}) {
    final inputs = <String>{};
    for (final source in _sources) {
      final type = FileSystemEntity.typeSync(source);
      if (type == FileSystemEntityType.directory) {
        inputs.add(source);
      } else if (includeConvertedFiles && source.toLowerCase().endsWith('.sp')) {
        inputs.add(Directory(source).parent.path);
      } else {
        inputs.add(source);
      }
    }
    final output = _outputController.text.trim();
    if (output.isNotEmpty && Directory(output).existsSync()) inputs.add(output);
    return inputs.toList();
  }

  Future<void> _refreshScan({bool quiet = false, bool includeConvertedFiles = false}) async {
    if (_scanning || _sources.isEmpty) {
      if (_sources.isEmpty && mounted) {
        setState(() {
          _scan = {};
          _groups = [];
          _selected2d.clear();
          _selected3d.clear();
        });
      }
      return;
    }
    setState(() => _scanning = true);
    try {
      final args = <String>['scan', ..._scanInputs(includeConvertedFiles: includeConvertedFiles), '--json'];
      if (_recursive) args.add('--recursive');
      final result = await widget.engine.runJson(args);
      if (result.exitCode != 0 || result.report['error'] != null) throw StateError('scan failed');
      final groups = <_OriginGroup>[];
      final rawGroups = result.report['origin_groups'];
      if (rawGroups is Map) {
        for (final entry in rawGroups.entries) {
          final files = (entry.value as List? ?? const []).map((item) => item.toString()).toList();
          if (files.isNotEmpty) groups.add(_OriginGroup(name: entry.key.toString(), files: files));
        }
      }
      if (!mounted) return;
      setState(() {
        _scan = result.report;
        _groups = groups;
        _selected2d.removeWhere((key, value) => !groups.any((group) => group.name == key));
        _selected3d.removeWhere((key, value) => !groups.any((group) => group.name == key && group.is3d));
        for (final group in groups) {
          _selected2d.putIfAbsent(group.name, () => true);
          if (group.is3d) _selected3d.putIfAbsent(group.name, () => true);
        }
      });
      if (!quiet) widget.engine.addLog('Анализ завершён: ${_count('sp2d')} спектров, ${_count('txt')} текстовых файлов, ${groups.length} групп измерений.');
    } catch (_) {
      if (mounted && !quiet) setState(() => _error = 'Не удалось прочитать выбранные данные. Проверьте доступ к файлам.');
      if (!quiet) widget.engine.addLog('Не удалось прочитать выбранные данные.', level: 'error');
    } finally {
      if (mounted) setState(() => _scanning = false);
    }
  }

  int _count(String key) {
    final counts = _scan['counts'];
    final value = counts is Map ? counts[key] : null;
    return value is num ? value.toInt() : 0;
  }

  Future<void> _runConversion() async {
    if (_sources.isEmpty || _busy || _scanning || _count('sp2d') == 0) return;
    await _runExclusive(() async {
      widget.engine.addLog('Начата подготовка ${_count('sp2d')} спектров для BL Calculator.');
      final args = <String>['convert', ..._sources, ..._commonArguments(), '--mode', 'sp2d', '--events'];
      final result = await widget.engine.run(args, onEvent: (event) {
        if (event.type != 'progress') return;
        final status = event.data['status']?.toString() ?? '';
        final source = event.data['source']?.toString() ?? '';
        final fileName = p.basename(source);
        final message = switch (status) {
          'ok' => 'Создан файл ${p.basenameWithoutExtension(fileName)}.txt.',
          'skipped' => 'Файл $fileName пропущен: такой результат уже существует.',
          'error' => 'Не удалось обработать файл $fileName.',
          _ => 'Обрабатывается файл $fileName.',
        };
        widget.engine.addLog(message, level: status == 'error' ? 'error' : 'info');
        if (mounted) setState(() => _results.add(_ResultEntry(source: fileName, operation: 'Конвертация', status: _status(status), message: message)));
      }, onStderr: (_) {});
      if (result.exitCode != 0) throw StateError('conversion failed');
      await _refreshScan(quiet: true, includeConvertedFiles: true);
      widget.engine.addLog('Конвертация завершена. TXT-файлы готовы к постобработке.');
    });
  }

  List<_OriginGroup> _groupsForMode(String mode) => _groups.where((group) => mode != '3d' || group.is3d).toList();

  List<_OriginGroup> _selectedGroups(String mode) => _groupsForMode(mode).where((group) => (mode == '2d' ? _selected2d : _selected3d)[group.name] ?? false).toList();

  Future<void> _runPostProcessing(String mode) async {
    if (_busy || _scanning) return;
    final groups = _selectedGroups(mode);
    if (groups.isEmpty) return;
    final startY = double.tryParse(_startYController.text.replaceAll(',', '.'));
    final stepY = double.tryParse(_stepYController.text.replaceAll(',', '.'));
    if (mode == '3d' && (startY == null || stepY == null || !startY.isFinite || !stepY.isFinite)) {
      setState(() => _error = 'Укажите корректные значения начальной координаты Y и шага Y.');
      return;
    }
    await _runExclusive(() => _runPostProcessingBatch(mode, groups, startY: startY, stepY: stepY));
  }

  Future<void> _runPostProcessingBatch(String mode, List<_OriginGroup> groups, {double? startY, double? stepY}) async {
    final files = groups.expand((group) => group.files).toSet().toList();
    final operationName = mode == '2d' ? 'OriginLab 2D' : 'OriginLab 3D';
    widget.engine.addLog('Начато формирование таблиц $operationName: ${groups.length} групп.');
    final args = mode == '2d'
        ? <String>['convert', ...files, ..._commonArguments(), '--mode', 'origin', '--json']
        : <String>['assemble-3d', ...files, ..._commonArguments(), '--start-y', startY!.toString(), '--step-y', stepY!.toString(), '--json'];
    final result = await widget.engine.runJson(args);
    if (result.exitCode != 0 || result.report['error'] != null) {
      for (final group in groups) {
        _addResult(group.name, operationName, 'Ошибка', 'Не удалось сформировать таблицу. Проверьте исходные файлы и папку результатов.');
      }
      return;
    }
    final rawResults = result.report['results'] as List? ?? const [];
    for (final raw in rawResults.whereType<Map>()) {
      final groupName = (mode == '2d' ? raw['group_prefix'] : raw['prefix'])?.toString() ?? raw['source']?.toString() ?? 'Группа';
      final status = raw['status']?.toString() ?? 'unknown';
      final outputs = mode == '2d'
          ? (raw['outputs'] as List? ?? const []).map((item) => item.toString()).toList()
          : [if (raw['output_file'] != null) raw['output_file'].toString()];
      final missing = outputs.where((path) => !File(path).existsSync() || File(path).lengthSync() == 0).toList();
      final effectiveStatus = status == 'ok' && missing.isNotEmpty ? 'Ошибка' : _status(status);
      final message = missing.isNotEmpty
          ? 'Выходной файл не создан или пуст.'
          : outputs.isEmpty ? 'Обработка завершена.' : 'Создано: ${outputs.map(p.basename).join(', ')}';
      _addResult(groupName, operationName, effectiveStatus, message);
    }
    widget.engine.addLog('Формирование таблиц $operationName завершено.');
  }

  Future<void> _runExclusive(Future<void> Function() action) async {
    if (_busy) return;
    setState(() { _busy = true; _error = null; });
    try {
      await action();
    } catch (_) {
      if (mounted) setState(() => _error = 'Операция не выполнена. Проверьте Engine и права доступа к файлам.');
      widget.engine.addLog('Операция не выполнена. Проверьте доступ к исходным данным и папке результатов.', level: 'error');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _addResult(String source, String operation, String status, String message) {
    if (!mounted) return;
    setState(() => _results.add(_ResultEntry(source: source, operation: operation, status: status, message: message)));
    widget.engine.addLog('$operation: $source — $status. $message', level: status == 'Ошибка' ? 'error' : 'info');
  }

  String _status(String value) => switch (value) {
        'ok' => 'Успешно',
        'error' => 'Ошибка',
        'skipped' => 'Пропущено',
        _ => value,
      };

  @override
  Widget build(BuildContext context) => Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _pageHeader(),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SizedBox(height: 142, child: _sourcesArea()),
                _stageSelector(),
                Expanded(flex: 5, child: _stageWorkspace()),
                if (_error != null) ...[
                  const SizedBox(height: 6),
                  _errorLine(_error!),
                ],
                Expanded(flex: 3, child: _resultsArea()),
              ],
            ),
          ),
        ],
      );

  Widget _pageHeader() => Container(
        height: 82,
        padding: const EdgeInsets.fromLTRB(26, 13, 26, 10),
        color: Colors.white,
        child: const Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text('Рабочее пространство', style: TextStyle(fontSize: 23, fontWeight: FontWeight.w700, color: SpectrumTheme.text)),
          SizedBox(height: 3),
          Text('Общий набор измерений · конвертация · постобработка OriginLab', style: TextStyle(fontSize: 14, color: SpectrumTheme.secondary)),
        ]),
      );

  Widget _sectionHeading(String title, {String? trailing}) => Container(
        height: 32,
        padding: const EdgeInsets.symmetric(horizontal: 12),
        color: const Color(0xFFDCE5ED),
        child: Row(children: [
          Text(title.toUpperCase(), style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, letterSpacing: .5, color: SpectrumTheme.text)),
          const Spacer(),
          if (trailing != null) Text(trailing, style: const TextStyle(fontSize: 13, color: SpectrumTheme.secondary)),
        ]),
      );

  Widget _sourcesArea() => Container(
        decoration: BoxDecoration(color: Colors.white, border: Border.all(color: const Color(0xFF9EADBA), width: 1.2)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          _sectionHeading('Исходные данные', trailing: '${_sources.length} источников  ·  ${_count('sp2d')} SP  ·  ${_count('txt')} TXT'),
          Expanded(child: Row(children: [
            SizedBox(
              width: 205,
              child: Padding(
                padding: const EdgeInsets.fromLTRB(10, 8, 10, 8),
                child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  Expanded(child: OutlinedButton.icon(onPressed: _busy || _scanning ? null : _pickFiles, icon: const Icon(Icons.note_add_outlined), label: const Text('Добавить файлы'))),
                  const SizedBox(height: 6),
                  Expanded(child: FilledButton.tonalIcon(onPressed: _busy || _scanning ? null : _pickDirectory, icon: const Icon(Icons.create_new_folder_outlined), label: const Text('Добавить папку'))),
                  const SizedBox(height: 3),
                  SizedBox(height: 27, child: Row(children: [
                    Expanded(child: TextButton.icon(onPressed: _busy || _sources.isEmpty ? null : () { setState(() { _sources.clear(); _scan = {}; _groups = []; _selected2d.clear(); _selected3d.clear(); _results.clear(); }); }, icon: const Icon(Icons.clear_all, size: 17), label: const Text('Очистить'))),
                    IconButton(tooltip: 'Повторно проанализировать', visualDensity: VisualDensity.compact, onPressed: _busy || _scanning || _sources.isEmpty ? null : () => _refreshScan(), icon: const Icon(Icons.refresh, size: 18)),
                  ])),
                ]),
              ),
            ),
            const VerticalDivider(width: 1, thickness: 1, color: Color(0xFF9EADBA)),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(12, 5, 8, 5),
                child: _sources.isEmpty
                    ? const Align(alignment: Alignment.centerLeft, child: Text('Добавьте папки измерений или отдельные файлы .sp / .txt. Источники будут общими для всех операций.', style: TextStyle(fontSize: 14, color: SpectrumTheme.secondary)))
                    : Scrollbar(
                        controller: _sourceScroll,
                        thumbVisibility: _sourceScroll.hasClients && _sources.length > 3,
                        child: ListView.separated(
                          controller: _sourceScroll,
                          itemCount: _sources.length,
                          separatorBuilder: (_, __) => const Divider(height: 1, color: Color(0xFFDDE4EA)),
                          itemBuilder: (context, index) {
                            final source = _sources[index];
                            final isDirectory = FileSystemEntity.typeSync(source) == FileSystemEntityType.directory;
                            return SizedBox(height: 35, child: Row(children: [
                              Icon(isDirectory ? Icons.folder_outlined : Icons.insert_drive_file_outlined, size: 18, color: SpectrumTheme.secondary),
                              const SizedBox(width: 9),
                              Expanded(child: Tooltip(message: source, child: Text(source, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 14)))),
                              IconButton(tooltip: 'Убрать источник', visualDensity: VisualDensity.compact, onPressed: _busy ? null : () => _removeSource(source), icon: const Icon(Icons.close, size: 17)),
                            ]));
                          },
                        ),
                      ),
              ),
            ),
            if (_scanning) const Padding(padding: EdgeInsets.only(right: 14), child: SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))),
          ])),
        ]),
      );

  Widget _stageSelector() => Container(
        height: 43,
        decoration: const BoxDecoration(color: Color(0xFFE4EAF0), border: Border(top: BorderSide(color: Color(0xFF9EADBA)), left: BorderSide(color: Color(0xFF9EADBA)), right: BorderSide(color: Color(0xFF9EADBA))),),
        child: Row(children: [
          _stageTab('convert', 'Конвертация спектров', Icons.swap_horiz),
          _stageTab('2d', 'OriginLab 2D', Icons.table_rows_outlined),
          _stageTab('3d', 'OriginLab 3D', Icons.view_in_ar_outlined),
          const Spacer(),
          Padding(padding: const EdgeInsets.only(right: 12), child: Text(_busy ? 'ВЫПОЛНЯЕТСЯ' : _scanning ? 'АНАЛИЗ ДАННЫХ' : 'ГОТОВО К РАБОТЕ', style: TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: _busy || _scanning ? SpectrumTheme.accent : SpectrumTheme.secondary))),
        ]),
      );

  Widget _stageTab(String id, String label, IconData icon) {
    final selected = _activeStage == id;
    return InkWell(
      onTap: !_busy ? () => setState(() { _activeStage = id; _error = null; }) : null,
      child: Container(
        height: 43,
        padding: const EdgeInsets.symmetric(horizontal: 18),
        decoration: BoxDecoration(color: selected ? Colors.white : Colors.transparent, border: Border(bottom: BorderSide(color: selected ? SpectrumTheme.accent : Colors.transparent, width: 3), right: const BorderSide(color: Color(0xFFCBD5DE)))),
        child: Row(children: [Icon(icon, size: 18, color: selected ? SpectrumTheme.accent : SpectrumTheme.secondary), const SizedBox(width: 8), Text(label, style: TextStyle(fontSize: 14, fontWeight: selected ? FontWeight.w700 : FontWeight.w500, color: selected ? SpectrumTheme.text : SpectrumTheme.secondary))]),
      ),
    );
  }

  Widget _stageWorkspace() => Container(
        decoration: BoxDecoration(color: Colors.white, border: Border(left: BorderSide(color: const Color(0xFF9EADBA), width: 1.2), right: BorderSide(color: const Color(0xFF9EADBA), width: 1.2), bottom: BorderSide(color: const Color(0xFF9EADBA), width: 1.2))),
        child: Padding(padding: const EdgeInsets.fromLTRB(20, 14, 20, 14), child: _activeStage == 'convert' ? _conversionContent() : _postContent(_activeStage)),
      );

  Widget _conversionContent() => LayoutBuilder(builder: (context, constraints) {
        final spectrumFiles = ((_scan['files'] as Map?)?['sp2d'] as List? ?? const [])
            .map((item) => item.toString())
            .toList();
        final compact = constraints.maxWidth < 760;
        final description = Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Text('Подготовка спектров', style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
            const SizedBox(height: 9),
            const Text(
              'Каждый файл с расширением .sp преобразуется в отдельный текстовый .txt-файл. Полученные файлы содержат табличные данные спектра.',
              style: TextStyle(fontSize: 14, height: 1.5, color: SpectrumTheme.secondary),
            ),
            const SizedBox(height: 12),
            Text('Найдено спектров: ${spectrumFiles.length}', style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600)),
            const SizedBox(height: 12),
            Align(
              alignment: Alignment.centerLeft,
              child: FilledButton.icon(
                onPressed: _busy || _scanning || spectrumFiles.isEmpty ? null : _runConversion,
                icon: _busy
                    ? const SizedBox(width: 17, height: 17, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                    : const Icon(Icons.play_arrow),
                label: Text(_busy ? 'Выполняется…' : 'Начать конвертацию'),
              ),
            ),
          ],
        );
        final fileList = Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(children: [
              const Expanded(child: Text('Обнаруженные файлы .sp', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700))),
              Text('${spectrumFiles.length}', style: const TextStyle(fontSize: 13, color: SpectrumTheme.secondary)),
            ]),
            const SizedBox(height: 7),
            Expanded(
              child: spectrumFiles.isEmpty
                  ? const Align(
                      alignment: Alignment.topLeft,
                      child: Text('Добавьте источник с файлами .sp. Найденные спектры появятся здесь.', style: TextStyle(fontSize: 14, color: SpectrumTheme.secondary)),
                    )
                  : Scrollbar(
                      controller: _groupScroll,
                      thumbVisibility: _groupScroll.hasClients && spectrumFiles.length > 5,
                      child: ListView.separated(
                        controller: _groupScroll,
                        itemCount: spectrumFiles.length,
                        separatorBuilder: (_, __) => const Divider(height: 1, color: Color(0xFFDDE4EA)),
                        itemBuilder: (context, index) => SizedBox(
                          height: 34,
                          child: Row(children: [
                            const Icon(Icons.insert_drive_file_outlined, size: 17, color: SpectrumTheme.secondary),
                            const SizedBox(width: 8),
                            Expanded(
                              child: Tooltip(
                                message: spectrumFiles[index],
                                child: Text(p.basename(spectrumFiles[index]), maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 14)),
                              ),
                            ),
                            SizedBox(width: 150, child: Text(p.dirname(spectrumFiles[index]), maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 12, color: SpectrumTheme.secondary))),
                          ]),
                        ),
                      ),
                    ),
            ),
          ],
        );
        if (compact) {
          return Column(children: [SizedBox(height: 150, child: description), const Divider(height: 1), Expanded(child: fileList)]);
        }
        return Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          SizedBox(width: constraints.maxWidth * .40, child: Padding(padding: const EdgeInsets.only(right: 18), child: description)),
          const VerticalDivider(width: 1, thickness: 1, color: Color(0xFF9EADBA)),
          Expanded(child: Padding(padding: const EdgeInsets.only(left: 18), child: fileList)),
        ]);
      });

  Widget _postContent(String mode) {
    final is2d = mode == '2d';
    final groups = _groupsForMode(mode);
    final selection = is2d ? _selected2d : _selected3d;
    final selected = _selectedGroups(mode);
    return LayoutBuilder(builder: (context, constraints) {
      final compact = constraints.maxWidth < 760;
      final description = Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(is2d ? 'Формирование статистических таблиц' : 'Сборка трёхмерных таблиц', style: const TextStyle(fontSize: 18, fontWeight: FontWeight.w700)),
        const SizedBox(height: 7),
        Text(
          is2d
              ? 'Для каждой выбранной серии создаётся отдельная книга Book*.txt, которую можно импортировать в OriginLab. В таблице первый столбец содержит длину волны (X), далее идут отдельные столбцы интенсивности каждого измерения. В заголовке также записываются формулы LabTalk: формула среднего арифметического интенсивностей и формула среднеквадратичного отклонения от среднего. OriginLab вычисляет эти показатели по столбцам измерений. Файлы, не прошедшие отбор по количеству точек, исключаются из расчёта.'
              : 'Собирает пронумерованные TXT-файлы измерений одной серии в отдельный файл 3D_Group_*.txt для импорта в OriginLab и построения трёхмерной поверхности. В результате формируются координатные столбцы X, Y и Z: X берётся из спектральных данных, Y рассчитывается по заданной начальной координате и шагу между срезами, Z содержит интенсивность. В обработку включаются срезы с одинаковым количеством точек; несовпадающие файлы исключаются.',
          style: const TextStyle(fontSize: 14, height: 1.5, color: SpectrumTheme.secondary),
        ),
        if (!is2d) ...[
          const SizedBox(height: 13),
          Wrap(spacing: 12, children: [
            SizedBox(width: 155, child: TextField(controller: _startYController, keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true), decoration: const InputDecoration(labelText: 'Начальная Y'))),
            SizedBox(width: 135, child: TextField(controller: _stepYController, keyboardType: const TextInputType.numberWithOptions(decimal: true, signed: true), decoration: const InputDecoration(labelText: 'Шаг Y'))),
          ]),
        ],
      ]);
      final groupList = Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        Row(children: [
          const Expanded(child: Text('Группы для обработки', style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700))),
          TextButton(onPressed: groups.isEmpty || _busy ? null : () => setState(() { for (final group in groups) { selection[group.name] = true; } }), child: const Text('Выбрать все')),
          TextButton(onPressed: groups.isEmpty || _busy ? null : () => setState(() { for (final group in groups) { selection[group.name] = false; } }), child: const Text('Снять выбор')),
        ]),
        Expanded(child: groups.isEmpty
            ? Align(alignment: Alignment.centerLeft, child: Text(is2d ? 'Группы TXT для OriginLab 2D не найдены.' : 'Группы нумерованных срезов для OriginLab 3D не найдены.', style: const TextStyle(fontSize: 14, color: SpectrumTheme.secondary)))
            : Scrollbar(
                controller: _groupScroll,
                thumbVisibility: _groupScroll.hasClients && groups.length > 4,
                child: ListView.separated(
                  controller: _groupScroll,
                  itemCount: groups.length,
                  separatorBuilder: (_, __) => const Divider(height: 1, color: Color(0xFFDDE4EA)),
                  itemBuilder: (context, index) {
                    final group = groups[index];
                    return SizedBox(height: 35, child: Row(children: [
                      Checkbox(value: selection[group.name] ?? false, onChanged: _busy ? null : (value) => setState(() => selection[group.name] = value ?? false)),
                      Expanded(child: Tooltip(message: group.name, child: Text(group.name, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 14)))),
                      Text('${group.files.length} файлов', style: const TextStyle(fontSize: 13, color: SpectrumTheme.secondary)),
                    ]));
                  },
                ),
              )),
        Row(children: [
          Text('Выбрано: ${selected.length} из ${groups.length}', style: const TextStyle(fontSize: 13, color: SpectrumTheme.secondary)),
          const Spacer(),
          FilledButton.icon(
            onPressed: _busy || _scanning || selected.isEmpty ? null : () => _runPostProcessing(mode),
            icon: _busy ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white)) : const Icon(Icons.play_arrow),
            label: Text(is2d ? 'Сформировать таблицы 2D' : 'Собрать таблицы 3D'),
          ),
        ]),
      ]);
      if (compact) return Column(children: [SizedBox(height: 148, child: description), const Divider(height: 1), Expanded(child: groupList)]);
      return Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        SizedBox(width: constraints.maxWidth * .38, child: Padding(padding: const EdgeInsets.only(right: 20), child: description)),
        const VerticalDivider(width: 1, thickness: 1, color: Color(0xFF9EADBA)),
        Expanded(child: Padding(padding: const EdgeInsets.only(left: 18), child: groupList)),
      ]);
    });
  }

  Widget _resultsArea() => Container(
        decoration: BoxDecoration(color: Colors.white, border: Border.all(color: const Color(0xFF9EADBA), width: 1.2)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          _sectionHeading('Результаты', trailing: '${_results.length} операций'),
          Expanded(child: _results.isEmpty
              ? const Align(alignment: Alignment.centerLeft, child: Padding(padding: EdgeInsets.symmetric(horizontal: 14), child: Text('Здесь появятся созданные файлы и состояние обработки.', style: TextStyle(fontSize: 14, color: SpectrumTheme.secondary))))
              : Scrollbar(
                  controller: _resultScroll,
                  thumbVisibility: _resultScroll.hasClients && _results.length > 4,
                  child: ListView.separated(
                    controller: _resultScroll,
                    itemCount: _results.length,
                    separatorBuilder: (_, __) => const Divider(height: 1, color: Color(0xFFDDE4EA)),
                    itemBuilder: (context, index) {
                      final item = _results[index];
                      final color = item.status == 'Ошибка' ? SpectrumTheme.error : item.status == 'Успешно' ? SpectrumTheme.success : SpectrumTheme.secondary;
                      return SizedBox(height: 38, child: Padding(padding: const EdgeInsets.symmetric(horizontal: 12), child: Row(children: [
                        Expanded(flex: 3, child: Text(item.source, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 14))),
                        Expanded(flex: 2, child: Text(item.operation, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 14, color: SpectrumTheme.secondary))),
                        SizedBox(width: 105, child: Text(item.status, style: TextStyle(fontSize: 14, fontWeight: FontWeight.w600, color: color))),
                        Expanded(flex: 4, child: Tooltip(message: item.message, child: Text(item.message, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 14)))),
                      ])));
                    },
                  ),
                )),
        ]),
      );

  Widget _errorLine(String message) => Row(children: [const Icon(Icons.error_outline, size: 18, color: SpectrumTheme.error), const SizedBox(width: 8), Expanded(child: Text(message, style: const TextStyle(fontSize: 14, color: SpectrumTheme.error)))]);
}
