---
name: violentmonkey-mcp
description: "Connect the Violentmonkey MCP bridge to the browser extension when it is offline. Use when the violentmonkey tools list has only `vm_status`, when `vm_status` reports `connected: false`, or when the user asks to connect, reconnect, or start using Violentmonkey userscript tools. Also use before any task that lists, reads, or edits userscripts through the violentmonkey MCP."
---

# Violentmonkey MCP Connection

The `violentmonkey-mcp` OpenCode plugin starts a shared HTTP bridge on `127.0.0.1:5678` and registers it as the `violentmonkey` MCP server. The browser extension holds the WebSocket side, so the script and tab tools appear only while the extension is connected.

## Connect the extension

1. Call `tools.violentmonkey.vm_status`. If `connected` is `true`, stop; the tools are ready.
2. If `connected` is `false`, open the returned `connectUrl` in the browser that has Violentmonkey installed: `tools.browse.navigate({ url: connectUrl, group: "violentmonkey", keepOpen: true })`. Pass the URL straight to the call so the token stays out of chat.
3. Expect the navigation to throw `net::ERR_ABORTED`: Violentmonkey intercepts the connect URL and redirects to its settings page, which cancels the https load. Don't retry the navigation.
4. If Violentmonkey shows a pending connection request, approve it. If it reports no pending request, the URL was stale or opened in another browser; call `vm_status` for the current URL and try again in the right browser.
5. Call `vm_status` again. `connected: true` with a non-empty `tools` array means done. If it is still false, don't loop; check that the URL was opened in the browser profile with Violentmonkey enabled, and ask the user which browser they use.

If the `browse` MCP is unavailable, ask the user to open the `connectUrl` from `vm_status` in their browser.

## Handling the token

`connectUrl` embeds a bearer token for the local bridge. Never echo the URL or token into a reply, a snapshot, or a log summary; pass it directly to the navigate call. If a tool error displays the full URL, tell the user the token was exposed and that rotating it means deleting `~/.local/state/violentmonkey-mcp/token` and restarting the bridge server.
