#include <Startup.h>
#include <cstdio>
#include <QDirIterator>
#include <QTemporaryFile>
int main(int argc, char** argv) {
  QCoreApplication app(argc,argv);
  if (app.arguments().size()!=2 || !MoStartup::checking()) return 1;
  QDir mods(app.arguments()[1]);
  std::vector<QString> paths;
  if (!mods.exists() || mods.dirName()!="metadata-fixture") return 2;
  QDirIterator it(mods.absolutePath(),QDir::Dirs|QDir::NoDotAndDotDot);
  while(it.hasNext()) paths.push_back(QDir(it.next()).absolutePath());
  if(paths.empty())return 3;
  MoStartup::FolderJob job;
  job.begin(mods,paths);
  int staged=0;
  const auto game=QStringLiteral("SkyrimSE");
  MoStartup::loadMods(paths,game,6,[&](const auto& p) {
    if(MoStartup::Handoff::take(p,game)) staged++;
  });
  job.finish();
  std::printf("checked %d of %d, directory code %u, duration %.2f ms\n",staged,
          int(paths.size()),unsigned(job.code),job.ms);
  ::Sleep(100);
  struct Result { std::uint64_t files,dirs,enabled,reused; unsigned char bytes[32]; };
  static_assert(sizeof(Result)==64);
  Result result{};
  using Inspect = DWORD (WINAPI*)(DWORD,LPCWSTR const*,DWORD,void*);
  const auto inspect=reinterpret_cast<Inspect>(job.api.resolve("usvfsStartupInventoryV1"));
  if(!inspect) return 5;
  QString chosen=QDir::toNativeSeparators(mods.absolutePath());
  const auto root=chosen.toStdWString();
  const auto directory=root.substr(0,root.rfind(L'\\'));
  const auto source=directory+L"\\folders-fixture.txt";
  const auto base=directory+L"\\mock-data";
  const auto over=directory+L"\\mock-output";
  LPCWSTR list[]={L"catalog",source.c_str(),root.c_str(),base.c_str(),over.c_str(),L"SKSE"};
  auto status=inspect(6,list,sizeof result,&result);
  std::printf("status=%u reused=%llu enabled=%llu\n",unsigned(status),result.reused,result.enabled);
  if (status!=0 || result.reused!=paths.size() || result.enabled!=paths.size())return 6;
  QTemporaryFile writer(mods.absoluteFilePath("local-test-XXXXXX.tmp"));
  if(!writer.open() || writer.write("proof")!=5 || !writer.flush()) return 7;
  ::Sleep(100);
  const auto dirty=inspect(6,list,sizeof result,&result);
  std::printf("after change=%u\n",unsigned(dirty));
  if(dirty!=54)return 8;
  return (job.code==0 && staged>0 && job.directories==paths.size()) ? 0:4;
}
