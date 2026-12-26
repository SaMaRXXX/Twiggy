import React from "react";
import { ChevronDown, ChevronUp, Wrench } from "lucide-react";
import type { ToolTraceItem } from "./api";

function renderInline(text: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)/g;
  let lastIdx = 0;
  let match: RegExpExecArray | null;
  let key = 0;
  while ((match = pattern.exec(text)) !== null) {
    if (match.index > lastIdx) {
      nodes.push(text.slice(lastIdx, match.index));
    }
    const tok = match[0];
    if (tok.startsWith("**") && tok.endsWith("**")) {
      nodes.push(<strong key={key++}>{tok.slice(2, -2)}</strong>);
    } else if (tok.startsWith("`") && tok.endsWith("`")) {
      nodes.push(
        <code key={key++} className="inline-code">
          {tok.slice(1, -1)}
        </code>
      );
    } else if (tok.startsWith("*") && tok.endsWith("*")) {
      nodes.push(<em key={key++}>{tok.slice(1, -1)}</em>);
    }
    lastIdx = pattern.lastIndex;
  }
  if (lastIdx < text.length) {
    nodes.push(text.slice(lastIdx));
  }
  return nodes;
}

export function ChatMarkdown({ content }: { content: string }) {
  const lines = content.split("\n");
  const blocks: React.ReactNode[] = [];
  let listItems: string[] = [];

  const flushList = (keyBase: number) => {
    if (listItems.length === 0) return;
    blocks.push(
      <ul key={`ul-${keyBase}`} className="chat-md-list">
        {listItems.map((item, idx) => (
          <li key={idx}>{renderInline(item)}</li>
        ))}
      </ul>
    );
    listItems = [];
  };

  lines.forEach((rawLine, idx) => {
    const trimmed = rawLine.trim();
    if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      listItems.push(trimmed.slice(2));
      return;
    }
    flushList(idx);
    if (!trimmed) {
      blocks.push(<div key={`sp-${idx}`} style={{ height: 6 }} />);
      return;
    }
    blocks.push(
      <div key={`p-${idx}`} className="chat-md-line">
        {renderInline(rawLine)}
      </div>
    );
  });
  flushList(lines.length);

  return <div className="chat-md">{blocks}</div>;
}

export function summarizeToolTrace(tc: ToolTraceItem): string {
  const res = tc.result || {};
  if (tc.blocked || res.ok === false) {
    const code = String(res.error_code || "BLOCKED");
    return `Blocked (${code})`;
  }
  if (tc.tool === "search_restaurants") {
    const total = Number(res.total_matches ?? (Array.isArray(res.restaurants) ? res.restaurants.length : 0));
    const city = res.city ? ` in ${String(res.city)}` : "";
    return `Found ${total} safe restaurant${total === 1 ? "" : "s"}${city}`;
  }
  if (tc.tool === "get_menu") {
    const rest = (res.restaurant as { name?: string } | undefined)?.name || "restaurant";
    const dishes = Array.isArray(res.dishes) ? res.dishes.length : 0;
    return `Loaded ${dishes} menu items at ${rest}`;
  }
  if (tc.tool === "add_to_cart" || tc.tool === "view_cart") {
    const items = Array.isArray(res.items) ? res.items : [];
    const total = Number(res.total ?? 0);
    return items.length === 0 ? "Cart is empty" : `Cart: ${items.length} dish(es) · ₹${total}`;
  }
  if (tc.tool === "preview_order") {
    const total = Number(res.total ?? 0);
    const eta = Number(res.eta_minutes ?? 0);
    return `Preview ready: ₹${total} · ~${eta}m ETA`;
  }
  if (tc.tool === "place_order") {
    const ord = res.order as { order_id?: string; total?: number } | undefined;
    return ord?.order_id ? `Placed ${ord.order_id} · ₹${ord.total ?? ""}` : "Order placed";
  }
  if (tc.tool === "track_order") {
    const ord = res.order as { order_id?: string; status?: string } | undefined;
    return ord?.status ? `${ord.order_id}: ${ord.status}` : "Tracked order";
  }
  if (tc.tool === "cancel_order") {
    return "Order cancelled";
  }
  if (tc.tool === "record_chat_constraints") {
    const al = Array.isArray(res.recorded_allergens) ? res.recorded_allergens.join(", ") : "";
    const dt = res.recorded_diet ? String(res.recorded_diet) : "";
    const parts = [dt ? `diet: ${dt}` : "", al ? `blocked: ${al}` : ""].filter(Boolean);
    return parts.length ? `Saved (${parts.join("; ")})` : "Recorded safety constraints";
  }
  return "Completed";
}

export function ToolTraceChip({
  trace,
  open,
  onToggle,
}: {
  trace: ToolTraceItem;
  open: boolean;
  onToggle: () => void;
}) {
  const summary = summarizeToolTrace(trace);
  return (
    <div className={`tool-chip ${trace.blocked ? "blocked" : ""}`}>
      <button
        type="button"
        className="tool-chip-btn"
        aria-expanded={open}
        onClick={onToggle}
      >
        <span style={{ textAlign: "left" }}>
          <Wrench size={11} style={{ marginRight: 5, verticalAlign: "middle" }} />
          <strong>{trace.tool}</strong> · {summary}{" "}
          <span style={{ color: "var(--muted)" }}>({trace.duration_ms}ms)</span>
        </span>
        {open ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
      </button>
      {open && <pre>{JSON.stringify({ args: trace.arguments, result: trace.result }, null, 2)}</pre>}
    </div>
  );
}
