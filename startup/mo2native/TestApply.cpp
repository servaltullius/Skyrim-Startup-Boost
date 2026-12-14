// The generated Direct.inc embeds the pinned, untouched readMeta body with
// its clock supplied by the caller. No edited game or real configuration.
#include "Startup.h"
#include <QTemporaryDir>
#include <QTextStream>
#include <cstdio>
#include <stdexcept>
#include <cstdlib>

namespace MoStartup {
struct CategoryFactory {
  static CategoryFactory& instance() {
    static CategoryFactory test;
    return test;
  }
  bool categoryExists(int id) const { return id>0 && id!=7777; }
};

struct Model : Snapshot {
  bool m_MetaInfoChanged = true;
  std::set<int> m_Categories;
  int m_PrimaryCategory = -1;
  void direct(const QDateTime& clock) {
    using namespace MOBase;
#include "Direct.inc"
  }
  void apply(Snapshot& data, const QDateTime& clock) {
#include "TestApply.inc"
  }
  bool same(const Model& other) const {
    return sameValues(other) && m_Categories==other.m_Categories &&
           m_PrimaryCategory == other.m_PrimaryCategory && !m_MetaInfoChanged &&
           !other.m_MetaInfoChanged;
  }
};

inline void require(bool ok) {
  if (!ok) throw std::runtime_error("case failed");
}

static void special() {
  QTemporaryDir dir;
  require(dir.isValid());
  const auto name=dir.path();
  const auto file=name+"/meta.ini";
  auto write=[&](const QByteArray& raw){
    QFile out(file);
    require(out.open(QIODevice::WriteOnly));
    require(out.write(raw)==raw.size());
    out.close();
  };
  const auto game=QStringLiteral("SkyrimSE");
  Scan s;
  Snapshot missing;
  missing.read(name,game);
  { Handoff bind(missing,s); require(!Handoff::take(name,game)); }
  const QByteArray first="[General]\nversion=1.0\nmodid=45\ncategory=\"2,7777,3,-9\"\n"
                         "hasCustomURL=false\nignoredVersion=1.3\n";
  write(first);
  Snapshot staged;
  staged.read(name,game);
  require(staged.valid && staged.identity && staged.noTweaks && staged.useCurrentTime);
  {
    Handoff slot(staged,s);
    require(!Handoff::take(name+"/else",game));
    require(Handoff::take(name,game)==&staged);
    require(!Handoff::take(name,game));
  }
  require(!Handoff::take(name,game));
  { Handoff slot(staged,s);require(!Handoff::take(name,"Different")); }
  const auto fixed=QDateTime::fromString("2026-01-25T14:03:33.798Z",Qt::ISODate);
  Model raw;
  raw.m_Path=name;
  raw.m_GameName=game;
  raw.direct(fixed);
  Model result;
  result.m_Path=name;
  result.apply(staged,fixed);
  require(raw.same(result) && raw.m_Categories==std::set<int>({2,3}) && raw.m_PrimaryCategory==2);
  require(raw.m_NexusLastModified.isValid());
  // Replace the file with an equally sized different input. Restore write time.
  QFileInfo old(file);
  const auto time=old.lastModified();
  require(QFile::rename(file,file+".held"));
  auto second=first;
  second.replace("1.0","1.1");
  write(second);
  QFile edit(file);
  require(edit.open(QIODevice::ReadWrite));
  require(edit.setFileTime(time,QFileDevice::FileModificationTime));
  edit.close();
  { Handoff slot(staged,s); require(!Handoff::take(name,game)); }
  write(first+"nexusLastModified=\n[INI%20Tweaks]\nsize=1\n1\\name=Extra.ini\n");
  Snapshot tweaks;
  tweaks.read(name,game);
  require(!tweaks.noTweaks && !tweaks.useCurrentTime && !tweaks.nexusModified(fixed).isValid());
  tweaks.valid=false;
  {Handoff slot(tweaks,s);require(!Handoff::take(name,game));}
  require(s.staged==1 && s.fallback==4);
}
} // namespace MoStartup

int main(int argc,char** argv) {
  using namespace MoStartup;
  QCoreApplication app(argc,argv);
  try {
    special();
    if(app.arguments().size()!=2)return 1;
    QDir root(app.arguments()[1]);
    std::vector<QString> paths;
    for (auto& f: root.entryInfoList(QDir::Dirs|QDir::NoDotAndDotDot,QDir::Name)) {
      require(!f.isSymLink() && f.fileName().startsWith("m"));
      paths.push_back(f.absoluteFilePath());
    }
    require(!paths.empty());
    const auto game=QStringLiteral("SkyrimSE");
    const auto now=QDateTime::currentDateTimeUtc();
    unsigned matched=0, mismatches=0, withSettings=0;
    QElapsedTimer clock;
    clock.start();
    auto batch=readBatch(paths,game,6);
    const auto ms=clock.nsecsElapsed()/1000000.0;
    Scan scan;
    for(auto& data:batch) {
      Handoff slot(data,scan);
      Model original, candidate;
      candidate.m_Path=original.m_Path=data.m_Path;
      original.m_GameName=candidate.m_GameName=game;
      original.direct(now);
      if(auto* hit=Handoff::take(data.m_Path,game)) candidate.apply(*hit,now);
      else candidate.direct(now);
      if(!candidate.same(original)) ++mismatches; else ++matched;
      if(!original.m_PluginSettings.empty())++withSettings;
    }
    std::printf("{\"matched\":%u,\"mismatches\":%u,\"with_settings\":%u,\"staged\":%d,"
                "\"failed\":%d,\"fallback\":%d,\"special\":true,\"batch_ms\":%.4f}\n",
                matched,mismatches,withSettings,scan.staged,scan.failed,scan.fallback,ms);
    return mismatches?3:0;
  } catch(const std::exception& e) {
    std::fprintf(stderr,"%s\n",e.what());
    return 2;
  }
}
