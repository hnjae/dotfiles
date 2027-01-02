; SPDX-License-Identifier: AGPL-3.0-or-later
; SPDX-FileCopyrightText: 2027 KIM Hyunjae

(tag_line) @keyword
(dependency_line) @keyword.import
(raycast_icon_line) @comment
(comment_line) @comment
(description_line) @markup.heading.1
(fence_line) @punctuation.delimiter
(variable_name) @variable
(option_separator) @punctuation.special
(option_flag) @attribute
(option (option_value) @string)
(option (concatenation (option_value) @string))

; Bash captures plain arguments as @variable.parameter, so placeholders need
; another capture to stand out. The priority keeps it above a bash string that
; spans the placeholder.
((placeholder) @character.special
 (#set! priority 105))

; Commenting inside injected bash would otherwise use the bash `#`, which starts
; a new entry in navi.
((source_file) @_root
 (#set! bo.commentstring "; %s"))
