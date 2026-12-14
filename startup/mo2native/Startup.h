#pragma once
#include "Snapshot.h"
#include <QElapsedTimer>
#include <QCoreApplication>
#include <QFile>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLibrary>
#include <future>
#include <chrono>

namespace MoStartup {

struct Attempt {
  QString path, mode;
};
inline const Attempt& attempt() {
  static const Attempt session=[]() -> Attempt {
    // Empty by default. A private benchmark build may opt in to a local
    // directory. Do not change user, system or launcher environment settings.
    const QString base = QString::fromUtf8(u8R"mo2()mo2");
    if (base.isEmpty() || !QDir::isAbsolutePath(base)) return {};
    QFile sequence(base+"/current");
    if (!sequence.open(QIODevice::ReadOnly) || sequence.size()!=2) return {};
    const auto tag=sequence.readAll();
    if (tag.size()!=2 || tag[0]!='B' || tag[1]<'1' || tag[1]>'8') return {};
    const auto dir=base+"/"+QString::fromLatin1(tag);
    QFile choice(dir+"/native.mode");
    if (!choice.open(QIODevice::ReadOnly) || choice.size()!=5) return {};
    const auto mode=choice.readAll();
    if ((mode!="check" && mode!="trial") || QFileInfo::exists(dir+"/launch-native.json"))
      return {};
    return {dir,QString::fromLatin1(mode)};
  }();
  return session;
}
inline bool checking() { return attempt().mode=="check"; }
inline bool enabled() { return !attempt().mode.isEmpty(); }

struct FolderJob {
  QLibrary api;
  std::jthread worker;
  std::future<void> scanned;
  DWORD code = 1;
  double ms=0;
  DWORD directories=0;
  using Start = DWORD (WINAPI *)(LPCWSTR,DWORD,LPCWSTR const*);

  void begin(const QDir& mods,const std::vector<QString>& paths) {
    if (!enabled() || paths.empty() || paths.size()>100000) return;
    api.setFileName(QCoreApplication::applicationDirPath()+"/usvfs_x64.dll");
    auto start=reinterpret_cast<Start>(api.resolve("usvfsStartupPrepareFoldersV1"));
    if (!start) return;
    auto root=QDir::toNativeSeparators(mods.absolutePath()).toStdWString();
    std::vector<std::wstring> names;
    names.reserve(paths.size());
    for (const auto& path:paths) {
      const auto i=path.lastIndexOf('/');
      if (i<=0 || QDir::toNativeSeparators(path.left(i)).toStdWString()!=root) return;
      names.push_back(path.mid(i+1).toStdWString());
    }
    directories=static_cast<DWORD>(names.size());
    try {
      std::promise<void> signal;
      scanned=signal.get_future();
      worker=std::jthread([this,start,root=std::move(root),names=std::move(names),
                           signal=std::move(signal)](std::stop_token stop) mutable {
        try {
          std::vector<LPCWSTR> data;
          data.reserve(names.size());
          for (const auto& name:names) data.push_back(name.c_str());
          QElapsedTimer clock;
          clock.start();
          code=start(root.c_str(),directories,data.data());
          ms=clock.nsecsElapsed()/1e6;
        } catch (...) { code=11; }
        const bool hold=code==0;
        signal.set_value();
        // Do not access FolderJob after publishing completion. The system
        // ties the directory change notification to this thread. Keep the
        // owner alive through handoff, bounded by the scanner's 15 s lease.
        if (hold) {
          names.clear();
          const auto expiry=std::chrono::steady_clock::now()+std::chrono::seconds(15);
          while (!stop.stop_requested() && std::chrono::steady_clock::now()<expiry)
            std::this_thread::sleep_for(std::chrono::milliseconds(32));
        }
      });
    } catch (const std::system_error&) { code=12; }
  }
  void finish() {
    if (!enabled()) return;
    QElapsedTimer clock;
    clock.start();
    if (worker.joinable()) {
      scanned.get();
      if (code==0) {
        // Only one successful scan is possible for this instance. A main
        // thread-local owner requests stop and joins on earlier shutdown.
        static thread_local std::jthread retained;
        retained=std::move(worker);
      } else {
        worker.join();
      }
    }
    const double wait=clock.nsecsElapsed()/1e6;
    QFile out(attempt().path+"/folder-native.json");
    if (!out.open(QIODevice::WriteOnly|QIODevice::NewOnly)) return;
    out.write(QJsonDocument(QJsonObject{
        {"mo_pid",QCoreApplication::applicationPid()},{"count",int(directories)},
        {"code",int(code)},{"ms",ms},{"wait_ms",wait}
    }).toJson());
  }
  ~FolderJob() { if (worker.joinable()) worker.join(); }
};

struct Scan {
  int staged=0, fallback=0, failed=0, compared=0, different=0, clean=0;
  double batch_ms=0;
  void finish(size_t names, double total_ms) {
    if (!enabled()) return;
    const QString trace=attempt().path+"/launch-native.json";
    QFile out(trace);
    if (!out.open(QIODevice::WriteOnly|QIODevice::NewOnly)) return;
    out.write(QJsonDocument(QJsonObject{
      {"mo_pid",QCoreApplication::applicationPid()},{"entries",int(names)},
      {"staged",staged},{"fallback",fallback},{"failed",failed},{"compared",compared},
      {"different",different},{"clean",clean},{"batch_ms",batch_ms},{"total_ms",total_ms}
    }).toJson());
  }
};

// Constructor handoff lives only on the thread that builds the model.
// Reentrant calls and unrelated objects take the unmodified readMeta path.
struct Handoff {
  Snapshot& input;
  Scan& stats;
  Handoff* previous;
  bool consumed = false;
  static inline thread_local Handoff* current=nullptr;

  Handoff(Snapshot& value,Scan& scan):input(value),stats(scan),previous(current) {
    current=this;
  }
  ~Handoff() { current=previous; }
  Handoff(const Handoff&)=delete;

  static Snapshot* take(const QString& name,const QString& game) {
    auto* slot = current;
    if (!slot || slot->consumed || slot->input.m_Path!=name) return nullptr;
    slot->consumed=true;
    auto& s=slot->stats;
    auto& value=slot->input;
    if (!value.valid || !value.identity || value.initialGame!=game ||
        value.identity!=stamp(name) || !value.m_HasCustomURL.has_value()) {
      ++s.fallback;
      if (!value.valid) ++s.failed;
      return nullptr;
    }
    if (checking()) {
      Snapshot plain;
      plain.read(name,game);
      ++s.compared;
      if (!plain.valid || !value.sameValues(plain)) {
        ++s.different;
        ++s.fallback;
        return nullptr;
      }
    }
    ++s.staged;
    if (value.noTweaks) ++s.clean;
    return &value;
  }
};

inline void loadMods(const std::vector<QString>& paths, const QString& game,
                     size_t count, auto create) {
  Scan stats;
  QElapsedTimer timer;
  timer.start();
  const auto readers = unsigned(std::min<size_t>(count,6));
  auto values=readBatch(paths,game,readers);
  stats.batch_ms=timer.nsecsElapsed()/1e6;
  for (size_t i=0;i<values.size();++i) {
    Handoff active(values[i],stats);
    create(paths[i]);
  }
  stats.finish(paths.size(),timer.nsecsElapsed()/1e6);
}
} // namespace MoStartup
