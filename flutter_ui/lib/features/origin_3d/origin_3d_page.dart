import 'package:flutter/widgets.dart';

import '../../engine/engine_service.dart';
import '../shared/operation_page.dart';

class Origin3DPage extends StatelessWidget {
  const Origin3DPage({super.key, required this.engine});
  final EngineService engine;
  @override
  Widget build(BuildContext context) => OperationPage(engine: engine, kind: OperationKind.origin3d);
}
