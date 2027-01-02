// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2027 KIM Hyunjae

module.exports = grammar({
  name: "navi",

  extras: ($) => [],

  externals: ($) => [$._newline, $._eof],

  conflicts: ($) => [[$._command_closed], [$._command_open]],

  rules: {
    source_file: ($) => optional($._section_closed),

    placeholder: ($) => /<[\p{L}\p{N}\p{M}_][\p{L}\p{N}\p{M}_-]*>/,

    tag_line: ($) => seq(/%[^\r\n]*/, $._line_end),

    dependency_line: ($) => seq(/@[^\r\n]*/, $._line_end),

    raycast_icon_line: ($) =>
      seq(token(prec(1, /; raycast\.icon:[^\r\n]*/)), $._line_end),

    comment_line: ($) => seq(/;[^\r\n]*/, $._line_end),

    description_line: ($) => seq(/#[^\r\n]*/, $._line_end),

    fence_line: ($) => seq(token(prec(1, /```[^\r\n]*/)), $._line_end),

    variable_definition: ($) =>
      seq(
        $._dollar,
        optional($._ws),
        alias($._dollar_body, $.variable_name),
        $._colon,
        optional(alias($._variable_command, $.command)),
        optional(seq($.option_separator, optional($._variable_options))),
        $._line_end,
      ),

    option_separator: ($) => "---",

    map_option: ($) =>
      seq(alias("--map", $.option_flag), $._option_space, $._option_word),

    preview_option: ($) =>
      seq(alias("--preview", $.option_flag), $._option_space, $._option_word),

    option: ($) =>
      choice(
        alias(choice("--multi", "--prevent-extra", "--expand"), $.option_flag),
        seq($.option_flag, $._option_space, $._option_word),
      ),

    // Entries are split by fence state variants so the grammar tracks whether
    // a `$...:` line is a variable definition or a command.
    entry: ($) =>
      choice(
        $._entry_closed_closed,
        $._entry_closed_open,
        $._entry_open_closed,
        $._entry_open_open,
      ),

    _entry_closed_closed: ($) =>
      seq($.description_line, optional($._lines_closed_closed)),

    _entry_closed_open: ($) => seq($.description_line, $._lines_closed_open),

    _entry_open_closed: ($) => seq($.description_line, $._lines_open_closed),

    _entry_open_open: ($) =>
      seq($.description_line, optional($._lines_open_open)),

    // A `%` line ends the entry before it. `_section_*` is the position after a
    // `%` line or at the start of the file, where lines belong to no entry;
    // `_entries_*` is the position after an entry. The suffix is the fence state.
    _section_closed: ($) =>
      choice(
        seq($._line_closed, optional($._section_closed)),
        seq($.fence_line, optional($._section_open)),
        $._entries_closed,
      ),

    _section_open: ($) =>
      choice(
        seq($._line_open, optional($._section_open)),
        seq($.fence_line, optional($._section_closed)),
        $._entries_open,
      ),

    _entries_closed: ($) =>
      choice(
        seq($.tag_line, optional($._section_closed)),
        seq(
          alias($._entry_closed_closed, $.entry),
          optional($._entries_closed),
        ),
        seq(alias($._entry_closed_open, $.entry), optional($._entries_open)),
      ),

    _entries_open: ($) =>
      choice(
        seq($.tag_line, optional($._section_open)),
        seq(alias($._entry_open_closed, $.entry), optional($._entries_closed)),
        seq(alias($._entry_open_open, $.entry), optional($._entries_open)),
      ),

    _lines_closed_closed: ($) =>
      choice(
        seq($._line_closed, optional($._lines_closed_closed)),
        seq($.fence_line, $._lines_open_closed),
      ),

    _lines_open_closed: ($) =>
      choice(
        seq($._line_open, $._lines_open_closed),
        seq($.fence_line, optional($._lines_closed_closed)),
      ),

    _lines_closed_open: ($) =>
      choice(
        seq($._line_closed, $._lines_closed_open),
        seq($.fence_line, optional($._lines_open_open)),
      ),

    _lines_open_open: ($) =>
      choice(
        seq($._line_open, optional($._lines_open_open)),
        seq($.fence_line, $._lines_closed_open),
      ),

    _line_closed: ($) =>
      choice(
        alias($._newline, $.blank_line),
        $.dependency_line,
        $.raycast_icon_line,
        $.comment_line,
        $.variable_definition,
        alias($._command_closed, $.command),
      ),

    _line_open: ($) =>
      choice(
        alias($._newline, $.blank_line),
        $.dependency_line,
        $.raycast_icon_line,
        $.comment_line,
        alias($._command_open, $.command),
      ),

    _command_closed: ($) =>
      seq(
        $._command_line_closed,
        repeat(choice($._command_line_closed, $._newline)),
      ),

    _command_open: ($) =>
      seq(
        $._command_line_open,
        repeat(choice($._command_line_open, $._newline)),
      ),

    _command_line_closed: ($) =>
      choice(
        seq(
          choice($._command_start, $.placeholder, $._lt),
          repeat(choice($._command_text, $.placeholder, $._lt)),
          $._line_end,
        ),
        seq($._dollar, optional($._ws), optional($._dollar_body), $._line_end),
      ),

    _command_line_open: ($) =>
      choice(
        seq(
          choice($._command_start, $.placeholder, $._lt),
          repeat(choice($._command_text, $.placeholder, $._lt)),
          $._line_end,
        ),
        seq(
          $._dollar,
          optional($._ws),
          repeat(choice($._dollar_segment_open, $.placeholder, $._lt)),
          $._line_end,
        ),
      ),

    _variable_command: ($) =>
      repeat1(
        choice(
          $._variable_text,
          $.placeholder,
          $._lt,
          $._backslash,
          $._dash,
          $._line_continuation,
        ),
      ),

    _variable_options: ($) =>
      repeat1(
        choice(
          $.map_option,
          $.preview_option,
          $.option,
          $._ws,
          $._line_continuation,
        ),
      ),

    _option_space: ($) => repeat1(choice($._ws, $._line_continuation)),

    // navi splits options with shellwords, so adjacent quoted and plain parts
    // form one word. Only a word with a single part is valid bash by itself;
    // `concatenation` keeps the others out of the bash injection.
    _option_word: ($) => choice($._option_part, $.concatenation),

    concatenation: ($) => seq($._option_part, repeat1($._option_part)),

    _option_part: ($) =>
      choice(
        seq(
          $._double_quote,
          optional(alias($._double_value, $.option_value)),
          $._double_quote,
        ),
        seq(
          $._single_quote,
          optional(alias($._single_value, $.option_value)),
          $._single_quote,
        ),
        alias($._plain_value, $.option_value),
      ),

    _double_value: ($) =>
      repeat1(
        choice(
          $.placeholder,
          $._double_text,
          $._escape,
          $._lt,
          $._line_continuation,
        ),
      ),

    _single_value: ($) =>
      repeat1(
        choice(
          $.placeholder,
          $._single_text,
          $._backslash,
          $._lt,
          $._line_continuation,
        ),
      ),

    _plain_value: ($) =>
      prec.right(
        repeat1(choice($.placeholder, $._plain_text, $._escape, $._lt)),
      ),

    _line_end: ($) => choice($._newline, $._eof),

    _command_start: ($) => /[^%#@;$\r\n<][^\r\n<]*/,

    _command_text: ($) => /[^\r\n<]+/,

    _dollar: ($) => /\$/,

    _dollar_body: ($) =>
      seq(
        choice($._dollar_segment, $.placeholder, $._lt),
        repeat(choice($._dollar_segment, $._ws, $.placeholder, $._lt)),
      ),

    _dollar_segment: ($) => /[^:\s\r\n<][^:\r\n<]*/,

    _dollar_segment_open: ($) => /[^\r\n<]+/,

    _colon: ($) => ":",

    _lt: ($) => "<",

    _variable_text: ($) => /[^\r\n<\\-]+/,

    _dash: ($) => "-",

    _backslash: ($) => "\\",

    _line_continuation: ($) => /\\\r?\n/,

    _ws: ($) => /[ \t]+/,

    _double_quote: ($) => '"',

    _single_quote: ($) => "'",

    _double_text: ($) => /[^"<\r\n\\]+/,

    _single_text: ($) => /[^'<\r\n\\]+/,

    _plain_text: ($) => /[^\s"'<\\]+/,

    _escape: ($) => /\\[^\r\n]/,

    option_flag: ($) => /--[A-Za-z][A-Za-z0-9-]*/,
  },
});
