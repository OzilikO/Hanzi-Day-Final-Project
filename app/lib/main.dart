import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import 'services/ai_api.dart';
import 'services/cloud_api.dart';
import 'services/device_store.dart';
import 'services/hands.dart';
import 'services/handwriting.dart';
import 'services/lips.dart';
import 'services/photo_model.dart';
import 'services/voice.dart';
import 'state/app_state.dart';
import 'ui/auth_page.dart';
import 'ui/home_page.dart';
import 'ui/theme.dart';

/// HanziDay: photograph an object, learn its Chinese word, say it, write it,
/// and review it at the right time. EE471 final project.
void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final state = AppState(
    store: DeviceStore(),
    cloud: CloudApi(baseUrl: DeviceStore.defaultCloudUrl),
    ai: AiApi(baseUrl: DeviceStore.defaultAiUrl),
    voice: PhoneVoice(),
    handwriting: MlKitHandwriting(),
    photoModel: RtDetrModel(),
    handCamera: MediaPipeHands(),
    lipCamera: MediaPipeLips(),
  );
  state.start();
  runApp(HanziDayApp(state: state));
}

class HanziDayApp extends StatelessWidget {
  const HanziDayApp({super.key, required this.state});

  final AppState state;

  @override
  Widget build(BuildContext context) => ChangeNotifierProvider.value(
    value: state,
    child: MaterialApp(
      title: 'HanziDay',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(),
      home: const _Start(),
    ),
  );
}

/// Login or home, depending on the session.
class _Start extends StatefulWidget {
  const _Start();

  @override
  State<_Start> createState() => _StartState();
}

class _StartState extends State<_Start> {
  late final AppState _state = context.read<AppState>();

  @override
  void initState() {
    super.initState();
    _state.addListener(_closePagesAfterLogout);
  }

  @override
  void dispose() {
    _state.removeListener(_closePagesAfterLogout);
    super.dispose();
  }

  /// The login can end on any page, e.g. when the token was ended elsewhere.
  void _closePagesAfterLogout() {
    if (_state.session == Session.loggedOut) {
      Navigator.of(context).popUntil((route) => route.isFirst);
    }
  }

  @override
  Widget build(BuildContext context) =>
      switch (context.select((AppState state) => state.session)) {
        Session.loading => const Scaffold(
          body: Center(child: CircularProgressIndicator()),
        ),
        Session.loggedOut => const AuthPage(),
        Session.loggedIn => const HomePage(),
      };
}
