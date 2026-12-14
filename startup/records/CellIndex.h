#pragma once
#include "RecordReader.h"
#include <string>
#include <utility>

namespace startup::records {
struct Cell {
    U32 rawID;
    bool found;
    std::string edid;
    bool operator==(const Cell&) const = default;
};
struct CellIndex {
    std::vector<Cell> list;
    Totals stats{};
    std::vector<unsigned char> scratch;

    bool read(Bytes input) {
        list.clear();
        stats = {};
        const bool ok = scan(input, [&](const Record& rec) {
            if (rec.type != tag("CELL")) return true;
            if (!rec.id || (rec.flags & 0x1000) || list.size() >= 500000) return false;
            Bytes bytes;
            if (!payload(rec, scratch, bytes, stats)) return false;
            Cell cell{ rec.id, false, {} };
            const bool complete = fields(bytes, [&](U32 type, Bytes data) {
                if (type != tag("EDID")) return true;
                if (cell.found || data.empty() || data.size() > 512 || data.back() != 0 ||
                    std::memchr(data.data(), 0, data.size() - 1)) return false;
                cell.found = true;
                cell.edid.assign(reinterpret_cast<const char*>(data.data()), data.size() - 1);
                return true;
            });
            if (!complete) return false;
            list.push_back(std::move(cell));
            return true;
        }, stats);
        if (!ok) list.clear();
        return ok;
    }
};
}  // namespace startup::records
