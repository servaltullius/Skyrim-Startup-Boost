// Isolated test on copies. Output contains counts and times only.
#include "Snapshot.h"
#include <QCoreApplication>
#include <QDir>
#include <QElapsedTimer>
#include <QJsonDocument>
#include <QJsonArray>
#include <QJsonObject>
#include <cstdio>

int main(int argc, char** argv) {
  QCoreApplication app(argc, argv);
  const auto args=app.arguments();
  if (args.size()!=4) return 10;
  QDir folder(args[1]);
  const unsigned count=args[2].toUInt(), laps=args[3].toUInt();
  if (count<2 || count>12 || laps<1 || laps>500 || !folder.exists()) return 11;
  std::vector<QString> paths;
  for (auto&& dir : folder.entryInfoList(QDir::Dirs | QDir::NoDotAndDotDot,QDir::Name)) {
    if (dir.isSymLink() || !dir.fileName().startsWith("m")) return 12;
    paths.push_back(dir.absoluteFilePath());
  }
  if (paths.empty()) return 13;
  const auto game = QStringLiteral("SkyrimSE");
  QElapsedTimer timer;
  QJsonArray rows;
  unsigned errors=0, invalid=0;
  for (unsigned i=0; i<laps; ++i) {
    auto run=[&](unsigned threads, double& ms) {
      timer.start();
      auto out=MoStartup::readBatch(paths,game,threads);
      ms=timer.nsecsElapsed()/1.0e6;
      return out;
    };
    double a=0,b=0;
    std::vector<MoStartup::Snapshot> before,after;
    if (i%2) {after=run(count,b);before=run(1,a);}
    else {before=run(1,a);after=run(count,b);}
    unsigned tweaks=0, settings=0, timeDefaults=0;
    const auto now = QDateTime::currentDateTimeUtc();
    for (size_t k=0;k<before.size();++k) {
      if (!before[k].valid || !after[k].valid) {
        invalid++;
        if (before[k].valid!=after[k].valid) errors++;
        continue;
      }
      if (!before[k].sameValues(after[k]) ||
          before[k].nexusModified(now) != after[k].nexusModified(now)) errors++;
      if (before[k].useCurrentTime) timeDefaults++;
      if (!before[k].noTweaks) tweaks++;
      if (!before[k].m_PluginSettings.empty()) settings++;
    }
    rows.append(QJsonObject{{"serial_ms",a},{"parallel_ms",b},
                            {"time_defaults",int(timeDefaults)},{"tweaks",int(tweaks)},{"settings",int(settings)}});
    if (errors) break;
  }
  const auto output=QJsonDocument(QJsonObject{
      {"count",int(paths.size())},{"threads",int(count)},{"runs",rows},
      {"invalid_reads",int(invalid)},{"mismatches",int(errors)}}).toJson();
  std::fwrite(output.data(),1,output.size(),stdout);
  return errors ? 14 : 0;
}
