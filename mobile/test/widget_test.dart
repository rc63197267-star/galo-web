import 'package:flutter_test/flutter_test.dart';

import 'package:agente_ia_galo/main.dart';

void main() {
  testWidgets('muestra la pantalla de conexión', (tester) async {
    await tester.pumpWidget(const GaloApp());

    expect(find.text('Agente IA Galo'), findsOneWidget);
    expect(find.text('Entrar y conectar Codex'), findsOneWidget);
    expect(find.text('Correo'), findsNothing);
    expect(find.text('URL del backend'), findsNothing);
  });
}