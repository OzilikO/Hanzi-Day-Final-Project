import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/profile.dart';
import '../state/app_state.dart';
import 'help_page.dart';
import 'servers_dialog.dart';
import 'theme.dart';
import 'widgets.dart';

/// Create an account or log in.
class AuthPage extends StatefulWidget {
  const AuthPage({super.key});

  @override
  State<AuthPage> createState() => _AuthPageState();
}

class _AuthPageState extends State<AuthPage> {
  final _form = GlobalKey<FormState>();
  final _username = TextEditingController();
  final _password = TextEditingController();
  final _displayName = TextEditingController();
  bool _newAccount = true;
  bool _hidePassword = true;
  bool _busy = false;
  String _level = 'beginner';
  String _avatar = 'panda';

  @override
  void dispose() {
    _username.dispose();
    _password.dispose();
    _displayName.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_busy || !_form.currentState!.validate()) return;
    setState(() => _busy = true);
    final state = context.read<AppState>();
    final username = _username.text.trim();
    await tryOrTell(
      context,
      () => _newAccount
          ? state.signUp(
              username: username,
              password: _password.text,
              displayName: _displayName.text.trim(),
              level: _level,
              avatar: _avatar,
            )
          : state.logIn(username, _password.text),
    );
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: SafeArea(
      child: Form(
        key: _form,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
          children: [
            Row(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                IconButton(
                  onPressed: () => openPage(context, const HelpPage()),
                  icon: const Icon(Icons.help_outline),
                  tooltip: 'Help',
                ),
                IconButton(
                  onPressed: () => showServersDialog(context),
                  icon: const Icon(Icons.dns_outlined),
                  tooltip: 'Servers',
                ),
              ],
            ),
            const Align(alignment: Alignment.centerLeft, child: Seal(size: 72)),
            const SizedBox(height: 16),
            const Text(
              'HanziDay',
              style: TextStyle(fontSize: 38, fontWeight: FontWeight.w800),
            ),
            const Text(
              'Learn Chinese from the things around you.',
              style: TextStyle(fontSize: 16, color: HanziColors.muted),
            ),
            const SizedBox(height: 20),
            SegmentedButton<bool>(
              segments: const [
                ButtonSegment(value: true, label: Text('Sign up')),
                ButtonSegment(value: false, label: Text('Log in')),
              ],
              selected: {_newAccount},
              onSelectionChanged: (choice) =>
                  setState(() => _newAccount = choice.single),
            ),
            const SizedBox(height: 16),
            TextFormField(
              controller: _username,
              decoration: const InputDecoration(labelText: 'User name'),
              autocorrect: false,
              textInputAction: TextInputAction.next,
              autofillHints: const [AutofillHints.username],
              validator: (text) =>
                  text!.trim().length < 3 ? 'At least 3 characters' : null,
            ),
            const SizedBox(height: 12),
            TextFormField(
              controller: _password,
              obscureText: _hidePassword,
              decoration: InputDecoration(
                labelText: 'Password',
                suffixIcon: IconButton(
                  onPressed: () =>
                      setState(() => _hidePassword = !_hidePassword),
                  icon: Icon(
                    _hidePassword ? Icons.visibility : Icons.visibility_off,
                  ),
                  tooltip: _hidePassword ? 'Show password' : 'Hide password',
                ),
              ),
              onFieldSubmitted: (_) => _newAccount ? null : _submit(),
              // The server checks more (common passwords, only digits).
              validator: (text) => _newAccount && text!.length < 8
                  ? 'At least 8 characters'
                  : (text!.isEmpty ? 'Enter your password' : null),
            ),
            if (_newAccount) ...[
              const SizedBox(height: 12),
              TextFormField(
                controller: _displayName,
                maxLength: 40,
                decoration: const InputDecoration(
                  labelText: 'Your name (optional)',
                  counterText: '',
                ),
              ),
              const SizedBox(height: 16),
              AvatarPicker(
                selected: _avatar,
                onSelected: (value) => setState(() => _avatar = value),
              ),
              const SizedBox(height: 12),
              LevelPicker(
                selected: _level,
                onSelected: (value) => setState(() => _level = value),
              ),
            ],
            const SizedBox(height: 20),
            FilledButton(
              onPressed: _busy ? null : _submit,
              child: Text(
                _busy
                    ? 'Please wait…'
                    : (_newAccount ? 'Start learning' : 'Log in'),
              ),
            ),
          ],
        ),
      ),
    ),
  );
}

class AvatarPicker extends StatelessWidget {
  const AvatarPicker({
    super.key,
    required this.selected,
    required this.onSelected,
  });

  final String selected;
  final ValueChanged<String> onSelected;

  @override
  Widget build(BuildContext context) => Wrap(
    spacing: 8,
    runSpacing: 8,
    children: [
      for (final MapEntry(key: name, value: emoji) in Profile.avatars.entries)
        Semantics(
          button: true,
          selected: name == selected,
          label: 'Avatar $name',
          excludeSemantics: true,
          child: InkWell(
            onTap: () => onSelected(name),
            customBorder: const CircleBorder(),
            child: CircleAvatar(
              radius: 24,
              backgroundColor: name == selected
                  ? HanziColors.action
                  : HanziColors.line,
              child: CircleAvatar(
                radius: 21,
                backgroundColor: HanziColors.card,
                child: Text(emoji, style: const TextStyle(fontSize: 22)),
              ),
            ),
          ),
        ),
    ],
  );
}

class LevelPicker extends StatelessWidget {
  const LevelPicker({
    super.key,
    required this.selected,
    required this.onSelected,
  });

  final String selected;
  final ValueChanged<String> onSelected;

  @override
  Widget build(BuildContext context) => Wrap(
    spacing: 8,
    children: [
      for (final MapEntry(key: level, value: text) in Profile.levels.entries)
        ChoiceChip(
          label: Text(text),
          selected: level == selected,
          onSelected: (_) => onSelected(level),
        ),
    ],
  );
}
