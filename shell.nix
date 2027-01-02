# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

let
  pkgs = import ./nix/pkgs.nix;
in
# mkShell, not mkShellNoCC: `tree-sitter test` compiles the grammar with cc.
pkgs.mkShell {
  packages = import ./nix/dev-tools.nix pkgs;
  shellHook = # sh
    ''
      prek install --force --quiet
    '';
}
