// The functions of MO2 2.5.2 that use its one QSettings object while it starts a program. The main thread
// walks the executables and stores the settings. TestSettings.exe refresh|diagnosis|writer <seconds>
// refresh: ten threads ask for archive_parsing_experimental, once for each mod.
// diagnosis: one thread asks whether a plugin is enabled.
// writer: one thread stores values of a plugin without a sync, and the main thread also handles its events. Qt saves
// those values later, in an event that does not take the lock of MO2.
// settingsutilities.h and .cpp and Bodies.inc are the source of MO2, before or after the change.
// Ends with 3 after a wrong answer.
#include "settingsutilities.cpp"

#include <QCoreApplication>
#include <QTemporaryDir>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <map>
#include <set>
#include <stdexcept>
#include <string_view>
#include <thread>
#include <vector>

struct MyException : std::runtime_error
{
  explicit MyException(const QString& text) : std::runtime_error(text.toStdString()) {}
};
struct Settings
{
  mutable QSettings m_Settings;
  bool archiveParsing() const;
  std::vector<std::map<QString, QVariant>> executables() const;
  QSettings::Status sync() const;
};
struct PluginSettings
{
  QSettings& m_Settings;
  std::set<QString> m_PluginSettings;
  QVariant persistent(const QString& pluginName, const QString& key, const QVariant& def) const;
  void setPersistent(const QString& pluginName, const QString& key, const QVariant& value, bool sync);
};
#include "Bodies.inc"

int main(int argc, char** argv)
{
  QCoreApplication app(argc, argv);
  if (argc != 3) return 2;
  const bool refresh = std::string_view(argv[1]) == "refresh", writer = std::string_view(argv[1]) == "writer";
  QTemporaryDir folder;
  Settings settings{QSettings(folder.filePath("ModOrganizer.ini"), QSettings::IniFormat)};
  PluginSettings plugins{settings.m_Settings, {"Root Builder"}};
  set(settings.m_Settings, "Settings", "archive_parsing_experimental", true);
  set(settings.m_Settings, "PluginPersistance", "Root Builder/enabled", QVariant(true));
  {
    ScopedWriteArray programs(settings.m_Settings, "customExecutables", 12);
    for (int i = 0; i < 12; ++i) {
      programs.next();
      for (const auto* name : {"title", "binary", "arguments", "workingDirectory"}) programs.set(name, i);
    }
  }
  settings.sync();
  const auto expected = settings.executables();

  std::atomic<bool> stop{false};
  std::atomic<long long> asked{0}, wrong{expected.size() != 12};
  std::vector<std::thread> threads;
  for (int i = 0; i < (refresh ? 10 : 1); ++i)
    threads.emplace_back([&] {
      while (!stop && writer) plugins.setPersistent("Root Builder", "last", ++asked, false);
      while (!stop) {
        wrong += !(refresh ? settings.archiveParsing() : plugins.persistent("Root Builder", "enabled", false).toBool());
        ++asked;
      }
    });
  const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(std::atoi(argv[2]));
  int walks = 0;
  for (; std::chrono::steady_clock::now() < end; ++walks) {
    wrong += settings.executables() != expected;
    if (writer) app.processEvents(); else settings.sync();
  }
  stop = true;
  for (auto& thread : threads) thread.join();
  if (writer) {
    settings.sync();
    wrong += plugins.persistent("Root Builder", "last", 0).toLongLong() != asked;
    QFile::copy(folder.filePath("ModOrganizer.ini"), folder.filePath("saved.ini"));  // Another name, so Qt reads the file.
    wrong += QSettings(folder.filePath("saved.ini"), QSettings::IniFormat).value("PluginPersistance/Root Builder/last").toLongLong() != asked;
  }
  std::printf("wrong answers %lld\n", wrong.load());
  std::fprintf(stderr, "%d walks, %lld questions\n", walks, asked.load());
  return wrong ? 3 : 0;
}
