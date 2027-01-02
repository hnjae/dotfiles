// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2027 KIM Hyunjae

module.exports = grammar({
  name: "navi",

  extras: ($) => [],

  externals: ($) => [$._newline, $._eof],

  conflicts: ($) => [[$._command_closed], [$._command_open]],

  rules: {
    source_file: ($) =>
      choice(
        seq(optional($._lines_closed_closed), optional($._entries_closed)),
        seq($._lines_closed_open, optional($._entries_open)),
      ),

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
        alias($._dollar_segment, $.variable_name),
        $._colon,
        optional(alias($._variable_command, $.command)),
        optional(seq($.option_separator, optional($._variable_options))),
        $._line_end,
      ),

    option_separator: ($) => "---",

    map_option: ($) => seq($._map_flag, $._bash_option_value),

    preview_option: ($) => seq($._preview_flag, $._bash_option_value),

    option: ($) => seq($._option_flag, $._ws, $._generic_option_value),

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

    _entries_closed: ($) =>
      choice(
        seq(
          alias($._entry_closed_closed, $.entry),
          optional($._entries_closed),
        ),
        seq(alias($._entry_closed_open, $.entry), optional($._entries_open)),
      ),

    _entries_open: ($) =>
      choice(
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
        $.tag_line,
        $.dependency_line,
        $.raycast_icon_line,
        $.comment_line,
        $.variable_definition,
        alias($._command_closed, $.command),
      ),

    _line_open: ($) =>
      choice(
        alias($._newline, $.blank_line),
        $.tag_line,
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
        seq(
          $._dollar,
          optional($._ws),
          repeat(choice($._dollar_segment, $.placeholder, $._lt)),
          $._line_end,
        ),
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
          alias($._standalone_flag, $.option),
          $._ws,
          $._line_continuation,
        ),
      ),

    _bash_option_value: ($) =>
      choice(
        seq(
          $._double_quote,
          alias($._bash_double_value, $.option_value),
          $._double_quote,
        ),
        seq(
          $._single_quote,
          alias($._bash_single_value, $.option_value),
          $._single_quote,
        ),
        alias($._bash_plain_value, $.option_value),
      ),

    _bash_double_value: ($) =>
      repeat1(choice($.placeholder, $._bash_double_text, $._lt)),

    _bash_single_value: ($) =>
      repeat1(choice($.placeholder, $._bash_single_text, $._lt)),

    _bash_plain_value: ($) =>
      repeat1(choice($.placeholder, $._bash_plain_text, $._lt)),

    _generic_option_value: ($) =>
      repeat1(
        choice(
          $.placeholder,
          $._generic_double_quoted,
          $._generic_single_quoted,
          $._generic_plain_text,
          $._lt,
        ),
      ),

    _line_end: ($) => choice($._newline, $._eof),

    _command_start: ($) => /[^%#@;$\r\n<][^\r\n<]*/,

    _command_text: ($) => /[^\r\n<]+/,

    _dollar: ($) => /\$/,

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

    _bash_double_text: ($) => /[^"<\r\n]+/,

    _bash_single_text: ($) => /[^'<\r\n]+/,

    _bash_plain_text: ($) => /[^\s"'<\r\n]+/,

    _map_flag: ($) => token(/--map[ \t]+/),

    _preview_flag: ($) => token(/--preview[ \t]+/),

    _standalone_flag: ($) => token(prec(1, /--(?:multi|prevent-extra|expand)/)),

    _option_flag: ($) => /--[A-Za-z][A-Za-z0-9-]*/,

    _generic_double_quoted: ($) => /"([^"\\\r\n]|\\.)*"/,

    _generic_single_quoted: ($) => /'[^'\r\n]*'/,

    _generic_plain_text: ($) => /[^\s"'<\r\n]+/,
  },
});
