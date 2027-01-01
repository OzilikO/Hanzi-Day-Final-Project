import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/app_state.dart';
import 'auth_page.dart';
import 'help_page.dart';
import 'servers_dialog.dart';
import 'theme.dart';
import 'widgets.dart';

/// Change the profile, the servers, log out or delete the account.
class ProfilePage extends StatefulWidget {
  const ProfilePage({super.key});

  @override
  State<ProfilePage> createState() => _ProfilePageState();
}

class _ProfilePageState extends State<ProfilePage> {
  late final AppState _state = context.read<AppState>();
  late final _name = TextEditingController(text: _state.profile!.displayName);
  late String _avatar = _state.profile!.avatar;
  late String _level = _state.profile!.level;
  late int _goal = _state.profile!.dailyGoal;
  late final String _username = _state.profile!.username;
  bool _busy = false;

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    setState(() => _busy = true);
    final name = _name.text.trim();
    final saved = await tryOrTell(
      context,
      () => _state.updateProfile({
        if (name.isNotEmpty) 'display_name': name,
        'avatar': _avatar,
        'level': _level,
        'daily_goal': _goal,
      }),
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (saved) Navigator.pop(context);
  }

  Future<void> _deleteAccount() => showDialog(
    context: context,
    builder: (_) => const _DeleteAccountDialog(),
  );

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Profile')),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(
            'Logged in as $_username',
            style: const TextStyle(color: HanziColors.muted),
          ),
          const SizedBox(height: 14),
          TextField(
            controller: _name,
            maxLength: 40,
            decoration: const InputDecoration(labelText: 'Your name'),
          ),
          AvatarPicker(
            selected: _avatar,
            onSelected: (value) => setState(() => _avatar = value),
          ),
          const SizedBox(height: 14),
          LevelPicker(
            selected: _level,
            onSelected: (value) => setState(() => _level = value),
          ),
          const SizedBox(height: 14),
          Text('Daily goal: $_goal words'),
          Slider(
            value: _goal.toDouble(),
            min: 1,
            max: 50,
            divisions: 49,
            label: '$_goal',
            onChanged: (value) => setState(() => _goal = value.round()),
          ),
          FilledButton(
            onPressed: _busy ? null : _save,
            child: const Text('Save'),
          ),
          const Divider(height: 40),
          ListTile(
            leading: const Icon(Icons.help_outline),
            title: const Text('Help'),
            onTap: () => openPage(context, const HelpPage()),
          ),
          ListTile(
            leading: const Icon(Icons.dns_outlined),
            title: const Text('Servers'),
            onTap: () => showServersDialog(context),
          ),
          ListTile(
            leading: const Icon(Icons.logout),
            title: const Text('Log out'),
            onTap: _state.logOut,
          ),
          ListTile(
            leading: const Icon(Icons.delete_forever_outlined),
            title: const Text('Delete account'),
            textColor: HanziColors.action,
            iconColor: HanziColors.action,
            onTap: _deleteAccount,
          ),
        ],
      ),
    ),
  );
}

class _DeleteAccountDialog extends StatefulWidget {
  const _DeleteAccountDialog();

  @override
  State<_DeleteAccountDialog> createState() => _DeleteAccountDialogState();
}

class _DeleteAccountDialogState extends State<_DeleteAccountDialog> {
  final _password = TextEditingController();

  @override
  void dispose() {
    _password.dispose();
    super.dispose();
  }

  Future<void> _delete() async {
    final state = context.read<AppState>();
    // When it works, the app closes every page and shows the login.
    await tryOrTell(context, () => state.deleteAccount(_password.text));
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Delete your account?'),
    content: Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        const Text(
          'All your words, photos and results are deleted. This cannot be '
          'undone.',
        ),
        const SizedBox(height: 14),
        TextField(
          controller: _password,
          obscureText: true,
          decoration: const InputDecoration(labelText: 'Password'),
        ),
      ],
    ),
    actions: [
      TextButton(
        onPressed: () => Navigator.pop(context),
        child: const Text('Cancel'),
      ),
      FilledButton(onPressed: _delete, child: const Text('Delete')),
    ],
  );
}
