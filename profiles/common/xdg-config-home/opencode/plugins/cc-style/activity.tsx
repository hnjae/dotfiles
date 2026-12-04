/** @jsxImportSource @opentui/solid */
// SPDX-License-Identifier: AGPL-3.0-or-later
// SPDX-FileCopyrightText: 2026 KIM Hyunjae

import { usePlugin } from "@opencode/plugin/tui";
import {
	createEffect,
	createMemo,
	createSignal,
	onCleanup,
	Show,
} from "solid-js";
import { currentActivity, runningChild } from "./activity-state";
import { compactNumber, describeTool, formatDuration } from "./format";
import type { Settings } from "./settings";

const FRAMES = ["·", "✢", "✳", "✶", "✻", "✽"] as const;

export function Activity(props: { sessionID: string; settings: Settings }) {
	const context = usePlugin();
	const session = () => context.data.session.get(props.sessionID);
	const status = () => context.data.session.status(props.sessionID);
	const messages = () => context.data.session.message.list(props.sessionID);
	const sessions = () => context.data.session.list();

	const running = () => status() === "running";
	const activity = createMemo(() => currentActivity(messages()));
	const child = createMemo(() =>
		runningChild(
			sessions(),
			(id) => context.data.session.status(id),
			props.sessionID,
		),
	);

	const [now, setNow] = createSignal(Date.now());
	const [frame, setFrame] = createSignal(0);

	createEffect(() => {
		if (!running() || !props.settings.animate) return;
		const timer = setInterval(
			() => setFrame((value) => (value + 1) % FRAMES.length),
			120,
		);
		onCleanup(() => clearInterval(timer));
	});

	createEffect(() => {
		if (!running()) return;
		setNow(Date.now());
		const timer = setInterval(() => setNow(Date.now()), 1_000);
		onCleanup(() => clearInterval(timer));
	});

	const elapsed = () => {
		const started = session()?.time.busy;
		return started === undefined ? undefined : Math.max(0, now() - started);
	};

	const label = () => {
		const current = activity();
		if (current?.kind === "tool")
			return describeTool(current.name, current.input);
		if (current?.kind === "thinking") return "Thinking";
		if (current?.kind === "writing") return "Writing";
		const agent = child();
		if (agent) return `Waiting for agent: ${agent.title?.trim() || "subagent"}`;
		return "Working";
	};

	const tokens = () =>
		props.settings.tokens ? (session()?.tokens.output ?? 0) : 0;
	const glyph = () => (props.settings.animate ? (FRAMES[frame()] ?? "✻") : "✻");

	return (
		<Show when={running() && props.settings.activity}>
			<box
				height={1}
				flexShrink={0}
				paddingLeft={3}
				flexDirection="row"
				marginBottom={1}
			>
				<text fg={context.theme.hue.accent[500]}>{glyph()}</text>
				<text
					fg={context.theme.text.base}
					wrapMode="none"
					truncate
					flexShrink={1}
				>
					{" "}
					{label()}…
				</text>
				<Show when={elapsed() !== undefined}>
					<text
						fg={context.theme.text.muted}
						wrapMode="none"
						truncate
						flexShrink={0}
					>
						{" "}
						({formatDuration(elapsed() ?? 0)}
						{tokens() > 0 ? ` · ↓ ${compactNumber(tokens())}` : ""})
					</text>
				</Show>
			</box>
		</Show>
	);
}
