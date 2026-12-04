# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2022-2026 KIM Hyunjae

let
  nixpkgs = fetchTarball "https://flakehub.com/f/DeterminateSystems/nixpkgs-weekly/0.1";
  pkgs = import nixpkgs {
    config = { };
    overlays = [ ];
  };
in
pkgs.mkShellNoCC {
  packages = import ./nix/dev-tools.nix pkgs;
  shellHook = # sh
    ''
      prek install --force --quiet
    '';
}
