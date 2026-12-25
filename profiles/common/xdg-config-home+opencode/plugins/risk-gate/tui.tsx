/** @jsxImportSource @opentui/solid */
// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import { Plugin } from "@opencode/plugin/tui";
import { createEffect, createSignal, onCleanup } from "solid-js";
import { RiskGate } from "./rpc";

type State = "on" | "off" | "unavailable";

function Status(props: { context: Plugin.Context; sessionID?: string }) {
	const { context } = props;
	const rpc = context.client.rpc(RiskGate);
	const [state, setState] = createSignal<State>("on");
	const root = () =>
		props.sessionID && context.data.session.root(props.sessionID);
	let turn = 0;

	const load = () => {
		const sessionID = root();
		const current = ++turn;
		// A new session starts with the review on.
		if (!sessionID) return setState("on");
		rpc.get({ sessionID }, locationOf(context, sessionID)).then(
			({ enabled }) => current === turn && setState(enabled ? "on" : "off"),
			() => current === turn && setState("unavailable"),
		);
	};
	createEffect(load);
	onCleanup(context.data.on("server.connected", load));
	onCleanup(
		rpc.events.on("changed", ({ data }) => {
			if (data.sessionID !== root()) return;
			turn++;
			setState(data.enabled ? "on" : "off");
		}),
	);

	return (
		<text
			fg={
				state() === "on"
					? context.theme.text.feedback.success.base
					: context.theme.text.feedback.warning.base
			}
			wrapMode="none"
			flexShrink={0}
		>
			risk gate {state()}
		</text>
	);
}

/** The state lives in the plugin copy that serves the session's directory. */
function locationOf(context: Plugin.Context, sessionID: string) {
	const directory = context.data.session.get(sessionID)?.location.directory;
	return directory ? { location: { directory } } : undefined;
}

export default Plugin.define({
	id: "risk-gate",
	setup(context) {
		context.keymap.layer(() => ({
			commands: [
				{
					id: "risk-gate.toggle",
					title: "Toggle risk gate",
					description:
						"Turn the risk gate, the automatic review of tool calls, on or off for this session",
					group: "Permission",
					palette: true,
					bind: "shift+tab",
					run: () => {
						const current = context.ui.router.current();
						if (current.type !== "session") {
							context.ui.toast.show({
								message:
									"The risk gate can be turned off once the session has started",
							});
							return;
						}
						context.client
							.rpc(RiskGate)
							.toggle(
								{ sessionID: current.sessionID },
								locationOf(context, current.sessionID),
							)
							.catch((error: unknown) =>
								context.ui.toast.show({
									title: "The risk gate did not change",
									message:
										error instanceof Error ? error.message : String(error),
									variant: "error",
								}),
							);
					},
				},
			],
		}));

		return context.ui.slot({
			append: "prompt.footer.status",
			render: (input) => (
				<Status context={context} sessionID={input.sessionID} />
			),
		});
	},
});
