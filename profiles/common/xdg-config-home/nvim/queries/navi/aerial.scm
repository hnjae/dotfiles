; SPDX-License-Identifier: AGPL-3.0-or-later
; SPDX-FileCopyrightText: 2027 KIM Hyunjae

((entry
  (description_line) @name) @symbol
 (#gsub! @name "^#%s*(.-)%s*$" "%1")
 (#set! "kind" "Interface"))
