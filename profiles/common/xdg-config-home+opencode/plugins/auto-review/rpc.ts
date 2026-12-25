// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import { Rpc } from "@opencode/plugin/rpc";
import { Schema } from "effect";

const Session = Schema.Struct({ sessionID: Schema.String });
const State = Schema.Struct({ enabled: Schema.Boolean });
const method = {
  input: Schema.toStandardSchemaV1(Session),
  output: Schema.toStandardSchemaV1(State),
};

/** How the TUI reads and flips the server's state. `changed` names the root session. */
export const AutoReview = Rpc.define({
  id: "dotfiles.auto-review",
  methods: { get: method, toggle: method },
  events: {
    changed: {
      schema: Schema.toStandardSchemaV1(
        Schema.Struct({ ...Session.fields, ...State.fields }),
      ),
    },
  },
});
