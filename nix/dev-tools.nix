# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

pkgs: with pkgs; [
  biome
  cocogitto
  deadnix
  fd
  git
  jq
  just
  nixf-diagnose
  nixfmt
  prek
  (python3.withPackages (ps: [ ps.pytest ]))
  reuse
  ruff
  selene
  ty
  rumdl
  shellcheck
  shellharden
  shfmt
  statix
  stylua
  taplo
  tree-sitter
  treefmt
  typos
  yamlfmt
]
