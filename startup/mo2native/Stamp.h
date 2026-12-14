#pragma once
#include <Windows.h>
#include <QDir>
#include <QString>
#include <optional>

namespace MoStartup {
// A reused empty result is scoped to a single ModInfo instance. Inspect the
// file's change time and identity as well as its size and last write time.
struct Identity {
  LONGLONG changed, written, bytes;
  DWORD volume, idHigh, idLow;
  bool operator==(const Identity&) const = default;
};
using Stamp = std::optional<Identity>;
inline Stamp stamp(const QString& path) {
  const QString name=QDir::toNativeSeparators(path + "/meta.ini");
  const auto h=CreateFileW(reinterpret_cast<LPCWSTR>(name.utf16()),
        FILE_READ_ATTRIBUTES, FILE_SHARE_READ|FILE_SHARE_WRITE|FILE_SHARE_DELETE,
        nullptr, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT, nullptr);
  if (h==INVALID_HANDLE_VALUE) return std::nullopt;
  FILE_BASIC_INFO basic{};
  BY_HANDLE_FILE_INFORMATION details{};
  bool valid = GetFileInformationByHandleEx(h,FileBasicInfo,&basic,sizeof basic) &&
               GetFileInformationByHandle(h,&details);
  CloseHandle(h);
  if (!valid || !basic.ChangeTime.QuadPart ||
      (basic.FileAttributes & (FILE_ATTRIBUTE_REPARSE_POINT|FILE_ATTRIBUTE_DIRECTORY)) ||
      (!details.nFileIndexHigh && !details.nFileIndexLow))
    return std::nullopt;
  return Identity{basic.ChangeTime.QuadPart,basic.LastWriteTime.QuadPart,
        (LONGLONG(details.nFileSizeHigh)<<32)|details.nFileSizeLow,
        details.dwVolumeSerialNumber,details.nFileIndexHigh,details.nFileIndexLow};
}
} // namespace MoStartup
