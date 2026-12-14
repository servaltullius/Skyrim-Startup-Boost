#pragma once
#include <algorithm>
#include <cstdint>
#include <filesystem>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>

namespace StartupBatch
{
	// Set once, before the first project. A reference run uses the original algorithms.
	inline bool reference()
	{
		static const bool enabled = [] {
			std::error_code ec;
			const bool found = std::filesystem::exists("Data/SKSE/Plugins/OARStartup.reference", ec);
			return found || bool(ec);
		}();
		return enabled;
	}

	// Owned strings survive hkArray growth. Match exact bytes and retain the
	// first occurrence, just as the original forward scan does.
	struct Names
	{
		std::unordered_map<std::string, std::uint16_t> first;
		std::uint32_t indexed{};
		std::uint32_t queries{};

		template <class Entries>
		std::optional<std::uint16_t> find(const Entries& entries, std::string_view path)
		{
			const auto limit = entries.size();
			if (limit < indexed) {
				first.clear();
				indexed = 0;
			}
			if (!indexed) first.reserve(limit);
			while (indexed < limit) {
				if (const char* s = entries[indexed].data())
					first.try_emplace(s, static_cast<std::uint16_t>(indexed));
				++indexed;
			}
			++queries;
			const auto it = first.find(std::string(path));
			if (it == first.end()) return std::nullopt;
			return it->second;
		}
	};

	// With equal priorities std::sort may permute ties. Replay the same number
	// of sorts for those lists only. All distinct priorities have one order.
	template <class Items, class Priority>
	void refresh(Items& items, std::size_t repetitions, Priority priority)
	{
		if (items.size() < 2 || !repetitions) return;
		const auto sort = [&] {
			std::ranges::sort(items, [&](const auto& l, const auto& r) {
				return priority(l) > priority(r);
			});
		};
		sort();
		if (repetitions < 2) return;
		if (std::ranges::adjacent_find(items, [&](const auto& l, const auto& r) {
			return priority(l) == priority(r);
		}) != items.end()) {
			while (--repetitions) sort();
		}
	}
}
