import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';

const serviceUrl = String.fromEnvironment(
  'GALO_SERVICE_URL',
  defaultValue: '',
);

void main() => runApp(const GaloApp());

class GaloApp extends StatelessWidget {
  const GaloApp({super.key});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Agente IA Galo',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xff6d45d8)),
        useMaterial3: true,
      ),
      home: const LoginScreen(),
    );
  }
}

class GaloApi {
  GaloApi({required this.baseUrl, this.token});

  final String baseUrl;
  String? token;

  Uri uri(String path) => Uri.parse('$baseUrl$path');

  Future<dynamic> request(String method, String path, [Map<String, dynamic>? body]) async {
    final client = HttpClient();
    try {
      final request = await client.openUrl(method, uri(path)).timeout(
        const Duration(seconds: 15),
        onTimeout: () => throw const GaloNetworkException('Tiempo agotado. Comprueba que el backend esté iniciado y que la URL sea correcta.'),
      );
      request.headers.contentType = ContentType.json;
      if (token != null) request.headers.set('Authorization', 'Bearer $token');
      if (body != null) request.write(jsonEncode(body));
      final response = await request.close();
      final text = await response.transform(utf8.decoder).join();
      final data = text.isEmpty ? <String, dynamic>{} : jsonDecode(text);
      if (response.statusCode >= 400) {
        throw Exception(data is Map ? data['message'] ?? 'Error del servidor' : 'Error del servidor');
      }
      return data;
    } finally {
      client.close(force: true);
    }
  }

  Future<Map<String, dynamic>> anonymousSession() async {
    final result = await request('POST', '/api/v1/auth/anonymous');
    token = result['token'] as String;
    return Map<String, dynamic>.from(result['user'] as Map);
  }

  Future<List<Map<String, dynamic>>> projects() async {
    final result = await request('GET', '/api/v1/projects') as List;
    return result.map((item) => Map<String, dynamic>.from(item as Map)).toList();
  }

  Future<Map<String, dynamic>> createProject(String name) async => Map<String, dynamic>.from(await request('POST', '/api/v1/projects', {'name': name, 'source': 'empty'}));

  Future<Map<String, dynamic>> createTask(String projectId, String instruction) async => Map<String, dynamic>.from(await request('POST', '/api/v1/projects/$projectId/tasks', {'instruction': instruction, 'mode': 'plan'}));

  Future<Map<String, dynamic>> approveTask(String taskId) async => Map<String, dynamic>.from(await request('POST', '/api/v1/tasks/$taskId/approve'));

  Future<Map<String, dynamic>> terminal(String projectId, String command) async => Map<String, dynamic>.from(await request('POST', '/api/v1/projects/$projectId/terminal', {'command': command}));

  Future<Map<String, dynamic>> chat(String projectId, String instruction) async => Map<String, dynamic>.from(await request('POST', '/api/v1/projects/$projectId/chat', {'instruction': instruction}));

  Future<Map<String, dynamic>> codexConnect() async => Map<String, dynamic>.from(await request('POST', '/api/v1/codex/connect'));

  Future<Map<String, dynamic>> codexStatus() async => Map<String, dynamic>.from(await request('GET', '/api/v1/codex/status'));

  Future<Map<String, dynamic>> codexLogout() async => Map<String, dynamic>.from(await request('POST', '/api/v1/codex/disconnect'));
}

class LoginScreen extends StatefulWidget {
  const LoginScreen({super.key});

  @override
  State<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends State<LoginScreen> {
  bool loading = false;
  String? error;

  Future<void> login() async {
    if (serviceUrl.isEmpty) {
      setState(() => error = 'Esta versión aún no tiene configurado el servicio de Galo.');
      return;
    }
    setState(() { loading = true; error = null; });
    try {
      final api = GaloApi(baseUrl: serviceUrl);
      final user = await api.anonymousSession();
      if (!mounted) return;
      Navigator.of(context).pushReplacement(MaterialPageRoute(builder: (_) => HomeScreen(api: api, user: user)));
    } catch (exception) {
      if (mounted) setState(() => error = exception.toString().replaceFirst('Exception: ', ''));
    } finally {
      if (mounted) setState(() => loading = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        body: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(28),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 480),
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                const Icon(Icons.smart_toy_outlined, size: 72),
                const SizedBox(height: 16),
                Text('Agente IA Galo', style: Theme.of(context).textTheme.headlineMedium, textAlign: TextAlign.center),
                const Text('Tu interfaz móvil para el backend remoto', textAlign: TextAlign.center),
                const SizedBox(height: 36),
                const Text('Conecta directamente tu cuenta ChatGPT con Codex. No necesitas correo ni configurar servidores.', textAlign: TextAlign.center),
                if (error != null) Padding(padding: const EdgeInsets.only(top: 12), child: Text(error!, style: TextStyle(color: Theme.of(context).colorScheme.error))),
                const SizedBox(height: 20),
                FilledButton.icon(onPressed: loading ? null : login, icon: const Icon(Icons.account_circle), label: Text(loading ? 'Entrando…' : 'Entrar y conectar Codex')),
              ]),
            ),
          ),
        ),
      );
}

class GaloNetworkException implements Exception {
  const GaloNetworkException(this.message);
  final String message;

  @override
  String toString() => message;
}

class HomeScreen extends StatefulWidget {
  const HomeScreen({required this.api, required this.user, super.key});
  final GaloApi api;
  final Map<String, dynamic> user;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final projectName = TextEditingController();
  final instruction = TextEditingController();
  final command = TextEditingController(text: 'python3 --version');
  final chatInput = TextEditingController();
  List<Map<String, dynamic>> projects = [];
  Map<String, dynamic>? selected;
  String? message;
  String codexState = 'Comprobando…';
  bool loading = true;

  @override
  void initState() { super.initState(); refresh(); checkCodex(); }

  Future<void> checkCodex() async {
    try {
      final result = await widget.api.codexStatus();
      if (mounted) setState(() => codexState = _codexLabel(result['status'] as String?));
    } catch (_) {
      if (mounted) setState(() => codexState = 'No disponible');
    }
  }

  String _codexLabel(String? status) => switch (status) {
        'connected' => 'Conectado a Codex',
        'awaiting_device_login' => 'Esperando inicio de sesión',
        'failed' => 'Error de conexión',
        _ => 'Codex desconectado',
      };

  Future<void> refresh() async {
    try {
      final result = await widget.api.projects();
      if (mounted) setState(() { projects = result; loading = false; });
    } catch (exception) { if (mounted) setState(() { message = exception.toString(); loading = false; }); }
  }

  Future<void> addProject() async {
    if (projectName.text.trim().isEmpty) return;
    await widget.api.createProject(projectName.text.trim());
    projectName.clear();
    await refresh();
  }

  Future<void> sendTask() async {
    final project = selected;
    if (project == null || instruction.text.trim().isEmpty) return;
    final task = await widget.api.createTask(project['id'] as String, instruction.text.trim());
    instruction.clear();
    if (!mounted) return;
    await showDialog<void>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('Aprobación requerida'),
        content: Text('La tarea está en ${task['status']}. No se ejecutará ningún cambio hasta aprobarla.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('Cerrar')),
          FilledButton(
            onPressed: () async {
              await widget.api.approveTask(task['id'] as String);
              if (dialogContext.mounted) Navigator.pop(dialogContext);
            },
            child: const Text('Aprobar'),
          ),
        ],
      ),
    );
    setState(() => message = 'Tarea enviada al backend remoto.');
  }

  Future<void> runCommand() async {
    final project = selected;
    if (project == null || command.text.trim().isEmpty) return;
    try {
      final result = await widget.api.terminal(project['id'] as String, command.text.trim());
      if (!mounted) return;
      await showDialog<void>(context: context, builder: (dialogContext) => AlertDialog(
        title: Text('Resultado (${result['returncode']})'),
        content: SingleChildScrollView(child: SelectableText('${result['stdout'] ?? ''}${result['stderr'] ?? ''}')),
        actions: [TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('Cerrar'))],
      ));
    } catch (exception) {
      if (mounted) setState(() => message = exception.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<void> askGalo() async {
    final project = selected;
    if (project == null || chatInput.text.trim().isEmpty) return;
    final prompt = chatInput.text.trim();
    setState(() => message = 'Galo está analizando el proyecto…');
    try {
      final result = await widget.api.chat(project['id'] as String, prompt);
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: Text('Respuesta de Galo (${result['model'] ?? 'Codex'})'),
          content: SingleChildScrollView(child: SelectableText(result['output'] as String? ?? 'Sin respuesta.')),
          actions: [TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('Cerrar'))],
        ),
      );
      chatInput.clear();
      if (mounted) setState(() => message = 'Respuesta recibida del backend cloud.');
    } catch (exception) {
      if (mounted) setState(() => message = exception.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<void> connectChatGpt() async {
    try {
      final result = await widget.api.codexConnect();
      if (!mounted) return;
      await showDialog<void>(
        context: context,
        builder: (dialogContext) => AlertDialog(
          title: const Text('Conectar cuenta ChatGPT'),
          content: SelectableText('1. Abre: ${result['url'] ?? 'La cuenta ya está conectada'}\n\n2. Introduce este código temporal:\n${result['code'] ?? '—'}\n\nEl código vence en 15 minutos.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(dialogContext), child: const Text('Cerrar')),
            FilledButton(onPressed: () async { final status = await widget.api.codexStatus(); if (dialogContext.mounted) { Navigator.pop(dialogContext); setState(() => message = 'Estado Codex: ${status['status']}'); } }, child: const Text('Comprobar estado')),
          ],
        ),
      );
      await checkCodex();
    } catch (exception) {
      if (mounted) setState(() => message = exception.toString().replaceFirst('Exception: ', ''));
    }
  }

  Future<void> logoutCodex() async {
    try {
      await widget.api.codexLogout();
      if (mounted) setState(() { message = 'Sesión de Codex cerrada.'; codexState = 'Codex desconectado'; });
    } catch (exception) {
      if (mounted) setState(() => message = exception.toString().replaceFirst('Exception: ', ''));
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('Agente IA Galo')),
        body: loading ? const Center(child: CircularProgressIndicator()) : RefreshIndicator(onRefresh: refresh, child: ListView(padding: const EdgeInsets.all(16), children: [
          Text('Proyectos', style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 8),
          TextField(controller: projectName, decoration: InputDecoration(labelText: 'Nuevo proyecto', suffixIcon: IconButton(onPressed: addProject, icon: const Icon(Icons.add)), border: const OutlineInputBorder())),
          const SizedBox(height: 12),
          ...projects.map((project) => Card(child: ListTile(title: Text(project['name'] as String), subtitle: Text(project['id'] as String), selected: selected?['id'] == project['id'], onTap: () => setState(() => selected = project)))),
          const SizedBox(height: 20),
          Text('Nueva tarea', style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 8),
          TextField(controller: instruction, maxLines: 4, decoration: InputDecoration(hintText: selected == null ? 'Selecciona un proyecto primero' : 'Describe lo que debe hacer Galo', border: const OutlineInputBorder())),
          const SizedBox(height: 8),
          FilledButton.icon(onPressed: selected == null ? null : sendTask, icon: const Icon(Icons.send), label: const Text('Planificar tarea')),
          const SizedBox(height: 20),
          Text('Terminal segura', style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 8),
          TextField(controller: command, decoration: const InputDecoration(labelText: 'Orden permitida', helperText: 'Sin shell: python3, node, dart, flutter, pytest o git de lectura.', border: OutlineInputBorder())),
          const SizedBox(height: 8),
          OutlinedButton.icon(onPressed: selected == null ? null : runCommand, icon: const Icon(Icons.terminal), label: const Text('Ejecutar en el proyecto')),
          const SizedBox(height: 20),
          Text('Preguntar a Galo', style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 8),
          TextField(controller: chatInput, maxLines: 4, decoration: const InputDecoration(hintText: 'Ejemplo: crea una función Python que valide un correo', border: OutlineInputBorder())),
          const SizedBox(height: 8),
          FilledButton.icon(onPressed: selected == null ? null : askGalo, icon: const Icon(Icons.auto_awesome), label: const Text('Generar código con Galo')),
          const SizedBox(height: 20),
          Text('Cuenta ChatGPT', style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 8),
          const Text('Conecta tu cuenta mediante el flujo oficial de Codex. No se solicita ninguna API key.'),
          const SizedBox(height: 8),
          Card(child: Padding(padding: const EdgeInsets.all(12), child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Text(codexState, style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 10),
            Row(children: [
              Expanded(child: FilledButton.icon(onPressed: connectChatGpt, icon: const Icon(Icons.login), label: const Text('Conectar Codex'))),
              const SizedBox(width: 10),
              Expanded(child: OutlinedButton.icon(onPressed: logoutCodex, icon: const Icon(Icons.logout), label: const Text('Salir de Codex'))),
            ]),
          ]))),
          if (message != null) Padding(padding: const EdgeInsets.only(top: 12), child: Text(message!)),
        ])),
      );
}