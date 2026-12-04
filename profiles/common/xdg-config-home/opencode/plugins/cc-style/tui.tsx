/** @jsxImportSource @opentui/solid */
// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import { Plugin } from "@opencode/plugin/tui";
import { Activity } from "./activity";
import { createSettings } from "./settings";

export default Plugin.define({
	id: "cc-style",
	setup(context) {
		const { settings, command } = createSettings(context);

		context.keymap.layer(() => ({
			mode: "global",
			commands: [
				{
					id: "cc-style.settings",
					title: "cc-style settings",
					description:
						"Configure the activity line that cc-style shows above the prompt",
					group: "cc-style",
					palette: true,
					slash: { name: "cc-style", aliases: ["ccstyle"], arguments: true },
					run: (input) => command(input),
				},
			],
		}));

		const unregister = context.ui.slot({
			append: "session.composer.top",
			render: ({ sessionID }) => (
				<Activity sessionID={sessionID} settings={settings} />
			),
		});

		return () => unregister();
	},
});
