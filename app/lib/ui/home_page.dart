import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../state/app_state.dart';
import 'capture.dart';
import 'progress_tab.dart';
import 'servers_dialog.dart';
import 'today_tab.dart';
import 'widgets.dart';
import 'words_tab.dart';

/// The tabs. "Capture" is a button in the bar, not a tab: it opens the camera.
class HomePage extends StatefulWidget {
  const HomePage({super.key});

  @override
  State<HomePage> createState() => _HomePageState();
}

class _HomePageState extends State<HomePage> {
  static const _capture = 1;
  int _index = 0;

  void _select(int index) {
    if (index == _capture) {
      captureWord(context);
    } else {
      setState(() => _index = index);
    }
  }

  @override
  Widget build(BuildContext context) {
    final state = context.watch<AppState>();
    final Widget body;
    if (state.profile == null || state.progress == null) {
      body = state.error == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                MessageCard(
                  icon: Icons.cloud_off_outlined,
                  title: 'Your words were not loaded',
                  text: state.error!,
                  button: 'Try again',
                  onPressed: state.refresh,
                ),
                TextButton(
                  onPressed: () => showServersDialog(context),
                  child: const Text('Server addresses'),
                ),
                TextButton(
                  onPressed: state.logOut,
                  child: const Text('Log out'),
                ),
              ],
            );
    } else {
      body = RefreshIndicator(
        onRefresh: state.refresh,
        child: switch (_index) {
          0 => TodayTab(onShowWords: () => _select(2)),
          2 => const WordsTab(),
          _ => const ProgressTab(),
        },
      );
    }
    return Scaffold(
      body: SafeArea(child: body),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: _select,
        destinations: const [
          NavigationDestination(
            icon: Icon(Icons.wb_sunny_outlined),
            label: 'Today',
          ),
          NavigationDestination(
            icon: Icon(Icons.photo_camera_outlined),
            label: 'Capture',
          ),
          NavigationDestination(
            icon: Icon(Icons.menu_book_outlined),
            label: 'Words',
          ),
          NavigationDestination(icon: Icon(Icons.bar_chart), label: 'Progress'),
        ],
      ),
    );
  }
}
