import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../services/device_store.dart';
import '../state/app_state.dart';

/// The addresses of the two servers. The computer's address changes when it
/// joins another Wi-Fi network.
Future<void> showServersDialog(BuildContext context) =>
    showDialog(context: context, builder: (_) => const _ServersDialog());

class _ServersDialog extends StatefulWidget {
  const _ServersDialog();

  @override
  State<_ServersDialog> createState() => _ServersDialogState();
}

class _ServersDialogState extends State<_ServersDialog> {
  final _form = GlobalKey<FormState>();
  late final _ai = TextEditingController(
    text: context.read<AppState>().ai.baseUrl,
  );
  late final _cloud = TextEditingController(
    text: context.read<AppState>().cloud.baseUrl,
  );

  @override
  void dispose() {
    _ai.dispose();
    _cloud.dispose();
    super.dispose();
  }

  void _save() {
    if (!_form.currentState!.validate()) return;
    context.read<AppState>().setServers(
      ai: normalizeServerUrl(_ai.text)!,
      cloud: normalizeServerUrl(_cloud.text)!,
    );
    Navigator.pop(context);
  }

  Widget _field(TextEditingController controller, String label, String help) =>
      TextFormField(
        controller: controller,
        keyboardType: TextInputType.url,
        autocorrect: false,
        decoration: InputDecoration(labelText: label, helperText: help),
        validator: (text) => normalizeServerUrl(text!) == null
            ? 'For example http://192.168.1.39:5000'
            : null,
      );

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Servers'),
    content: Form(
      key: _form,
      child: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const SizedBox(height: 8),
            _field(_cloud, 'Cloud server', 'Django: accounts and words'),
            const SizedBox(height: 16),
            _field(_ai, 'AI server', 'Flask: photos and pronunciation'),
          ],
        ),
      ),
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancel'),
      ),
      FilledButton(onPressed: _save, child: const Text('Save')),
    ],
  );
}
