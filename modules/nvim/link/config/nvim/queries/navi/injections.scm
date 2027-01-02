; SPDX-License-Identifier: AGPL-3.0-or-later
; SPDX-FileCopyrightText: 2027 KIM Hyunjae

((command) @injection.content
 (#set! injection.language "bash"))

(map_option
 (option_value) @injection.content
 (#set! injection.language "bash"))

(preview_option
 (option_value) @injection.content
 (#set! injection.language "bash"))
