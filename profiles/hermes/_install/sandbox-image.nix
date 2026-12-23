# SPDX-License-Identifier: AGPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 KIM Hyunjae

let
  pkgs = import (fetchTarball "https://flakehub.com/f/NixOS/nixpkgs/0") {
    config = { };
    overlays = [ ];
  };

  nixConf = pkgs.writeTextDir "etc/nix/nix.conf" ''
    experimental-features = nix-command flakes
  '';
in
# Keep the store paths in the image although the host's /nix/store covers them
# at run time: Hermes probes for resource limits in a container without that
# mount, and drops the limits when the probe cannot run `sleep`.
pkgs.dockerTools.streamLayeredImage {
  name = "localhost/hermes-sandbox";
  tag = "latest";
  contents = [
    nixConf
    pkgs.bashInteractive
    pkgs.cacert
    pkgs.coreutils
    pkgs.curl
    pkgs.diffutils
    pkgs.dockerTools.binSh
    pkgs.dockerTools.fakeNss
    pkgs.dockerTools.usrBinEnv
    pkgs.fd
    pkgs.file
    pkgs.findutils
    pkgs.gawk
    pkgs.git
    pkgs.gnugrep
    pkgs.gnused
    pkgs.gnutar
    pkgs.gzip
    pkgs.jq
    pkgs.less
    pkgs.nix
    pkgs.patch
    pkgs.procps
    pkgs.python3
    pkgs.ripgrep
    pkgs.which
    pkgs.xz
  ];
  config.Env = [
    "PATH=/bin"
    "NIX_REMOTE=daemon"
    "SSL_CERT_FILE=/etc/ssl/certs/ca-bundle.crt"
  ];
}
