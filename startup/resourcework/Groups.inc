    using Candidates = startup::InlineSet<SubtitleID, FlatSet<SubtitleID>>;
    using Variants = startup::InlineSet<std::string, FlatSet<std::string>>;
    using Alternatives = startup::InlineMap<Language, Variants, FlatMap<Language, Variants>>;
    using CompactIndex = FlatMap<std::string, Candidates>;
    using CompactStrings = FlatMap<SubtitleID, Alternatives>;
    void ReadCompact(CompactIndex& index, CompactStrings& rows) const;
    void BuildCompact();
    std::uint64_t TraceShape() const;
