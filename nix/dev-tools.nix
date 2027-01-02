# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

pkgs: with pkgs; [
  biome
  cocogitto
  deadnix
  emmylua-formatter
  fd
  git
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
  taplo
  treefmt
  typos
  yamlfmt
]
