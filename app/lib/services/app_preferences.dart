import 'app_data.dart';

class AppPreferences {
  AppPreferences({AppDataMigration? data}) : _data = data ?? AppDataMigration();

  final AppDataMigration _data;

  Future<int> defaultTab() async {
    final value = (await _data.readPreferences())['default_tab'];
    return value is int && value >= 0 && value < 8 ? value : 0;
  }

  Future<void> setDefaultTab(int index) async {
    final current = await _data.readPreferences();
    current['default_tab'] = index;
    await _data.writePreferences(current);
  }
}
