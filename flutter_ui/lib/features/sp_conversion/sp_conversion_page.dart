import 'package:flutter/widgets.dart';

import '../../engine/engine_service.dart';
import '../shared/operation_page.dart';

class SpConversionPage extends StatelessWidget {
  const SpConversionPage({super.key, required this.engine});
  final EngineService engine;
  @override
  Widget build(BuildContext context) => OperationPage(engine: engine, kind: OperationKind.spectra);
}
