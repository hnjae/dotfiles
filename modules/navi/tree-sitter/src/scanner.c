// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2027 KIM Hyunjae

// Tree-sitter regexes have no end-of-file assertion, so a mandatory line
// terminator that also accepts EOF needs a scanner.

#include "tree_sitter/parser.h"

enum TokenType {
  NEWLINE,
  EOF_TOKEN,
};

void *tree_sitter_navi_external_scanner_create(void) {
  return NULL;
}

void tree_sitter_navi_external_scanner_destroy(void *payload) {
  (void)payload;
}

unsigned tree_sitter_navi_external_scanner_serialize(void *payload,
                                                      char *buffer) {
  (void)payload;
  (void)buffer;
  return 0;
}

void tree_sitter_navi_external_scanner_deserialize(void *payload,
                                                    const char *buffer,
                                                    unsigned length) {
  (void)payload;
  (void)buffer;
  (void)length;
}

bool tree_sitter_navi_external_scanner_scan(void *payload, TSLexer *lexer,
                                            const bool *valid_symbols) {
  (void)payload;

  if (lexer->lookahead == '\n') {
    lexer->advance(lexer, false);
    lexer->mark_end(lexer);
    return valid_symbols[NEWLINE];
  }

  if (lexer->lookahead == '\r') {
    lexer->advance(lexer, false);
    if (lexer->lookahead == '\n') {
      lexer->advance(lexer, false);
      lexer->mark_end(lexer);
      return valid_symbols[NEWLINE];
    }
  }

  if (lexer->eof(lexer)) {
    lexer->mark_end(lexer);
    return valid_symbols[EOF_TOKEN];
  }

  return false;
}
